# -*- coding: utf-8 -*-
"""Generate all manuscript figures from runs/*/ results.
Pipeline per writing_conventions.md: matplotlib -> SVG (fonts as paths)
-> Inkscape -> EMF in results/figures/.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
FIGDIR = ROOT / "results/figures"
FIGDIR.mkdir(parents=True, exist_ok=True)
INKSCAPE = r"C:\Program Files\Inkscape\bin\inkscape.exe"

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "DejaVu Serif"],
    "font.size": 9,
    "axes.titlesize": 9,
    "axes.labelsize": 9,
    "legend.fontsize": 7.5,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "svg.fonttype": "path",   # text -> curves: zero font risk in Word
    "figure.dpi": 150,
})


def load(name: str) -> list[dict]:
    p = ROOT / f"runs/{name}"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()
            if l.strip()]


def save(fig, name: str) -> None:
    svg = FIGDIR / f"{name}.svg"
    emf = FIGDIR / f"{name}.emf"
    fig.savefig(svg, bbox_inches="tight")
    plt.close(fig)
    subprocess.run([INKSCAPE, str(svg), "--export-type=emf",
                    f"--export-filename={emf}"], check=True,
                   capture_output=True)
    print(f"  {emf.name}", flush=True)


# ---------------------------------------------------------------- fig 1
def fig1_architecture() -> None:
    fig, ax = plt.subplots(figsize=(6.8, 2.1))
    ax.axis("off")

    def box(x, y, w, h, text, fc="#eef3fb"):
        ax.add_patch(plt.Rectangle((x, y), w, h, fc=fc, ec="#333",
                                   lw=0.8, zorder=2))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
                fontsize=8, zorder=3)

    def arrow(x0, x1, y=0.62, text=""):
        ax.annotate("", xy=(x1, y), xytext=(x0, y),
                    arrowprops=dict(arrowstyle="-|>", lw=1.1, color="#333"))
        if text:
            ax.text((x0 + x1) / 2, y + 0.075, text, ha="center",
                    fontsize=7, style="italic")

    box(0.00, 0.35, 1.15, 0.55, "symbolic corpus\n(item-set index)")
    box(1.45, 0.35, 1.55, 0.55, "L1 tolerant screen\nrare-first, anytime\nprovable recall bound")
    box(3.35, 0.35, 1.35, 0.55, "L2 verbatim\nre-rank top-C")
    box(4.95, 0.35, 1.75, 0.55, "L3 structural confirm\nanchored ordered chain\nstrict tolerance, rho")
    box(6.95, 0.35, 1.05, 0.55, "ranked\ncandidates\n+ evidence")
    arrow(1.15, 1.45)
    arrow(3.00, 3.35)
    arrow(4.70, 4.95)
    arrow(6.70, 6.95)
    ax.text(0.575, 0.14, "guarantee: no true copy missed (L1)",
            ha="center", fontsize=7, style="italic")
    ax.text(5.825, 0.14, "decision-grade precision (L3)",
            ha="center", fontsize=7, style="italic")
    ax.set_xlim(-0.05, 8.1)
    ax.set_ylim(0, 1.05)
    save(fig, "fig1_architecture")


# ---------------------------------------------------------------- fig 2
def fig2_scaling() -> None:
    rows = sorted(load("e4/scaling.jsonl"), key=lambda r: r["n_pieces"])
    n = [r["n_pieces"] for r in rows]
    build = [r["ours"]["build_secs"] for r in rows]
    p50 = [r["ours"]["query_p50_ms"] for r in rows]
    fig, ax = plt.subplots(figsize=(3.5, 2.6))
    ax.plot(n, build, "o-", ms=3.5, lw=1, color="#1f5fb4",
            label="index build (s)")
    ax.plot(n, p50, "s--", ms=3.5, lw=1, color="#c0392b",
            label="query p50 (ms)")
    jn = [r["n_pieces"] for r in rows if "jaccard_scan" in r]
    jp = [r["jaccard_scan"]["query_p50_ms"] for r in rows
          if "jaccard_scan" in r]
    ax.plot(jn, jp, "^:", ms=4, lw=1, color="#7f8c8d",
            label="Jaccard scan p50 (ms), infeasible beyond 10k")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("corpus size (pieces)")
    ax.set_ylabel("time (s / ms, log)")
    ax.grid(True, which="both", lw=0.3, alpha=0.4)
    ax.legend(loc="lower right")
    recall = [r["ours"]["recall"] for r in rows]
    ok = all(r.split("/")[0] == r.split("/")[1] for r in recall)
    ax.set_title(f"planted recall = 100% at all sizes (n={len(rows)})"
                 if ok else "planted recall varies")
    save(fig, "fig2_scaling")


# ---------------------------------------------------------------- fig 3
def fig3_anytime() -> None:
    rows = [r for r in load("e3/anytime.jsonl") if r["length_s"] == 16]
    fig, ax = plt.subplots(figsize=(3.5, 2.6))
    style = {"rare": ("o-", "#1f5fb4"), "random": ("s--", "#27ae60"),
             "hot": ("^:", "#c0392b")}
    for order, (st, c) in style.items():
        sub = [r for r in rows if r["order"] == order]
        fr = sorted({r["fraction"] for r in sub})
        mean_rem, found = [], []
        for f in fr:
            cell = [r for r in sub if r["fraction"] == f]
            mean_rem.append(float(np.mean([r["n_hits"] + r["remaining_bound"]
                                           for r in cell])))
            found.append(np.mean([r["donor_found"] for r in cell]))
        ax.plot(fr, mean_rem, st, ms=3.5, lw=1, color=c,
                label=f"{order}-first")
    ax.set_yscale("log")
    ax.set_xlabel("budget (fraction of positions processed)")
    ax.set_ylabel("open candidates (bound)")
    ax.grid(True, which="both", lw=0.3, alpha=0.4)
    ax.legend(loc="upper right")
    ax.set_title("anytime behaviour, 16 s spans")
    save(fig, "fig3_anytime")


# ---------------------------------------------------------------- fig 4
def fig4_bounds() -> None:
    rows = load("e2/bounds.jsonl")
    b = np.array([r["bound"] for r in rows])
    s = np.array([r["donor_score"] for r in rows])
    g = np.array([r["guaranteed"] for r in rows])
    fig, ax = plt.subplots(figsize=(3.5, 2.6))
    ax.scatter(b[~g], s[~g], s=8, c="#bdc3c7", label="not guaranteed")
    ax.scatter(b[g], s[g], s=8, c="#1f5fb4", label="guaranteed cells")
    lim = max(b.max(), s.max()) * 1.05
    ax.plot([0, lim], [0, lim], "k--", lw=0.8)
    ax.text(lim * 0.62, lim * 0.80, "measured = bound", fontsize=7,
            rotation=24)
    ax.set_xlabel("theoretical evidence lower bound")
    ax.set_ylabel("measured donor evidence")
    ax.legend(loc="lower right")
    viol = int(np.sum(s < b))
    ax.set_title(f"337 cells, {viol} bound violations")
    save(fig, "fig4_bounds")


# ---------------------------------------------------------------- fig 5
def fig5_cascade() -> None:
    rows = load("e17/cascade.jsonl")
    n = len(rows)
    # three families of operating points
    pts = []
    for f_ in (0.25, 0.5, 0.75):
        rec = np.mean([r["donor_st"] >= max(8, int(r["lenq"] * f_))
                       for r in rows])
        fp = np.mean([any(s >= max(8, int(r["lenq"] * f_)) for s in r["pool_st"])
                      for r in rows])
        pts.append((fp, rec, f"L1 screen t={f_}"))
    for tau in (16, 20, 25, 30):
        rec = np.mean([r["donor_sv"] >= tau for r in rows])
        fp = np.mean([any(s >= tau for s in r["pool_sv"]) for r in rows])
        pts.append((fp, rec, "L2 rank"))
    for c in (20, 50):
        for rho in (0.4, 0.5):
            ret = np.array([r["retention"][str(c)] == 1 for r in rows])
            conf = np.array([r[f"cascade_C{c}"]["rho_grid"][str(rho)][
                "donor_confirmed"] for r in rows])
            rec = float((ret & conf).mean())
            fp = float(np.mean([len(r[f"cascade_C{c}"]["rho_grid"][str(rho)][
                "fp"]) > 0 for r in rows]))
            pts.append((fp, rec, f"cascade C={c}"))
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(6.8, 2.6))
    seen = set()
    for fp, rec, lab in pts:
        fam = lab.split()[0]
        mk = {"L1": "o", "L2": "s", "cascade": "^"}[fam]
        c = {"L1": "#c0392b", "L2": "#27ae60", "cascade": "#1f5fb4"}[fam]
        if fam not in seen:
            ax.plot(fp, rec, mk, ms=6, color=c, label=fam, ls="None")
            seen.add(fam)
        else:
            ax.plot(fp, rec, mk, ms=6, color=c, ls="None")
        if fam == "cascade":
            ax.annotate(lab.split()[1], (fp, rec), textcoords="offset points",
                        xytext=(4, -9), fontsize=6)
    ax.set_xlabel("fragment-level false-positive rate")
    ax.set_ylabel("donor recall")
    ax.set_xlim(-0.03, 1.03)
    ax.set_ylim(0.3, 1.03)
    ax.grid(True, lw=0.3, alpha=0.4)
    ax.legend(loc="lower left")
    ax.set_title("(a) operating points, hard negatives")
    cs = [5, 10, 20, 50]
    ret = [np.mean([r["retention"][str(c)] for r in rows]) for c in cs]
    ax2.bar([str(c) for c in cs], ret, color="#1f5fb4", width=0.55)
    ax2.axhline(0.99, ls="--", lw=0.8, c="#c0392b")
    ax2.text(1.6, 0.9835, "union feed target 99%", fontsize=6.5,
             color="#c0392b")
    ax2.set_ylim(0.75, 1.01)
    ax2.set_xlabel("candidate set size C")
    ax2.set_ylabel("donor retention (top-C)")
    ax2.set_title("(b) candidate retention")
    fig.tight_layout()
    save(fig, "fig5_cascade")


# ---------------------------------------------------------------- fig 6
def fig6_memorization() -> None:
    rows = load("e62/memorization.jsonl")
    lambdas = [0.0, 0.25, 0.5, 0.75, 1.0]
    orders = [2, 4, 8]
    det = {m: [] for m in orders}
    src = {m: [] for m in orders}
    for m in orders:
        for lam in lambdas:
            cell = [r for r in rows if r["m"] == m and r["lam"] == lam]
            det[m].append(np.mean([r["confirmed"] for r in cell]))
            src[m].append(np.mean([r["is_source"] for r in cell]))
    x = np.arange(len(lambdas))
    w = 0.26
    fig, ax = plt.subplots(figsize=(3.5, 2.6))
    for i, m in enumerate(orders):
        ax.bar(x + (i - 1) * w, det[m], w, label=f"m={m}",
               color=["#9db8d9", "#4a7ebb", "#1f3f73"][i])
        ax.plot(x + (i - 1) * w, src[m], "k_", ms=5)
    ax.plot([], [], "k_", ms=5, label="source attribution")
    ax.set_xticks(x, [str(l) for l in lambdas])
    ax.set_xlabel("copy probability lambda")
    ax.set_ylabel("detection rate")
    ax.set_ylim(0, 1.09)
    ax.grid(True, axis="y", lw=0.3, alpha=0.4)
    ax.legend(loc="upper left")
    ax.set_title("memorization spectrum, 750 generated pieces")
    save(fig, "fig6_memorization")


# ---------------------------------------------------------------- fig 7
def fig7_case() -> None:
    import pickle
    store = pickle.loads((ROOT / "runs/e63/alignments.pkl").read_bytes())
    case = store["partial_reuse_synth"]
    na, nb = case["notes_a"], case["notes_b"]
    ia = np.arange(len(na[0]))
    ib = np.arange(len(nb[0]))
    pairs = case["pairs"]
    fig, ax = plt.subplots(figsize=(3.5, 2.6))
    ax.plot(ia, ia * 0 + 1, "|", ms=3, color="#bdc3c7")
    ax.plot(ib * 0 + 1, ib, "|", ms=3, color="#bdc3c7")
    if pairs:
        pi = [p[0] for p in pairs]
        pj = [p[1] for p in pairs]
        ax.plot(pi, pj, ".", ms=1.2, color="#c0392b")
    ax.set_xlabel("query piece note index")
    ax.set_ylabel("corpus piece 574 note index")
    ax.set_title("spliced-span localization (30 s segment)")
    ax.grid(True, lw=0.3, alpha=0.4)
    save(fig, "fig7_case")


ALL = {n: f for n, f in list(globals().items()) if n.startswith("fig")}
if __name__ == "__main__":
    which = sys.argv[1:] or list(ALL)
    for name in which:
        print(f"[{name}]", flush=True)
        ALL[name]()
    print("done ->", FIGDIR)
