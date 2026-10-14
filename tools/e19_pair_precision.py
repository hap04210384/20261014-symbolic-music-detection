# -*- coding: utf-8 -*-
"""E19 candidate-pair precision audit (M4 part 2).

Question: when the discovery layer (dual exact + transposition-invariant
sketch screen, e63 stage-1 configuration: min_evidence=40, k=0, relative
threshold 0.35) reports a candidate duplicate pair, how often is it a TRUE
copy under the Layer-2 structural confirmation criterion?

Adjudication (ground truth for the audit):
  per direction d in {a->b, b->a}:
    run_d = e14.chain_lcs (strict anchors k_pitch=1,k_bin=0,k_vel=0),
    with a transposition fallback (e63 phase-1b sketch vote) when the
    direct chain is weak -- same branch structure as the production
    cascade (e17).
  confirmed copy iff max(run_ab, run_ba) >= max(50, 0.25*min(na, nb))
  (e14/e63 confirmed-copy criterion; absolute floor 50 notes catches
  short single-song pairs, the 0.25*min term scales with piece length)

Sampling: fixed quota per stratum (kind x relative-score band), so that
precision is estimated with comparable relative error in EVERY band --
proportional allocation would starve the high bands, which are the
operating point of the screen.  Overall precision is reported pool-
weighted from the stratum estimates.

Usage:
  python tools/e19_pair_precision.py --pairs runs/e63/pairs.jsonl \
      --per-stratum 25 [--seed 7]

Output: runs/e19/<pairs-stem>/samples.jsonl, summary.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from adapter.midi_encode import EncodingConfig  # noqa: E402
from e1_matrix import load_events  # noqa: E402
import e13_hard_negatives as e13  # noqa: E402
import e14_structural_confirm as e14  # noqa: E402
import e63_cases as e63  # noqa: E402

KP, KB, KV = 1, 0, 0  # strict anchor tolerance, same as e63 wide_cov
BANDS = [(0.35, 0.50), (0.50, 0.70), (0.70, 0.90), (0.90, 1.01)]


def band_of(rel: float) -> int:
    for bi, (lo, hi) in enumerate(BANDS):
        if lo <= rel < hi:
            return bi
    return -1


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float, float]:
    """Wilson score interval; returns (p, lo, hi)."""
    if n == 0:
        return (0.0, 0.0, 0.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (p, max(0.0, centre - half), min(1.0, centre + half))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", default="runs/e63/pairs.jsonl")
    ap.add_argument("--per-stratum", type=int, default=25)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    pairs_path = ROOT / args.pairs
    outdir = ROOT / "runs/e19" / pairs_path.stem
    outdir.mkdir(parents=True, exist_ok=True)

    # ---- load + dedup pairs (a<b already enforced by discovery) ----------
    raw = [json.loads(l) for l in pairs_path.read_text(encoding="utf-8")
           .splitlines() if l.strip()]
    best: dict[tuple[int, int], dict] = {}
    for r in raw:
        key = (int(r["a"]), int(r["b"]))
        if key not in best or int(r["shared"]) > int(best[key]["shared"]):
            best[key] = r
    rows = []
    for (a, b), r in best.items():
        la, lb = int(r["len_a"]), int(r["len_b"])
        rel = int(r["shared"]) / max(1, min(la, lb))
        bi = band_of(rel)
        if bi >= 0:
            rows.append({"a": a, "b": b, "kind": r["kind"],
                         "shared": int(r["shared"]), "len_a": la,
                         "len_b": lb, "rel": rel, "band": bi})
    print(f"deduped candidate pairs in bands: {len(rows)} "
          f"(raw rows {len(raw)})", flush=True)

    # ---- stratified sampling: fixed quota per stratum --------------------
    by_stratum: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for r in rows:
        by_stratum[(r["kind"], r["band"])].append(r)
    rng = np.random.RandomState(args.seed)
    sampled = []
    for s, items in sorted(by_stratum.items()):
        take = min(args.per_stratum, len(items))
        idx = rng.choice(len(items), size=take, replace=False)
        sampled.extend(items[int(i)] for i in idx)
        print(f"  stratum {s[0]:6s} band{s[1]}: pool {len(items):7d}, "
              f"sample {take}", flush=True)
    print(f"sampled {len(sampled)} pairs across {len(by_stratum)} strata",
          flush=True)

    # ---- evidence for sampled pairs --------------------------------------
    cfg = EncodingConfig(use_channel=False)
    t0 = time.time()
    ev = load_events(
        ROOT / "data/raw/lmd_parquet/train-00000-of-00055.parquet",
        e13.CORPUS_PIECES)
    cms = [e14.note_matrix(x, cfg) for x in ev]
    cidxs = [e14.code_index(cm, cfg) if cm is not None else {}
             for cm in cms]
    print(f"note matrices in {time.time() - t0:.0f}s", flush=True)

    def chain_one_way(qm, cm, cidx):
        """chain_lcs with transposition fallback (e17 branch structure).
        Returns (chain length, modal semitone shift)."""
        qcodes = e14.query_codes(qm, cfg, KP, KB, KV)
        run = e14.chain_lcs(qcodes, cidx)
        modal = 0
        nq = len(qm[0])
        if run < 0.25 * nq:
            # weak direct chain -> estimate transposition from sketch votes
            sk_cidx: dict[int, list[int]] = {}
            for j in range(len(cm[0]) - 1):
                c = e63._sketch_codes_pair(cm[0][j], cm[0][j + 1],
                                           cm[1][j], cm[2][j], cm[3][j],
                                           cfg)
                sk_cidx.setdefault(c, []).append(j)
            dvotes: dict[int, int] = {}
            for i in range(nq - 1):
                c = e63._sketch_codes_pair(qm[0][i], qm[0][i + 1],
                                           qm[1][i], qm[2][i], qm[3][i],
                                           cfg)
                for j in sk_cidx.get(c, ()):
                    delta = int(cm[0][j]) - int(qm[0][i])
                    dvotes[delta] = dvotes.get(delta, 0) + 1
            if dvotes:
                md = max(dvotes, key=dvotes.get)
                if dvotes[md] >= 0.15 * nq:
                    modal = md
                    qp = np.clip(qm[0].astype(np.int32) + md, 0, 127) \
                        .astype(np.int16)
                    qm2 = (qp, qm[1], qm[2], qm[3])
                    qcodes = e14.query_codes(qm2, cfg, KP, KB, KV)
                    run = max(run, e14.chain_lcs(qcodes, cidx))
        return run, modal

    out = outdir / "samples.jsonl"
    fout = open(out, "w", encoding="utf-8")
    t0 = time.time()
    stats: dict[tuple[str, int], list[int]] = defaultdict(lambda: [0, 0])
    kind_stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    n_conf = 0
    for si, r in enumerate(sampled):
        qm, cm = cms[r["a"]], cms[r["b"]]
        if qm is None or cm is None:
            continue
        run_ab, moda = chain_one_way(qm, cm, cidxs[r["b"]])
        run_ba, modb = chain_one_way(cm, qm, cidxs[r["a"]])
        nmin = min(len(qm[0]), len(cm[0]))
        thr = max(50, 0.25 * nmin)
        run = max(run_ab, run_ba)
        confirmed = run >= thr
        rec = dict(r)
        rec.update({"run_ab": int(run_ab), "run_ba": int(run_ba),
                    "run_max": int(run), "thr": int(thr),
                    "modal_a2b": int(moda), "modal_b2a": int(modb),
                    "nmin": int(nmin),
                    "confirmed": bool(confirmed)})
        fout.write(json.dumps(rec) + "\n")
        s = (r["kind"], r["band"])
        stats[s][1] += 1
        kind_stats[r["kind"]][1] += 1
        if confirmed:
            stats[s][0] += 1
            kind_stats[r["kind"]][0] += 1
            n_conf += 1
        if (si + 1) % 50 == 0:
            fout.flush()
            print(f"  {si + 1}/{len(sampled)} ({time.time() - t0:.0f}s)",
                  flush=True)
    fout.close()

    # ---- summary ----------------------------------------------------------
    pool_n = {s: len(v) for s, v in by_stratum.items()}
    total_pool = sum(pool_n.values())
    summary = {"pairs_file": args.pairs,
               "n_deduped_banded": total_pool,
               "seed": args.seed, "n_sampled": len(sampled),
               "n_confirmed": n_conf,
               "per_stratum": {}, "per_kind": {},
               "overall_weighted": None}
    print("\nstratum                n   precision  Wilson95%")
    weighted = 0.0
    wlo = 0.0
    whi = 0.0
    for s in sorted(stats):
        k, n = stats[s][0], stats[s][1]
        p, lo, hi = wilson(k, n)
        label = f"{s[0]:6s} band{s[1]} [{BANDS[s[1]][0]:.2f}," \
                f"{BANDS[s[1]][1]:.2f})"
        print(f"{label}  {n:3d}   {p * 100:6.1f}%   "
              f"[{lo * 100:.1f}, {hi * 100:.1f}]")
        summary["per_stratum"][f"{s[0]}_band{s[1]}"] = {
            "pool": pool_n[s], "n": n, "confirmed": k, "precision": p,
            "lo": lo, "hi": hi}
        w = pool_n[s] / total_pool
        weighted += w * p
        wlo += w * lo
        whi += w * hi
    print("\nkind               n   precision  Wilson95%")
    for s in sorted(kind_stats):
        k, n = kind_stats[s][0], kind_stats[s][1]
        p, lo, hi = wilson(k, n)
        print(f"{s:6s}            {n:3d}   {p * 100:6.1f}%   "
              f"[{lo * 100:.1f}, {hi * 100:.1f}]")
        summary["per_kind"][s] = {
            "n": n, "confirmed": k, "precision": p, "lo": lo, "hi": hi}
    print(f"\nOVERALL (pool-weighted) precision {weighted * 100:.1f}%  "
          f"[{wlo * 100:.1f}, {whi * 100:.1f}]  over {total_pool} pairs")
    summary["overall_weighted"] = {"precision": weighted, "lo": wlo,
                                   "hi": whi, "pool": total_pool}
    (outdir / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    print(f"wrote {out} and summary.json", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
