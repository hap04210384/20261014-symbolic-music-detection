# -*- coding: utf-8 -*-
"""E19-full: precision audit of the FULL-CORPUS screen (runs/e18/pairs.jsonl,
174,300-piece Lakh, stride-8 query sample).

Same adjudication as e19 (e14 strict anchor chain, transposition fallback,
both directions, confirmed iff run >= max(50, 0.25*min(na,nb))), but pieces
are loaded by random access across all 55 parquet shards.

Strata from the stored-pair pools: (exact, band2[0.70,0.90)),
(exact, band3[0.90,1.01)), (sketch, band3).  Fixed quota per stratum.
Incremental: pairs already present in samples.jsonl are skipped.

Usage:
  python tools/e19f_pair_precision_full.py --per-stratum 40 [--seed 7]

Output: runs/e19/e18_pairs/samples.jsonl (appended), summary.json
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
from adapter.midi_encode import EncodingConfig, Event  # noqa: E402
import e14_structural_confirm as e14  # noqa: E402
import e63_cases as e63  # noqa: E402

PAIRS = ROOT / "runs/e18/pairs.jsonl"
OUTDIR = ROOT / "runs/e19/e18_pairs"
OFFSETS = OUTDIR / "shard_offsets.json"

KP, KB, KV = 1, 0, 0
BANDS = [(0.35, 0.50), (0.50, 0.70), (0.70, 0.90), (0.90, 1.01)]


def band_of(rel: float) -> int:
    for bi, (lo, hi) in enumerate(BANDS):
        if lo <= rel < hi:
            return bi
    return -1


def wilson(k, n, z=1.959964):
    if n == 0:
        return (0.0, 0.0, 0.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (p, max(0.0, centre - half), min(1.0, centre + half))


class CorpusAccess:
    """piece index -> events, random access over 55 shards."""

    def __init__(self, cfg):
        import duckdb
        self.con = duckdb.connect()
        self.shards = sorted(
            (ROOT / "data/raw/lmd_parquet").glob("*.parquet"))
        if OFFSETS.exists():
            meta = json.loads(OFFSETS.read_text())
            self.counts = meta["counts"]
        else:
            OUTDIR.mkdir(parents=True, exist_ok=True)
            self.counts = []
            for sh in self.shards:
                n = self.con.execute(
                    f"SELECT COUNT(*) FROM read_parquet("
                    f"'{str(sh).replace(chr(39), chr(39)*2)}')").fetchone()[0]
                self.counts.append(int(n))
            OFFSETS.write_text(json.dumps({"counts": self.counts}))
        self.off = np.cumsum([0] + self.counts)
        self.cache: dict[int, list[Event]] = {}

    def locate(self, i):
        sh = int(np.searchsorted(self.off, i, side="right") - 1)
        return self.shards[sh], i - int(self.off[sh])

    def events(self, i) -> list[Event]:
        if i in self.cache:
            return self.cache[i]
        sh, row = self.locate(i)
        df = self.con.execute(
            f"SELECT notes.start AS s, notes.\"end\" AS e, "
            f"notes.pitch AS p, notes.velocity AS v "
            f"FROM read_parquet('{str(sh).replace(chr(39), chr(39)*2)}') "
            f"LIMIT 1 OFFSET {row}").df()
        if len(df) == 0:
            self.cache[i] = []
            return []
        r = df.iloc[0]
        ev = [Event(int(round(float(s) * 1000)), int(p),
                    max(1, int(round((float(e) - float(s)) * 1000))), 0,
                    int(v))
              for s, e, p, v in zip(r["s"], r["e"], r["p"], r["v"])]
        self.cache[i] = ev
        return ev


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-stratum", type=int, default=40)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    OUTDIR.mkdir(parents=True, exist_ok=True)
    cfg = EncodingConfig(use_channel=False)

    # ---- load + dedup pairs ----------------------------------------------
    raw = [json.loads(l) for l in PAIRS.read_text(encoding="utf-8")
           .splitlines() if l.strip()]
    best: dict[tuple[int, int], dict] = {}
    for r in raw:
        key = (int(r["a"]), int(r["b"]))
        if key not in best or int(r["shared"]) > int(best[key]["shared"]):
            best[key] = r
    rows = []
    for (a, b), r in best.items():
        la, lb = int(r["len_a"]), int(r["len_b"])
        rel = float(r.get("rel") or
                    int(r["shared"]) / max(1, min(la, lb)))
        bi = band_of(rel)
        if bi >= 0:
            rows.append({"a": a, "b": b, "kind": r["kind"],
                         "shared": int(r["shared"]), "len_a": la,
                         "len_b": lb, "rel": rel, "band": bi})
    by_stratum: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for r in rows:
        by_stratum[(r["kind"], r["band"])].append(r)
    print(f"deduped stored pairs: {len(rows)}; strata: "
          + ", ".join(f"{s[0]}/band{s[1]}={len(v)}"
                      for s, v in sorted(by_stratum.items())), flush=True)

    # ---- sample (fixed quota per stratum) --------------------------------
    out = OUTDIR / "samples.jsonl"
    adjudicated = set()
    if out.exists():
        for l in out.read_text(encoding="utf-8").splitlines():
            if l.strip():
                r = json.loads(l)
                adjudicated.add((int(r["a"]), int(r["b"])))
    rng = np.random.RandomState(args.seed)
    sampled = []
    for s, items in sorted(by_stratum.items()):
        todo = [r for r in items if (r["a"], r["b"]) not in adjudicated]
        take = min(args.per_stratum - sum(
            1 for r in items if (r["a"], r["b"]) in adjudicated),
            len(todo))
        if take > 0:
            idx = rng.choice(len(todo), size=take, replace=False)
            sampled.extend(todo[int(i)] for i in idx)
    print(f"to adjudicate: {len(sampled)}", flush=True)
    if not sampled:
        print("nothing to do")
        return 0

    # ---- adjudication ------------------------------------------------------
    acc = CorpusAccess(cfg)

    def chain_one_way(qm, cm, cidx):
        qcodes = e14.query_codes(qm, cfg, KP, KB, KV)
        run = e14.chain_lcs(qcodes, cidx)
        modal = 0
        nq = len(qm[0])
        if run < 0.25 * nq:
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

    fout = open(out, "a", encoding="utf-8")
    t0 = time.time()
    stats: dict[tuple[str, int], list[int]] = defaultdict(lambda: [0, 0])
    n_conf = 0
    for si, r in enumerate(sampled):
        ev_a = acc.events(r["a"])
        ev_b = acc.events(r["b"])
        qm = e14.note_matrix(ev_a, cfg)
        cm = e14.note_matrix(ev_b, cfg)
        if qm is None or cm is None:
            continue
        cidx_b = e14.code_index(cm, cfg)
        cidx_a = e14.code_index(qm, cfg)
        run_ab, moda = chain_one_way(qm, cm, cidx_b)
        run_ba, modb = chain_one_way(cm, qm, cidx_a)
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
        fout.flush()
        s = (r["kind"], r["band"])
        stats[s][1] += 1
        if confirmed:
            stats[s][0] += 1
            n_conf += 1
        if (si + 1) % 10 == 0:
            print(f"  {si + 1}/{len(sampled)} ({time.time() - t0:.0f}s)",
                  flush=True)
    fout.close()

    # merge with any previous samples for the summary
    all_s = [json.loads(l) for l in out.read_text(encoding="utf-8")
             .splitlines() if l.strip()]
    mstats: dict[tuple[str, int], list[int]] = defaultdict(lambda: [0, 0])
    for r in all_s:
        s = (r["kind"], r["band"])
        mstats[s][1] += 1
        if r["confirmed"]:
            mstats[s][0] += 1
    summary = {"pairs_file": "runs/e18/pairs.jsonl", "seed": args.seed,
               "stride": 8,
               "pools": {f"{s[0]}_band{s[1]}": len(v)
                         for s, v in by_stratum.items()},
               "per_stratum": {}, "n_sampled": len(all_s)}
    print("\nstratum (cumulative)   n   precision  Wilson95%")
    for s in sorted(mstats):
        k, n = mstats[s][0], mstats[s][1]
        p, lo, hi = wilson(k, n)
        print(f"{s[0]:6s} band{s[1]}       {n:3d}   {p * 100:6.1f}%   "
              f"[{lo * 100:.1f}, {hi * 100:.1f}]")
        summary["per_stratum"][f"{s[0]}_band{s[1]}"] = {
            "n": n, "confirmed": k, "precision": p, "lo": lo, "hi": hi}
    # estimated confirmed counts at corpus scale (x stride, weighted by
    # stratum precision)
    est = {}
    for s, v in by_stratum.items():
        key = f"{s[0]}_band{s[1]}"
        p = summary["per_stratum"].get(key, {}).get("precision", 0.0)
        est[key] = int(round(len(v) * 8 * p))
    summary["estimated_confirmed_corpus"] = est
    print("\nestimated confirmed pairs at corpus scale (x8):")
    for key, v in sorted(est.items()):
        print(f"  {key}: {v:,}")
    (OUTDIR / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    print(f"wrote {out} and summary.json", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
