# -*- coding: utf-8 -*-
"""E18 full-corpus all-pairs duplicate census (M4 part 1).

Scale the e63 stage-1 discovery from 3,000 to the full Lakh corpus
(174,300 pieces, 55 shards) with the SAME configuration, so VI-B can
report candidate-pair statistics at publisher-corpus scale:

  dual index: exact item sets + transposition-invariant interval sketch
  per query:  detect_tolerant(k=0, min_evidence=40, pieces_of_interest=all)
  store:      per-query band histograms (all bands, both kinds)
  store:      pairs with (exact, rel>=0.35) or (sketch, rel>=0.9)
              (the audit-grade subset; the 0.35-0.9 sketch flood is
              histogram-only -- e19 pilot: 0-12% precision there)

Survey design: systematic query sampling (--stride, default 4): only
pieces with idx % stride == 0 serve as queries.  Every undirected pair
(x,y), x<y, is emitted iff x is a query, so stored pairs are an unbiased
random subset of all pairs (P = 1/stride) and counts extrapolate x stride.

Incremental: safe to re-run; per (query, kind) rows already present in
queries.jsonl are skipped.  Run in chunks:

  python tools/e18_allpairs.py --start 0 --limit 1500
  python tools/e18_allpairs.py --start 1500 --limit 1500   # etc.

Output: runs/e18/queries.jsonl, runs/e18/pairs.jsonl,
        runs/e18/sketch_cache/<shard>.pkl
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from adapter.detector import CorpusIndex  # noqa: E402
from adapter.midi_encode import EncodingConfig  # noqa: E402

CACHE = ROOT / "data/processed/lmd/cache"
SK_CACHE = ROOT / "runs/e18/sketch_cache"
OUTDIR = ROOT / "runs/e18"
QUERIES = OUTDIR / "queries.jsonl"
PAIRS = OUTDIR / "pairs.jsonl"

MIN_EVIDENCE = 40
BANDS = [(0.35, 0.50), (0.50, 0.70), (0.70, 0.90), (0.90, 1.01)]


def row_to_sketch_items(starts, ends, pitches, vels, cfg: EncodingConfig):
    """Vectorized transposition-invariant item set (e63 sketch_txn):
    interval-from-previous-note (mod 12) replaces pitch; same binning as
    build_corpus.row_to_items."""
    if starts is None or len(starts) == 0:
        return set()
    s_raw = np.asarray(starts, dtype=np.float64)
    dur = np.rint((np.asarray(ends, dtype=np.float64) - s_raw) * 1000) \
        .astype(np.int64)
    s_ms = np.rint(s_raw * 1000).astype(np.int64)
    p = np.asarray(pitches, dtype=np.int64)
    v = np.asarray(vels, dtype=np.int64)
    order = np.lexsort((p, s_ms))
    s_ms = s_ms[order]
    dur = np.maximum(dur[order], 1)
    ioi = np.empty_like(s_ms)
    ioi[:-1] = np.diff(s_ms)
    ioi[-1] = 0
    ioi = np.maximum(ioi, 0)
    if len(s_ms) < 2:
        return set()
    iv = (np.diff(p[order])) % 12
    grid = max(1, 1000 // cfg.tpb)

    def q(x):
        return np.minimum((x + grid // 2) // grid, cfg.dur_bins - 1)

    d = q(dur[:-1])
    g = q(ioi[:-1])
    if cfg.vel_bins < 128:
        vv = np.minimum(v[order][:-1] >> (7 - (cfg.vel_bins - 1).bit_length()),
                        cfg.vel_bins - 1)
    else:
        vv = v[order][:-1]
    code = ((((iv * cfg.dur_bins + d) * cfg.ioi_bins + g)
             * cfg.vel_bins + vv)) + 1
    return set(code.tolist())


def build_sketch_cache(cfg) -> None:
    """Per-shard sketch item sets, resumable WITHIN a shard: the cache
    file is rewritten after every batch so a killed run loses at most one
    batch."""
    import duckdb
    SK_CACHE.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    shards = sorted(CACHE.glob("*.pkl"))
    pqs = sorted((ROOT / "data/raw/lmd_parquet").glob("*.parquet"))
    for si, cp in enumerate(shards):
        out = SK_CACHE / cp.name
        if out.exists():
            continue
        pq = pqs[[p.stem for p in pqs].index(cp.stem)]
        items_c = []
        if out.with_suffix(".partial").exists():
            items_c = pickle.loads(out.with_suffix(".partial").read_bytes())
        n_done = len(items_c)
        while True:
            df = con.execute(
                f"SELECT notes.start AS s, notes.\"end\" AS e, "
                f"notes.pitch AS p, notes.velocity AS v "
                f"FROM read_parquet('{str(pq).replace(chr(39), chr(39)*2)}') "
                f"LIMIT 500 OFFSET {n_done}").df()
            if len(df) == 0:
                break
            for (_, row) in df.iterrows():
                items_c.append(row_to_sketch_items(
                    row["s"], row["e"], row["p"], row["v"], cfg))
            n_done += len(df)
            out.with_suffix(".partial").write_bytes(pickle.dumps(items_c))
        out.write_bytes(pickle.dumps(items_c))
        out.with_suffix(".partial").unlink()
        print(f"sketch cache: shard {si} ({pq.name}) "
              f"{len(items_c)} pieces", flush=True)


def load_exact_txns() -> list[set[int]]:
    txns: list[set[int]] = []
    for cp in sorted(CACHE.glob("*.pkl")):
        items_c, _ = pickle.loads(cp.read_bytes())
        txns.extend(items_c)
    return txns


def load_sketch_txns() -> list[set[int]]:
    txns: list[set[int]] = []
    for cp in sorted(SK_CACHE.glob("*.pkl")):
        txns.extend(pickle.loads(cp.read_bytes()))
    return txns


def band_counts(rel_pairs):
    """rel_pairs: iterable of (rel, b) with rel>=0.35. -> histogram list."""
    hist = [0, 0, 0, 0]
    for rel, _b in rel_pairs:
        for bi, (lo, hi) in enumerate(BANDS):
            if lo <= rel < hi:
                hist[bi] += 1
                break
    return hist


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["sketch", "index", "run"],
                    default="run",
                    help="sketch: build sketch cache only; index: build+"
                         "pickle both indexes only; run: chunked queries")
    ap.add_argument("--start", type=int, default=0,
                    help="index into the query list (not piece id)")
    ap.add_argument("--limit", type=int, default=1500)
    ap.add_argument("--stride", type=int, default=4)
    ap.add_argument("--min-items", type=int, default=30)
    args = ap.parse_args()

    OUTDIR.mkdir(parents=True, exist_ok=True)
    cfg = EncodingConfig(use_channel=False)

    n_cached = len(list(CACHE.glob("*.pkl")))
    n_sk = len(list(SK_CACHE.glob("*.pkl")))
    if n_sk < n_cached:
        print(f"building sketch cache ({n_sk}/{n_cached} shards) ...",
              flush=True)
        build_sketch_cache(cfg)
    else:
        print(f"sketch cache complete ({n_sk} shards)", flush=True)
    if args.phase == "sketch":
        return 0

    t0 = time.time()
    print("loading exact txns ...", flush=True)
    txns = load_exact_txns()
    print("loading sketch txns ...", flush=True)
    sk_txns = load_sketch_txns()
    assert len(txns) == len(sk_txns), (len(txns), len(sk_txns))
    n_pieces = len(txns)
    print(f"{n_pieces} pieces loaded in {time.time() - t0:.0f}s", flush=True)

    # one-time index cache: loading txns + rebuilding both indexes costs
    # minutes; a pickled (index, sk_index) reloads in ~1 min per chunk
    IC = OUTDIR / "index_cache.pkl"
    if IC.exists():
        t0 = time.time()
        index, sk_index = pickle.loads(IC.read_bytes())
        print(f"indexes loaded from cache in {time.time() - t0:.0f}s "
              f"(postings {len(index.postings)}/{len(sk_index.postings)})",
              flush=True)
    else:
        t0 = time.time()
        index = CorpusIndex(txns)
        sk_index = CorpusIndex(sk_txns)
        print(f"indexes built in {time.time() - t0:.0f}s "
              f"(postings {len(index.postings)}/{len(sk_index.postings)})",
              flush=True)
        IC.write_bytes(pickle.dumps((index, sk_index)))
        print("index cache written", flush=True)
    if args.phase == "index":
        return 0

    query_ids = [i for i in range(n_pieces) if i % args.stride == 0]
    hi = min(args.start + args.limit, len(query_ids))
    print(f"query list: {len(query_ids)} pieces "
          f"(stride {args.stride}); chunk [{args.start}, {hi})", flush=True)

    done = set()
    if QUERIES.exists():
        for l in QUERIES.read_text(encoding="utf-8").splitlines():
            if l.strip():
                r = json.loads(l)
                done.add((int(r["a"]), r["kind"]))

    # ---- fast k=0 screener -----------------------------------------------
    # Equivalent to detect_tolerant(k=0) counts (a piece scores +1 per
    # query item it contains; full position processing, no anytime stop),
    # but vectorized: one concatenate + bincount per query instead of
    # per-item np.unique/np.add.at and Python Hit construction.  At 174k
    # pieces the detector's Hit path costs seconds per medley query
    # (2026-10-14 pilot: 12.5 s/query avg); this path costs ~50 ms.
    LB = np.fromiter((len(t) for t in txns), dtype=np.int32,
                     count=n_pieces)
    SK_LB = np.fromiter((len(t) for t in sk_txns), dtype=np.int32,
                        count=n_pieces)
    BAND_LO = np.array([b[0] for b in BANDS])

    def screen(qset, postings, n, lb_arr):
        """-> (n_ge40, hist list, store_idx int array, store_rel array,
               store_shared array) for candidates b > query."""
        arrs = [postings[x] for x in qset if x in postings]
        if not arrs:
            z = np.array([], dtype=np.int64)
            return 0, [0, 0, 0, 0], z, z, z
        allp = arrs[0] if len(arrs) == 1 else np.concatenate(arrs)
        cnt = np.bincount(allp, minlength=n)
        hit_idx = np.nonzero(cnt >= MIN_EVIDENCE)[0]
        n_ge40 = len(hit_idx)
        if n_ge40 == 0:
            return 0, 0, [0, 0, 0, 0], hit_idx, hit_idx, hit_idx
        la = len(qset)
        shared = cnt[hit_idx]
        rel = shared / np.maximum(1, np.minimum(la, lb_arr[hit_idx]))
        return n_ge40, la, hit_idx, rel, shared

    fq = open(QUERIES, "a", encoding="utf-8")
    fp = open(PAIRS, "a", encoding="utf-8")
    t0 = time.time()
    n_q = 0
    for qi in range(args.start, hi):
        pi = query_ids[qi]
        la = len(txns[pi])
        if la < args.min_items:
            continue
        n_q += 1
        for kind, idx, tt, lb_arr in (
                ("exact", index, txns, LB),
                ("sketch", sk_index, sk_txns, SK_LB)):
            if (pi, kind) in done:
                continue
            tq = time.time()
            n_ge40, la_kind, hit_idx, rel, shared = screen(
                tt[pi], idx.postings, n_pieces, lb_arr)
            keep = (hit_idx > pi) & (rel >= 0.35)
            c_idx = hit_idx[keep]
            c_rel = rel[keep]
            c_sh = shared[keep]
            hist = [int(np.count_nonzero(
                (c_rel >= lo) & (c_rel < hi_)))
                for lo, hi_ in BANDS]
            fq.write(json.dumps({
                "a": pi, "kind": kind, "len_a": int(la_kind),
                "n_ge40": int(n_ge40),
                "hist": hist,
                "ms": round((time.time() - tq) * 1000, 1)}) + "\n")
            if kind == "exact":
                skeep = c_rel >= 0.70
            else:
                skeep = c_rel >= 0.90
            for k_, v_, r_ in zip(c_idx[skeep].tolist(),
                                  c_sh[skeep].tolist(),
                                  c_rel[skeep].tolist()):
                fp.write(json.dumps({"a": pi, "b": int(k_), "kind": kind,
                                     "shared": int(v_), "len_a": int(la_kind),
                                     "len_b": int(lb_arr[k_]),
                                     "rel": round(float(r_), 4)}) + "\n")
        if n_q % 500 == 0:
            fq.flush()
            fp.flush()
            el = time.time() - t0
            print(f"  {qi + 1}/{hi} queries "
                  f"({el:.0f}s, {el / n_q * 1000:.0f} ms/query)", flush=True)
    fq.close()
    fp.close()
    el = time.time() - t0
    print(f"chunk done: {n_q} queries in {el:.0f}s "
          f"({el / max(1, n_q) * 1000:.0f} ms/query avg)", flush=True)
    if hi < len(query_ids):
        print(f"next: --start {hi}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
