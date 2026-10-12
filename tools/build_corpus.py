# -*- coding: utf-8 -*-
"""G1.2/G1.3: LMD-full parquet shards -> per-piece FIMI transactions.

Source: roszcz/lakh-lmd-full (HF mirror of Lakh MIDI v0.1, 174,300 pieces,
55 parquet shards). Schema per row: notes = struct of parallel arrays
(duration[], end[], pitch[], start[], velocity[]) + source (lakh midi path).

Timing: LMD-full rows carry seconds, not ticks. We set file_tpb = 1000 and
treat 1 tick = 1 ms; EncodingConfig then quantizes onto a 125 ms grid
(tpb=8). Channel is absent from the schema -> use_channel=False.

Outputs under data/processed/lmd/:
  <tier>.txt          FIMI file, one transaction per piece (original ids)
  <tier>.pieces.json  ordered list of {idx, source}
  <tier>.meta.json    config, sha256, counts
Tiers: fixed-seed samples of 10k / 100k / full.

Usage:
  python tools/build_corpus.py --shards data/raw/lmd_parquet \
      --out data/processed/lmd --tiers 10000 100000 0 --seed 42 [--limit N]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from adapter.midi_encode import EncodingConfig, Event, events_to_items  # noqa: E402
from adapter.engines import sha256_file  # noqa: E402

import duckdb  # noqa: E402


def row_to_items(starts, ends, pitches, vels, cfg: EncodingConfig) -> set[int]:
    """numpy arrays per piece -> item set. 1 tick = 1 ms, file_tpb = 1000."""
    if starts is None or len(starts) == 0:
        return set()
    order = sorted(range(len(starts)), key=lambda i: (starts[i], pitches[i]))
    events = []
    for i in order:
        dur_ms = int(round((float(ends[i]) - float(starts[i])) * 1000))
        events.append(Event(
            onset_tick=int(round(float(starts[i]) * 1000)),
            pitch=int(pitches[i]),
            duration_tick=max(1, dur_ms),
            channel=0,
            velocity=int(vels[i]),
        ))
    items, _ = events_to_items(events, 1000, cfg)
    return items


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shards", default="data/raw/lmd_parquet")
    ap.add_argument("--out", default="data/processed/lmd")
    ap.add_argument("--tiers", type=int, nargs="+", default=[10000, 100000, 0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--limit", type=int, default=0, help="debug: cap pieces")
    ap.add_argument("--tpb", type=int, default=8)
    ap.add_argument("--dur-bins", type=int, default=16)
    ap.add_argument("--ioi-bins", type=int, default=16)
    ap.add_argument("--vel-bins", type=int, default=8)
    args = ap.parse_args()

    shards = sorted(Path(args.shards).glob("*.parquet"))
    if not shards:
        print(f"no parquet shards in {args.shards}")
        return 2
    cfg = EncodingConfig(tpb=args.tpb, dur_bins=args.dur_bins,
                         ioi_bins=args.ioi_bins, vel_bins=args.vel_bins,
                         use_channel=False)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    all_items: list[set[int]] = []
    all_src: list[str] = []
    t0 = time.time()
    CHUNK = 500
    for si, sh in enumerate(shards):
        n_done = 0
        while True:
            df = con.execute(
                f"SELECT source, notes.start AS s, notes.\"end\" AS e, "
                f"notes.pitch AS p, notes.velocity AS v "
                f"FROM read_parquet('{str(sh).replace(chr(39), chr(39)*2)}') "
                f"LIMIT {CHUNK} OFFSET {n_done}"
            ).df()
            if len(df) == 0:
                break
            for _, row in df.iterrows():
                src = row["source"]
                all_items.append(row_to_items(row["s"], row["e"], row["p"],
                                              row["v"], cfg))
                all_src.append(src["filenames"][0] if isinstance(src, dict)
                               else str(src))
            n_done += len(df)
            if args.limit and len(all_items) >= args.limit:
                break
        if args.limit and len(all_items) >= args.limit:
            break
        print(f"[{time.time()-t0:6.1f}s] shard {si}: cumulative {len(all_items)} pieces",
              flush=True)
    if args.limit:
        all_items = all_items[:args.limit]
        all_src = all_src[:args.limit]
    n = len(all_items)
    print(f"encoded {n} pieces in {time.time()-t0:.0f}s", flush=True)

    rng = random.Random(args.seed)
    for tier in args.tiers:
        size = n if tier == 0 else min(tier, n)
        idx = sorted(rng.sample(range(n), size)) if size < n else list(range(n))
        name = "full" if tier == 0 else f"{tier//1000}k"
        fimi = out / f"{name}.txt"
        with open(fimi, "w", encoding="utf-8") as f:
            for i in idx:
                f.write(" ".join(str(x) for x in sorted(all_items[i])))
                f.write("\n")
        pieces = out / f"{name}.pieces.json"
        pieces.write_text(json.dumps(
            [{"idx": i, "source": all_src[i]} for i in idx], indent=0))
        meta = {
            "dataset": "roszcz/lakh-lmd-full (Lakh MIDI v0.1)",
            "encoding": cfg.param_hash(),
            "seed": args.seed,
            "n_pieces": size,
            "sha256_fimi": sha256_file(fimi),
            "sha256_pieces": sha256_file(pieces),
        }
        (out / f"{name}.meta.json").write_text(json.dumps(meta, indent=2))
        print(f"tier {name}: {size} pieces -> {fimi}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
