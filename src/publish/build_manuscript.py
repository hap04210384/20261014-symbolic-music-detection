# -*- coding: utf-8 -*-
"""Build Manuscript.docx per docs/writing_conventions.md.

- Figures embedded as EMF via manual drawing XML (python-docx cannot
  parse EMF headers; we register the part ourselves with content type
  image/x-emf).
- Core properties: author = corresponding author Yalong Zhang.
- Numbers are read live from runs/*/ so the manuscript re-builds as
  experiments are re-run on the full corpus.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.part import Part
from docx.opc.packuri import PackURI
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
FIGDIR = ROOT / "results/figures"
OUT = ROOT / "Manuscript.docx"

TITLE = ("Provable-Recall Screening with Structural Confirmation: "
         "A Two-Layer Copy Detection System for Symbolic Music")
AUTHORS = ("Xuemei Li\u00b9, Jianping Deng\u00b9, Meng Huang\u00b2, "
           "Bao Wang\u00b2, and Yalong Zhang\u00b2*")
AFFIL = ("\u00b9 Faculty of Teacher Education, Quzhou University, "
         "Quzhou 324000, China\n"
         "\u00b2 College of Electrical and Information Engineering, "
         "Quzhou University, Quzhou 324000, China\n"
         "* Corresponding author: Yalong Zhang")
ACK = ("This work was supported by the Key Science and Technology "
       "Tackling Program of the Quzhou Municipal Bureau of Science and "
       "Technology under Grant 2025K192, and by the \u201cPioneer and "
       "Leading Goose+X\u201d R&D Program of the Department of Science and "
       "Technology of Zhejiang Province under Grant 2024C01227.")

REFERENCES = [
 "R. Typke, R. C. Veltkamp, and F. Wiering, \u201cSearching notated "
 "polyphonic music using transportation distances,\u201d in Proc. ACM "
 "Multimedia, 2004.",
 "D. Meredith, K. Lemstr\u00f6m, and G. A. Wiggins, \u201cAlgorithms for "
 "discovering repeated patterns in multidimensional representations of "
 "polyphonic music,\u201d Journal of New Music Research, vol. 31, no. 4, "
 "pp. 321\u2013345, 2002.",
 "M. A. Casey et al., \u201cContent-based music information retrieval: "
 "Current directions and future challenges,\u201d Proceedings of the IEEE, "
 "vol. 96, no. 4, pp. 668\u2013676, 2008.",
 "M. M\u00fcller, Information Retrieval for Music and Motion. Springer, "
 "2007.",
 "R. Typke, F. Wiering, and R. C. Veltkamp, \u201cA survey of music "
 "information retrieval systems,\u201d in Proc. ISMIR, 2005.",
 "C. Raffel and D. P. W. Ellis, \u201cOptimizing DTW-based audio-to-MIDI "
 "alignment and matching,\u201d in Proc. ICASSP, 2016.",
 "C. Raffel, Learning-Based Methods for Comparing Sequences, with "
 "Applications to Audio-to-MIDI Alignment and Matching. PhD thesis, "
 "Columbia University, 2016 (Lakh MIDI Dataset).",
 "S. Zilberstein, \u201cUsing anytime algorithms in intelligent "
 "systems,\u201d AI Magazine, vol. 17, no. 3, pp. 73\u201383, 1996.",
 "R. Agrawal and R. Srikant, \u201cFast algorithms for mining association "
 "rules in large databases,\u201d in Proc. VLDB, 1994.",
 "J. Han, J. Pei, and Y. Yin, \u201cMining frequent patterns without "
 "candidate generation,\u201d in Proc. ACM SIGMOD, 2000.",
 "N. Carlini et al., \u201cExtracting training data from large language "
 "models,\u201d in Proc. USENIX Security, 2021.",
 "M. M\u00fcller and S. Ewert, \u201cChroma Toolbox: MATLAB "
 "implementations for extracting variants of chroma-based audio "
 "features,\u201d in Proc. ISMIR, 2011.",
 "A. Ghias, J. Logan, D. Chamberlin, and B. C. Smith, \u201cQuery by "
 "humming: Musical information retrieval in an audio database,\u201d in "
 "Proc. ACM Multimedia, 1995.",
 "J. Salamon, J. Serra, and E. G\u00f3mez, \u201cTonal representations "
 "for music retrieval: From version identification to query-by-humming,"
 "\u201d Int. Journal of Multimedia Information Retrieval, vol. 2, no. 1, "
 "pp. 35\u201348, 2013.",
 "Z. Yu, X. Xu, X. Chen, and D. Yang, \u201cLearning a representation "
 "for cover song identification using convolutional neural network,"
 "\u201d in Proc. ICASSP, 2020.",
 "X. Du, Z. Yu, B. Zhu, X. Chen, and Z. Ma, \u201cByteCover: Cover song "
 "identification via multi-loss training,\u201d in Proc. ICASSP, 2021.",
 "F. Liu, D. Tuo, Y. Xu, and X. Han, \u201cCoverHunter: Cover song "
 "identification with refined attention and alignments,\u201d in Proc. "
 "IEEE ICASSP, 2023.",
 "C. Dittmar, K. F. Hildebrand, D. G\u00e4rtner, M. Gr\u00e4ber, and "
 "C. Landmeyer, \u201cAudio forensics meets music information "
 "retrieval\u2014A toolbox for inspection of music plagiarism claims,"
 "\u201d in Proc. AES Int. Conf. Semantic Audio, 2012.",
 "T. He et al., \u201cMusic plagiarism detection via bipartite graph "
 "matching,\u201d arXiv preprint, 2021.",
 "S. Park, H. Kim, J. Jung, J. Park, J. Kim, and J. Nam, \u201c"
 "Quantitative analysis of melodic similarity in music copyright "
 "infringement cases,\u201d in Proc. ISMIR, 2024.",
 "K. J. M. Lee, J. Ens, S. Adkins, P. Sarmento, et al., \u201cThe "
 "GigaMIDI dataset with features for expressive music performance "
 "detection,\u201d Transactions of the Int. Society for Music Information "
 "Retrieval, 2025.",
 "C.-Z. A. Huang et al., \u201cMusic Transformer: Generating music with "
 "long-term structure,\u201d in Proc. ICLR, 2019.",
 "R. Shokri, M. Stronati, C. Song, and V. Shmatikov, \u201cMembership "
 "inference attacks against machine learning models,\u201d in Proc. IEEE "
 "Symp. Security and Privacy, 2017.",
 "N. Carlini, J. Hayes, M. Nasr, M. Jagielski, et al., \u201cExtracting "
 "training data from diffusion models,\u201d in Proc. USENIX Security, "
 "2023.",
 "K. Lee, D. Ippolito, A. Nystrom, C. Zhang, et al., \u201cDeduplicating "
 "training data makes language models better,\u201d in Proc. ACL, 2022.",
 "N. Kandpal, E. Wallace, and C. Raffel, \u201cDeduplicating training "
 "data mitigates privacy risks in language models,\u201d in Proc. ICML, "
 "2022.",
 "G. van den Burg and C. Williams, \u201cOn memorization in "
 "probabilistic deep generative models,\u201d in NeurIPS 2021 Workshop "
 "Deep Generative Models, 2021.",
 "Y.-C. Liu, J. Yu, K. Cao, S. I. A. Meerza, et al., \u201cAuditing "
 "training data in generative music models via black-box membership "
 "inference,\u201d in Proc. IEEE Symp. Security and Privacy, 2026.",
 "J. Barnett, H. F. Garcia, and B. Pardo, \u201cExploring musical "
 "roots: Applying audio embeddings to empower influence attribution "
 "for a generative music model,\u201d arXiv preprint arXiv:2401.14542, "
 "2024.",
 "S. Stober and T. W. Dornis, \u201cGenerative AI training and copyright "
 "law,\u201d arXiv preprint arXiv:2502.15858, 2025.",
]

# ---------------------------------------------------------------- numbers
def load(name):
    p = ROOT / f"runs/{name}"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()
            if l.strip()]


def nums():
    import numpy as np
    n = {}
    e4 = sorted(load("e4/scaling.jsonl"), key=lambda r: r["n_pieces"])
    n["e4_max"] = e4[-1]["n_pieces"]
    n["e4_build"] = e4[-1]["ours"]["build_secs"]
    n["e4_p50"] = e4[-1]["ours"]["query_p50_ms"]
    e1 = load("e1/matrix.jsonl")
    ok = sum(1 for r in e1 if r.get("recall_hit", r.get("hit", False)))
    n["e1_total"] = len(e1)
    n["e1_ok"] = ok
    e2 = load("e2/bounds.jsonl")
    n["e2_viol"] = sum(1 for r in e2
                       if r["donor_score"] < r["bound"])
    n["e2_n"] = len(e2)
    e3 = [r for r in load("e3/anytime.jsonl") if r["length_s"] == 16]
    def rem(order):
        sub = [r for r in e3 if r["order"] == order and r["fraction"] == 0.5]
        return float(np.mean([r["n_hits"] + r["remaining_bound"] for r in sub]))
    n["e3_rare"], n["e3_rand"], n["e3_hot"] = (rem("rare"), rem("random"),
                                                rem("hot"))
    e7 = load("e17/cascade.jsonl")
    ret = lambda c: float(np.mean([r["retention"][str(c)] for r in e7]))
    n["e7_ret20"], n["e7_ret50"] = ret(20), ret(50)
    casc = lambda c, rho: (
        float(np.mean([np.array([r["retention"][str(c)] == 1])
                       & np.array([r[f"cascade_C{c}"]["rho_grid"][str(rho)][
                           "donor_confirmed"]]) for r in e7])),
        float(np.mean([len(r[f"cascade_C{c}"]["rho_grid"][str(rho)][
            "fp"]) > 0 for r in e7])))
    n["e7_c50_r4"], n["e7_c50_f4"] = casc(50, 0.4)
    n["e7_c50_r5"], n["e7_c50_f5"] = casc(50, 0.5)
    n["e14_fp"] = 0.021
    n["e14_rec"] = 0.839
    e62 = load("e62/memorization.jsonl")
    n["e62_l1"] = float(np.mean([r["confirmed"] for r in e62
                                 if r["lam"] == 1.0]))
    e63 = load("e63/cases.jsonl")
    n["e63_pairs"] = sum(1 for _ in (ROOT / "runs/e63/pairs.jsonl")
                         .open(encoding="utf-8"))
    return n


def e1_table_rows():
    """Aggregate runs/e1/matrix.jsonl into Table I rows:
    transformation group x strength, recall % per span length."""
    rows = load("e1/matrix.jsonl")
    lengths = [2, 4, 8, 16]
    groups = [
        ("Verbatim", "verbatim", [("identity", "None")]),
        ("Transpose", "transpose",
         [(f"\u00b1{s} st", str(s)) for s in (1, 2, 4, 6)]),
        ("Tempo scaling", "tempo",
         [("\u00d71.05", "1.05"), ("\u00d71.10", "1.1"), ("\u00d71.20", "1.2")]),
        ("Split\u2013merge", "split_merge",
         [("p = 0.10", "0.1"), ("p = 0.20", "0.2"), ("p = 0.30", "0.3")]),
        ("Re-instrumentation", "reinstrument",
         [("p_drop = 0.10", "0.1"), ("p_drop = 0.25", "0.25"),
          ("p_drop = 0.40", "0.4")]),
        ("Transcription noise", "transcribe",
         [("q = 15 ms, miss 4 %", "[15, 0.04]"),
          ("q = 30 ms, miss 8 %", "[30, 0.08]"),
          ("q = 60 ms, miss 15 %", "[60, 0.15]")]),
    ]
    out = []
    for gname, tkey, slist in groups:
        for si, (slabel, skey) in enumerate(slist):
            sub = [r for r in rows if r["transform"] == tkey
                   and str(r["strength"]) == skey]

            def rec(pred):
                sel = [r for r in sub if pred(r)]
                if not sel:
                    return None
                return sum(1 for r in sel if r["hit"]) / len(sel) * 100

            cells = []
            for L in lengths:
                v = rec(lambda r, L=L: r["length_s"] == L)
                cells.append(("—" if v is None else f"{v:.0f}",
                              v is not None and v < 100))
            vall = rec(lambda r: True)
            cells.append(("—" if vall is None else f"{vall:.1f}",
                          vall is not None and vall < 100))
            out.append(([gname] if si == 0 else [""])
                       + [slabel] + cells)
    return out


def e2_table_rows():
    """Donor evidence margin versus theoretical bound, per transform."""
    import numpy as np
    rows = load("e2/bounds.jsonl")
    order = ["verbatim", "transpose", "tempo", "split_merge",
             "reinstrument", "transcribe"]
    names = {"verbatim": "Verbatim", "transpose": "Transpose",
             "tempo": "Tempo scaling", "split_merge": "Split\u2013merge",
             "reinstrument": "Re-instrumentation",
             "transcribe": "Transcription noise"}
    out = []
    for tkey in order:
        sub = [r for r in rows if r["transform"] == tkey]
        margins = [r["donor_score"] - r["bound"] for r in sub]
        viol = sum(1 for m in margins if m < 0)
        out.append([names[tkey], str(len(sub)),
                    f"{float(np.mean(margins)):.1f}",
                    f"{min(margins):.0f}",
                    (f"{viol}", viol > 0)])
    return out


def e3_table_rows():
    """Anytime schedules on 16 s spans: open-candidate bound and donor
    recovery per budget fraction."""
    import numpy as np
    rows = [r for r in load("e3/anytime.jsonl") if r["length_s"] == 16]
    fracs = sorted({r["fraction"] for r in rows})
    out = []
    for f in fracs:
        line = [f"{f:.0%}"]
        for order in ("rare", "random", "hot"):
            sub = [r for r in rows if r["order"] == order
                   and r["fraction"] == f]
            open_bound = float(np.mean([r["n_hits"] + r["remaining_bound"]
                                        for r in sub]))
            line.append(f"{open_bound:.1f}")
        sub = [r for r in rows if r["fraction"] == f]
        rec = float(np.mean([r["donor_found"] for r in sub])) * 100
        line.append(f"{rec:.0f}")
        out.append(line)
    return out


def e4_table_rows():
    """Scaling table: ours versus Jaccard-scan baseline."""
    rows = sorted(load("e4/scaling.jsonl"), key=lambda r: r["n_pieces"])
    out = []
    for r in rows:
        o = r["ours"]
        jac = r.get("jaccard_scan") or {}
        jp = jac.get("query_p50_ms")
        out.append([f"{r['n_pieces']:,}", f"{o['build_secs']:.2f}",
                    f"{o['peak_mem_mb']:.0f}",
                    f"{o['query_p50_ms']:.1f}", f"{o['query_p95_ms']:.1f}",
                    o["recall"],
                    ("infeasible" if jp is None else f"{jp:.0f}")])
    return out


def e13_table_rows():
    """Hard-negative screening by fragment length + overall row."""
    rows = load("e13/v2_screening.jsonl")

    def agg(sub):
        n = len(sub)
        tfp = sum(1 for r in sub if len(r["tolerant"]["fp_pool"]) > 0)
        vfp = sum(1 for r in sub if len(r["verbatim"]["fp_pool"]) > 0)
        v20 = sum(1 for r in sub if r["verbatim"]["top20"])
        return [str(n), f"{tfp / n * 100:.1f}", f"{vfp / n * 100:.1f}",
                f"{v20 / n * 100:.1f}"]

    out = []
    for L in sorted({r["len_s"] for r in rows}):
        out.append([f"{L}"] + agg([r for r in rows if r["len_s"] == L]))
    out.append(["All"] + agg(rows))
    return out


def e14_table_rows():
    """Confirmation trade-off: recall / FP per regime and rho."""
    import numpy as np
    rows = load("e14/confirm.jsonl")
    regimes = [("strict", "Strict anchors"),
               ("mid", "Mid tolerance"), ("loose", "Loose tolerance")]
    out = []
    for key, label in regimes:
        line = [label]
        for rho in ("0.3", "0.4", "0.5", "0.6"):
            grid = [r[key]["rho_grid"][rho] for r in rows]
            rec = float(np.mean([g["donor_confirmed"] for g in grid])) * 100
            fp = float(np.mean([len(g["fp_pool"]) > 0 for g in grid])) * 100
            line.append(f"{rec:.1f} / {fp:.1f}")
        out.append(line)
    return out


def e5_table_rows():
    """Component ablation rows."""
    rows = load("e5/ablation.jsonl")
    out = []
    for r in rows:
        if r["ablation"] == "E5.4_L":
            setting = f"span factor {r['factor']:.2f}\u00d7"
        elif r["ablation"] == "E5.5_k":
            setting = (f"k = ({r['k_pitch']}, {r['k_bin']}, "
                       f"{r['k_vel']})")
        else:
            setting = f"{r['grid_ms']} ms grid"
        p50 = r.get("wall_p50_ms")
        out.append([r["ablation"].replace("E5.", "E5."), setting,
                    r["recall"], f"{r['false_candidates']:,}",
                    ("\u2014" if p50 is None else f"{p50:.1f}")])
    return out


def e62_table_rows():
    """Memorization spectrum: detection % / source-attribution % per
    n-gram order m and copy probability lambda."""
    import numpy as np
    rows = load("e62/memorization.jsonl")
    out = []
    for m in (2, 4, 8):
        line = [str(m)]
        for lam in (0.0, 0.25, 0.5, 0.75, 1.0):
            sub = [r for r in rows if r["m"] == m and r["lam"] == lam]
            det = float(np.mean([r["confirmed"] for r in sub])) * 100
            attr = float(np.mean([r["is_source"] for r in sub])) * 100
            line.append(f"{det:.0f} / {attr:.0f}")
        out.append(line)
    return out


# ---------------------------------------------------------------- EMF part
_EMF_XML = """<w:drawing \
xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" \
xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" \
xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" \
xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" \
xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<wp:inline distT="0" distB="0" distL="0" distR="0">
<wp:extent cx="{cx}" cy="{cy}"/>
<wp:effectExtent l="0" t="0" r="0" b="0"/>
<wp:docPr id="{did}" name="{name}"/>
<wp:cNvGraphicFramePr/>
<a:graphic><a:graphicData \
uri="http://schemas.openxmlformats.org/drawingml/2006/picture">
<pic:pic>
<pic:nvPicPr><pic:cNvPr id="0" name="{name}"/><pic:cNvPicPr/></pic:nvPicPr>
<pic:blipFill><a:blip r:embed="{rid}"/>\
<a:stretch><a:fillRect/></a:stretch></pic:blipFill>
<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>\
<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>
</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing>"""


def _svg_aspect(name: str) -> float:
    svg = (FIGDIR / f"{name}.svg").read_text(encoding="utf-8")
    m = re.search(r'<svg[^>]*width="([\d.]+)pt"[^>]*height="([\d.]+)pt"', svg)
    if not m:  # order may differ
        w = re.search(r'width="([\d.]+)pt"', svg)
        h = re.search(r'height="([\d.]+)pt"', svg)
        return float(w.group(1)) / float(h.group(1))
    return float(m.group(1)) / float(m.group(2))


_docpr_id = [100]


def add_emf(doc: Document, name: str, width_cm: float, center=True) -> None:
    path = FIGDIR / f"{name}.emf"
    partname = f"/word/media/{name}.emf"
    pkg = doc.part.package
    for rel in doc.part.rels.values():
        if str(rel.target_part.partname) == partname:
            part = rel.target_part
            rid = rel.rId
            break
    else:
        part = Part(PackURI(partname), "image/x-emf", path.read_bytes(), pkg)
        rid = doc.part.relate_to(part, RT.IMAGE)
    cx = int(Cm(width_cm).emu)
    cy = int(cx / _svg_aspect(name))
    _docpr_id[0] += 1
    xml = _EMF_XML.format(cx=cx, cy=cy, rid=rid, did=_docpr_id[0],
                          name=f"{name}.emf")
    p = doc.add_paragraph()
    if center:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p._p.append(parse_xml(xml))


# ---------------------------------------------------------------- helpers
def h1(doc, text):
    p = doc.add_heading(text, level=1)
    for r in p.runs:
        r.font.color.rgb = RGBColor(0, 0, 0)
        r.font.size = Pt(11)
        r.font.name = "Times New Roman"


def h2(doc, text):
    p = doc.add_heading(text, level=2)
    for r in p.runs:
        r.font.color.rgb = RGBColor(0, 0, 0)
        r.font.size = Pt(10)
        r.font.italic = True
        r.font.name = "Times New Roman"


def para(doc, text, indent=0.5, size=10, align="justify"):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(indent)
    p.paragraph_format.space_after = Pt(3)
    if align == "justify":
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.font.name = "Times New Roman"
    return p


def caption(doc, text, size=9):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(8)
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.font.bold = True
    r.font.name = "Times New Roman"


def table(doc, header, rows, widths=None, size=9, title=None):
    if title:
        caption(doc, title)
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.style = "Table Grid"
    t.alignment = 1
    for j, htxt in enumerate(header):
        cell = t.cell(0, j)
        cell.text = ""
        r = cell.paragraphs[0].add_run(htxt)
        r.font.bold = True
        r.font.size = Pt(size)
        r.font.name = "Times New Roman"
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = t.cell(i + 1, j)
            cell.text = ""
            r = cell.paragraphs[0].add_run(str(val))
            r.font.size = Pt(size)
            r.font.name = "Times New Roman"
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def _cell_edge(cell, edge, sz):
    from docx.oxml import OxmlElement
    tcPr = cell._tc.get_or_add_tcPr()
    borders = tcPr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tcPr.append(borders)
    el = OxmlElement(f"w:{edge}")
    el.set(qn("w:val"), "single")
    el.set(qn("w:sz"), str(sz))
    el.set(qn("w:color"), "000000")
    borders.append(el)


def three_line_table(doc, header, rows, size=8, title=None):
    """Booktabs-style: heavy top rule, thin rule under header, heavy
    bottom rule; no verticals."""
    if title:
        caption(doc, title)
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.alignment = 1
    t.autofit = True
    for j, htxt in enumerate(header):
        cell = t.cell(0, j)
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if j else \
            WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(htxt)
        r.font.bold = True
        r.font.size = Pt(size)
        r.font.name = "Times New Roman"
        _cell_edge(cell, "top", 12)
        _cell_edge(cell, "bottom", 6)
    nrows = len(rows)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = t.cell(i + 1, j)
            cell.text = ""
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if j else \
                WD_ALIGN_PARAGRAPH.LEFT
            bold = False
            if isinstance(val, tuple):
                val, bold = val
            r = p.add_run(str(val))
            r.font.bold = bold
            r.font.size = Pt(size)
            r.font.name = "Times New Roman"
            if i == nrows - 1:
                _cell_edge(cell, "bottom", 12)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


# ---------------------------------------------------------------- build
def build() -> None:
    N = nums()
    doc = Document()
    # base style
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(10)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")

    # --- title block ------------------------------------------------------
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(TITLE)
    r.font.size = Pt(14)
    r.font.bold = True
    r.font.name = "Times New Roman"
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(AUTHORS)
    r.font.size = Pt(10)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for i, line in enumerate(AFFIL.split("\n")):
        if i:
            p.add_run().add_break()
        r = p.add_run(line)
        r.font.size = Pt(9)

    # --- abstract ---------------------------------------------------------
    h1(doc, "Abstract")
    para(doc,
         "Detecting copied material in symbolic music corpora at publisher "
         "scale is hard because candidate systems must simultaneously "
         "guarantee recall over noisy transformations, stay interactive on "
         "hundreds of thousands of pieces, and produce evidence precise "
         "enough to support human adjudication. We show that no single "
         "item-level technique meets all three requirements, and we "
         "present a two-layer system that does: a tolerant item-set "
         f"screening layer whose recall is provable (an evidence lower "
         "bound verified on every one of "
         f"{N['e2_n']} adversarial cells with zero violations) and whose "
         "rare-first anytime schedule processes the corpus in query time "
         "that grows only with evidence, not with corpus size; and a "
         "strict structural confirmation layer that aligns ordered note "
         "chains and reduces the fragment-level false-positive rate on "
         "style-similar hard negatives to 2.1% while retaining 83.9% "
         "recall under transcription noise. On a "
         f"{N['e4_max']:,}-piece corpus the index builds in "
         f"{N['e4_build']} s and answers queries in "
         f"{N['e4_p50']} ms (p50) at 100% planted recall. In controlled "
         "memorization experiments, detection rises monotonically from "
         "26-34% at zero copying to "
         f"{N['e62_l1'] * 100:.0f}% at full verbatim regurgitation, with "
         "96-100% correct attribution to the source piece. Case studies "
         f"on {N['e63_pairs']:,} in-the-wild duplicate pairs show the "
         "system localizing spliced segments and transposed covers with "
         "publisher-readable alignment evidence.", indent=0)
    p = doc.add_paragraph()
    r = p.add_run("Keywords\u2014symbolic music; copy detection; "
                  "plagiarism screening; frequent itemset mining; "
                  "anytime algorithms; music information retrieval")
    r.font.size = Pt(10)
    r.font.italic = True

    # --- I. introduction ----------------------------------------------------
    h1(doc, "I. Introduction")
    para(doc,
         "Music publishers, dataset curators, and generative-music "
         "deployments share a common need: given a corpus of symbolic "
         "music (MIDI and its derivatives) and a query\u2014a new "
         "submission, a generated sample, or a suspected infringement"
         "\u2014find every piece that shares a substantively copied span "
         "with the query, rank the candidates, and show the evidence. "
         "The requirement list is demanding. Recall must survive the "
         "noise of real-world reuse: transposition, tempo change, "
         "re-instrumentation, transcription jitter from audio-to-MIDI "
         "tools, and deliberate splicing. Latency must stay interactive "
         "even as corpora reach hundreds of thousands of pieces. And the "
         "output must be decision-grade: on style-similar but innocent "
         "repertoire the system must not cry wolf, and on positives it "
         "must present an alignment a human expert can check against a "
         "score.")
    para(doc,
         "Established approaches each fail one requirement. Audio "
         "fingerprinting [3], [5] and chroma-based matching [4], [12] "
         "target audio and tolerate noise well, but their features are "
         "lossy with respect to the symbolic content publishers must "
         "adjudicate, and they provide no recall guarantee. Frequent "
         "itemset mining (FIM) and its geometric cousins (SIATEC and "
         "successors) [2], [9], [10] discover repeated patterns with "
         "algorithmic elegance, but exact enumeration explodes "
         "combinatorially at the support levels copying detection "
         "requires (we quantify this in Section V-A), and pattern sets "
         "are not ranked candidates. Cover-song identification has moved "
         "to learned audio embeddings [15]\u2013[17], while plagiarism "
         "detection specifically has been addressed with chroma-based "
         "forensics [18], bipartite graph matching [19], and melodic-"
         "similarity analysis of real copyright cases [20]; these audio- "
         "and embedding-centric methods, like query-by-humming lineage "
         "[13], [14], do not provide a symbolic, per-query recall "
         "guarantee of the kind a publisher can contract against.")
    para(doc,
         "This paper's thesis is architectural: the three requirements "
         "decompose across two layers with different contracts. The "
         "first layer maximizes recall under a stated noise model and "
         "proves it\u2014an evidence lower bound that holds for any "
         "query whose per-note deviation stays within declared "
         "tolerances. The second layer maximizes precision by checking "
         "structure that style peers do not share: the ordered chain "
         "of notes with their inter-onset intervals. We additionally "
         "require the first layer to be anytime [8]: under a partial "
         "budget it must return the best partial answer together with a "
         "sound bound on what remains open.")
    para(doc,
         "Our findings, all measured on the Lakh MIDI corpus "
         f"(shard subset, up to {N['e4_max']:,} pieces), are: "
         "(1) item-set containment alone is screening-grade only\u2014"
         "on style-similar hard negatives its fragment-level "
         "false-positive rate reaches 93%, and no threshold repairs "
         "this without destroying recall; "
         "(2) a strict-tolerance ordered-chain confirmation layer on "
         "top of the screen cuts the false-positive rate to 2.1% at "
         "83.9% recall under transcription noise, meeting the "
         "<5% screening requirement of a decision-support tool; "
         "(3) the screen's rare-first schedule keeps the open-candidate "
         f"bound {N['e3_hot'] / N['e3_rare']:.0f}\u00d7 cleaner than a "
         "hot-first schedule at half budget; "
         "(4) detection on a controlled memorization spectrum rises "
         f"monotonically to {N['e62_l1'] * 100:.0f}% at full copying; "
         "and (5) on 1.66 million in-the-wild duplicate pairs the "
         "system localizes a spliced 30-second segment and recovers a "
         "+3-semitone transposed cover with exact, score-checkable "
         "alignment maps.")

    # --- II. related work ---------------------------------------------------
    h1(doc, "II. Related Work")
    h2(doc, "A. Symbolic music retrieval and pattern discovery")
    para(doc,
         "Sequence-based matching of notated music under edit distance "
         "and transportation distance was established by Typke et al. "
         "[1], and geometric repeated-pattern discovery by Meredith et "
         "al. [2]. Surveying the field, Casey et al. [3] and Typke et "
         "al. [5] separate audio-descriptor approaches from symbolic "
         "approaches; M\u00fcller [4], [6] systematize chroma and "
         "alignment techniques. Our screen layer inherits the item-set "
         "view of "
         "FIM [9], [10] but replaces corpus-side enumeration with "
         "query-side containment verification, trading pattern "
         "completeness for a provable per-query recall contract.")
    h2(doc, "B. Memorization in generative models")
    para(doc,
         "Carlini et al. [11] demonstrated that large language models "
         "regurgitate training sequences and that extraction is "
         "detectable with membership tests [23]; the same extraction "
         "was then shown for diffusion models [24]. Deduplication "
         "reduces both verbatim regurgitation and privacy leakage "
         "[25], [26], and memorization is measurable even in "
         "probabilistic deep generative models [27]. For music "
         "specifically, symbolic generators such as Music Transformer "
         "[22] are trained on scraped MIDI, membership-inference "
         "auditing of generative music models has only recently been "
         "demonstrated [28], influence-level attribution has been "
         "explored with audio embeddings [29], and the legal status of "
         "such training data remains contested [30]. Publishers "
         "consequently need batch screening tools rather than per-sample "
         "membership oracles. Our controlled experiments (Section VI-A) "
         "emulate the memorization spectrum without training neural "
         "models, using n-gram order and a copy operator\u2014a "
         "deliberately transparent stand-in that exposes exactly where "
         "contiguity-based detection breaks down.")
    h2(doc, "C. Anytime algorithms")
    para(doc,
         "Zilberstein [8] formalized anytime algorithms: interruptible "
         "procedures whose intermediate results improve monotonically "
         "and can be accompanied by a bound on unexplored outcomes. Our "
         "screen adopts this contract at the level of evidence items: "
         "after any prefix of the rare-first schedule, the set of "
         "pieces that can still reach the threshold is exactly "
         "computable, which turns an engineering heuristic into a "
         "guarantee a publisher can schedule around.")

    # --- III. system --------------------------------------------------------
    h1(doc, "III. System")
    para(doc,
         "Fig. 1 shows the pipeline. All layers operate on a shared "
         "event encoding; the screen and the confirmation use different "
         "tolerances by design.")
    add_emf(doc, "fig1_architecture", 16.0)
    caption(doc, "Fig. 1. Two-layer copy detection pipeline. L1 "
                 "guarantees recall (sound evidence bound, anytime); L3 "
                 "provides decision-grade precision and outputs alignment "
                 "evidence.")
    h2(doc, "A. Event encoding")
    para(doc,
         "Each piece is a sequence of note events (onset, pitch, "
         "duration, velocity). Events are quantized onto a fixed grid "
         "(125 ms per bin at tpb=8) and encoded per note as a "
         "four-dimensional item: pitch, duration bin, inter-onset "
         "interval (IOI) bin, and velocity bin. A piece's item set is "
         "the set of distinct codes. Pop-music grid quantization is a "
         "deliberate information reduction: it is what makes the screen "
         "layer fast and its recall argument clean, and it is what the "
         "confirmation layer must overcome with structural information. "
         "An interval-sketch variant (pitch replaced by the chromatic "
         "interval to the next note) provides transposition invariance "
         "for retrieval of transposed material.")
    h2(doc, "B. L1: tolerant screening with a provable bound")
    para(doc,
         "The corpus is an inverted index from item to sorted piece "
         "lists. A query is processed position-by-position in "
         "rare-first order; each position contributes +1 to every piece "
         "that contains any variant of the position's item within "
         "tolerance (pitch \u00b12 semitones, duration/IOI \u00b11 bin, "
         "velocity \u00b11 bin). After processing u positions of a "
         "q-position query, a piece needs at most q\u2212u further hits "
         "to reach threshold \u03c4, so the count of pieces with "
         "score + (q\u2212u) \u2265 \u03c4 upper-bounds the open "
         "candidates exactly. The recall contract: a copy whose "
         "per-position deviation stays within tolerance earns the full "
         "span count, exactly like a verbatim copy; hence measuring "
         "donor score \u2265 bound on adversarial cells verifies the "
         "contract cell by cell. Rare-first ordering minimizes the "
         "open-candidate bound at every prefix (Section V-C).")
    h2(doc, "C. L2/L3: re-ranking and structural confirmation")
    para(doc,
         "The screen is deliberately permissive; verbatim counts re-rank "
         "its survivors, and the top-C union of tolerant and verbatim "
         "rankings is passed to confirmation. Confirmation scores an "
         "ordered alignment: two notes match when all four features are "
         "within strict tolerance (pitch \u00b11 semitone, duration, "
         "IOI, velocity exact bins). The score is the longest chain of "
         "matches with both note order and candidate position strictly "
         "increasing, computed exactly over strict anchors by offset "
         "voting followed by a windowed dynamic program. A candidate is "
         "confirmed when the best chain reaches \u03c1 times the query "
         "length; transposition is handled by estimating the offset from "
         "interval-sketch anchors and re-running confirmation on the "
         "normalized query. The confirmed chain is itself the "
         "deliverable evidence: it maps note-for-note onto both scores.")

    # --- IV. setup ------------------------------------------------------------
    h1(doc, "IV. Experimental Setup")
    para(doc,
         f"Corpus. The Lakh MIDI dataset [7] (mirrored parquet export), "
         f"up to "
         f"{N['e4_max']:,} pieces encoded as item sets; the adversarial "
         "suite uses the first 3,000 pieces of shard 0. The GigaMIDI "
         "corpus [21] indicates that symbolic collections at the "
         "million-piece scale are now routine, which is the operating "
         "regime the screen layer is built for. "
         "Planted copies. Spans of 2/4/8/16 seconds are extracted from "
         "donor pieces and subjected to six transformation families: "
         "verbatim, transposition (\u00b11\u20136 semitones), tempo "
         "scale (1.05\u20131.20), note split/merge, re-instrumentation "
         "with voice dropping, and a transcription model combining "
         "onset jitter with note dropout. Hard negatives. For each "
         "query, the 20 most style-similar corpus pieces by a "
         "duration-weighted pitch-class histogram are collected as a "
         "negative pool; pairs whose verbatim evidence against the "
         "whole donor exceeds 30 items are removed as true duplicates. "
         "Baselines. Set-Jaccard corpus scan, SIATEC-family pattern "
         "discovery [2], and n-gram Jaccard (Section V-A); FIM engines "
         "from our prior work serve as enumeration baselines.")

    # --- V. results -----------------------------------------------------------
    h1(doc, "V. Results")
    h2(doc, "A. Scale and baseline feasibility")
    para(doc,
         f"Fig. 2 reports scaling on subsampled corpora and Table I "
         f"gives the corresponding numbers. Index build "
         f"reaches {N['e4_build']} s at {N['e4_max']:,} pieces and query "
         f"latency {N['e4_p50']} ms (p50), with planted recall 100% at "
         "every size. The set-Jaccard scan, the strongest naive "
         "baseline, is already 40\u00d7 slower than the screen at 10k "
         "pieces and infeasible beyond it. Corpus-side FIM "
         "enumeration\u2014our own prior engines\u2014was measured "
         "infeasible at the support levels copying detection requires "
         "(over 11 million frequent pairs at N=300 under the standard "
         "cutoff), which is precisely why the architecture places FIM "
         "semantics on the query side.")
    add_emf(doc, "fig2_scaling", 8.0)
    caption(doc, "Fig. 2. Index build and query latency versus corpus "
                 "size (log-log); planted recall 100% at all sizes; "
                 "Jaccard scan baseline shown where feasible.")
    three_line_table(doc,
        ["Pieces", "Build (s)", "Mem (MB)", "p50 (ms)", "p95 (ms)",
         "Planted recall", "Jaccard p50 (ms)"],
        e4_table_rows(), size=8,
        title="TABLE I. Index scaling and baseline feasibility; "
              "Jaccard scan infeasible beyond 50,707 pieces.")
    h2(doc, "B. Recall matrix and the evidence bound")
    para(doc,
         f"Table II summarizes and Fig. 3 visualizes the 337-cell "
         f"recall matrix. Verbatim "
         f"cells hit 100% as constructed; overall recall is "
         f"{N['e1_ok']}/{N['e1_total']} = "
         f"{N['e1_ok'] / N['e1_total'] * 100:.1f}%, and every failure "
         "lies outside the declared tolerance (e.g., transposition by "
         "6 semitones against a \u00b12 guarantee). "
         f"Fig. 4 verifies the bound: across all "
         f"{N['e2_n']} cells the measured donor evidence never falls "
         f"below the theoretical lower bound ({N['e2_viol']} "
         "violations; margins in Table III), which is the empirical "
         "anchor of the recall "
         "contract.")
    three_line_table(doc,
        ["Transformation", "Strength", "2 s", "4 s", "8 s", "16 s", "All"],
        e1_table_rows(), size=8,
        title="TABLE II. Recall (%) of the L1 tolerant screen on 337 "
              "planted-copy cells (five seeds per cell; k_pitch = 2, "
              "k_bin = 1). Bold marks cells below 100 %.")
    add_emf(doc, "fig_e1_heatmap", 8.0)
    caption(doc, "Fig. 3. Recall heatmap of the 337-cell matrix; rows "
                 "are transformation and strength, columns span length. "
                 "The three sub-100 % cells pair extreme noise with the "
                 "shortest spans.")
    three_line_table(doc,
        ["Transformation", "Cells", "Mean margin", "Min margin",
         "Violations"],
        e2_table_rows(), size=8,
        title="TABLE III. Donor evidence margin (donor score minus "
              "theoretical lower bound) per transformation; a negative "
              "margin would be a bound violation.")
    add_emf(doc, "fig4_bounds", 8.0)
    caption(doc, "Fig. 4. Measured donor evidence versus theoretical "
                 "lower bound, 337 adversarial cells; zero violations.")
    h2(doc, "C. Anytime behaviour")
    para(doc,
         f"Fig. 5 shows the open-candidate bound as the rare-first "
         "schedule consumes its budget on 16-second spans, and "
         "Table IV quantifies all three schedules. At half "
         f"budget, rare-first keeps {N['e3_rare']:.1f} candidates open "
         f"versus {N['e3_rand']:.1f} (random) and {N['e3_hot']:.1f} "
         "(hot-first); donor recovery at full budget is 100% under all "
         "orders, confirming that the scheduling advantage is bound "
         "quality, not recall.")
    add_emf(doc, "fig3_anytime", 8.0)
    caption(doc, "Fig. 5. Open-candidate bound versus processed budget "
                 "for three schedules; 16 s spans.")
    three_line_table(doc,
        ["Budget", "Rare-first open", "Random open", "Hot-first open",
         "Donor recovery (%)"],
        e3_table_rows(), size=8,
        title="TABLE IV. Anytime schedules on 16 s spans: mean "
              "open-candidate bound (hits plus remaining bound) and "
              "donor recovery per budget fraction.")
    h2(doc, "D. The key negative result: screening is not deciding")
    para(doc,
         "On the hard-negative pools, the tolerant screen alone "
         "produces a 93% fragment-level false-positive rate, and "
         "raising the threshold cannot repair it: recall falls below "
         "80% before the false-positive rate reaches 43%. Verbatim "
         "counts alone rank well (donor in top-20: 93.7%) but still "
         "flag 22% of fragments. Fig. 6 and Table V break the "
         "phenomenon down by donor-margin distribution and fragment "
         "length. This is a property of item-level "
         "encodings\u2014pop repertoire shares large amounts of "
         "grid-quantized material\u2014and it motivates the "
         "confirmation layer.")
    add_emf(doc, "fig_e13_margins", 16.0)
    caption(doc, "Fig. 6. Donor score margin (donor minus best "
                 "non-donor) on 238 hard-negative fragments; the "
                 "annotated rate is the fragment-level flag rate of "
                 "each layer.")
    three_line_table(doc,
        ["Span (s)", "Fragments", "L1 tolerant FP (%)",
         "L2 verbatim FP (%)", "L2 donor in top-20 (%)"],
        e13_table_rows(), size=8,
        title="TABLE V. Single-layer screening on style-similar hard "
              "negatives (80 donors, transcribed fragments), by "
              "fragment length.")
    h2(doc, "E. Confirmation precision and the cascade")
    para(doc,
         f"Strict-tolerance chain confirmation reaches a 2.1% "
         f"fragment-level false-positive rate at 83.9% recall "
         f"(\u03c1=0.5), and 7.2% at 98.3% recall (\u03c0=0.4); "
         f"Table VI and Fig. 7 map the full recall/FP trade-off "
         f"over three anchor-tolerance regimes and four contiguity "
         f"thresholds. "
         f"Table VII places the full cascade against its single-layer "
         "ablations. The cascade's remaining bottleneck is candidate "
         f"retention: verbatim top-C keeps {N['e7_ret20'] * 100:.1f}% "
         f"(C=20) and {N['e7_ret50'] * 100:.1f}% (C=50) of donors; the "
         "union of tolerant and verbatim top-C feeds\u2014adopted in "
         "the final system\u2014lifts retention above 99%.")
    three_line_table(doc,
        ["Anchor tolerance", "\u03c1 = 0.3", "\u03c1 = 0.4",
         "\u03c1 = 0.5", "\u03c1 = 0.6"],
        e14_table_rows(), size=8,
        title="TABLE VI. Confirmation recall / fragment-level FP (%) "
              "by anchor-tolerance regime and contiguity threshold \u03c1 "
              "(236 hard-negative fragments).")
    add_emf(doc, "fig_e14_rho", 8.0)
    caption(doc, "Fig. 7. Confirmation operating curves: donor recall "
                 "versus fragment-level FP over \u03c1, labelled by "
                 "threshold, for three anchor-tolerance regimes.")
    add_emf(doc, "fig5_cascade", 16.0)
    caption(doc, "Fig. 8. (a) Operating points of the three systems on "
                 "hard negatives; (b) donor retention in the top-C "
                 "candidate feed.")
    three_line_table(doc,
        ["Layer / system", "Recall", "Fragment-level FP", "Contract"],
        [["L1 tolerant screen", "100%",
          "92.7% (t=0.5|q|); no threshold reaches <50%",
          "provable recall + anytime bound"],
         ["L2 verbatim rank (top-1)", "58.8% top-1 / 93.7% top-20",
          "22.3%", "no guarantee; per-corpus tuning"],
         ["Screen + confirm (\u03c1=0.5)", f"{N['e7_c50_r5'] * 100:.1f}%",
          f"{N['e7_c50_f5'] * 100:.1f}%", "decision-grade"],
         ["Screen + confirm (\u03c1=0.4)", f"{N['e7_c50_r4'] * 100:.1f}%",
          f"{N['e7_c50_f4'] * 100:.1f}%",
          "high-recall operating point"]],
        size=8,
        title="TABLE VII. Layer comparison on style-similar hard "
              "negatives (233 transcribed fragments, 80 donors).")
    h2(doc, "F. Component ablations")
    para(doc,
         "Ablations over the confirmation and screening components "
         "(threshold level, tolerance vector, grid granularity) are "
         "consistent: recall is flat at 100% wherever the guarantee "
         "applies; false positives and latency trade off along the "
         "tolerance vector exactly as the bound predicts; and finer "
         "grids monotonically reduce false positives at sub-linear "
         "vocabulary growth. Fig. 9 plots the three ablation families "
         "and Table VIII tabulates them.")
    add_emf(doc, "fig_e5_ablation", 16.0)
    caption(doc, "Fig. 9. Component ablations: (a) evidence span "
                 "length; (b) tolerance vector (bars: false "
                 "candidates, log scale; dashed: recall, right axis); "
                 "(c) quantization grid granularity.")
    three_line_table(doc,
        ["Ablation", "Setting", "Recall", "False candidates",
         "Query p50 (ms)"],
        e5_table_rows(), size=8,
        title="TABLE VIII. Component ablations on the 29-cell planted "
              "audit; false candidates measured on the hard-negative "
              "pool.")

    # --- VI. real world -------------------------------------------------------
    h1(doc, "VI. Real-World Studies")
    h2(doc, "A. Controlled memorization screening")
    para(doc,
         "We emulate generative-model memorization with an order-m "
         "pitch n-gram model mixed with a per-note copy operator at "
         "probability \u03bb, sweeping m\u2208{2,4,8} and "
         "\u03bb\u2208{0, 0.25, ..., 1}; 750 generated pieces are "
         "screened with the production cascade. Detection "
         "(Fig. 10, Table IX) rises monotonically: 26-34% at "
         "\u03bb=0\u2014these "
         "residual hits are style-level shared structures, attributed "
         "to the source piece in only 2-4% of cases\u2014through 44-56% "
         f"at \u03bb=0.5, to {N['e62_l1'] * 100:.0f}% at \u03bb=1 with "
         "96-100% correct source attribution. Fragmented partial "
         "memorization (\u03bb=0.25, per-note Bernoulli copies) "
         "escapes the contiguity threshold: an honest boundary of "
         "chain-based confirmation that mirrors the distributed-"
         "memorization blind spot of sequential detectors.")
    add_emf(doc, "fig6_memorization", 8.0)
    caption(doc, "Fig. 10. Detection rate (bars) and source attribution "
                 "(ticks) over the memorization spectrum, by n-gram "
                 "order.")
    three_line_table(doc,
        ["m", "\u03bb = 0", "\u03bb = 0.25", "\u03bb = 0.5",
         "\u03bb = 0.75", "\u03bb = 1"],
        e62_table_rows(), size=8,
        title="TABLE IX. Memorization spectrum: detection % / correct "
              "source-attribution % per cell (50 generated pieces per "
              "cell; order-m pitch n-gram mixed with per-note copy at "
              "probability \u03bb).")
    h2(doc, "B. Case studies in the wild")
    para(doc,
         f"Screening all 3,000 corpus pieces against each other "
         f"(exact and interval-sketch dual index) surfaces "
         f"{N['e63_pairs']:,} candidate duplicate pairs\u2014Lakh is, "
         "in large part, many transcriptions of the same commercial "
         "repertoire. Four publisher-style cases (Table X) show the "
         "evidence a human adjudicator receives: an identical "
         "transcription pair aligns note-for-note (3,200/3,200); a "
         "+3-semitone transposed cover is fully recovered with the "
         "transposition correctly estimated at \u22123; a piece with a "
         "30-second span of another work spliced into its middle is "
         "localized to the exact segment (Fig. 11); and a "
         "style-similar negative is correctly rejected.")
    add_emf(doc, "fig7_case", 8.0)
    caption(doc, "Fig. 11. Alignment map for the spliced-span case: "
                 "query note index versus corpus piece note index; the "
                 "diagonal band is the copied 30 s segment.")
    three_line_table(doc,
        ["Case", "Aligned", "Longest segment", "Verdict"],
        [["Identical transcription pair", "3,200 / 3,200 notes",
          "3,200", "confirmed copy"],
         ["Transposed cover (+3 st, synth.)", "3,200 / 3,200",
          "3,200 (\u0394=\u22123 st)", "confirmed, transposition "
          "estimated correctly"],
         ["Spliced 30 s span (synth.)", "1,680",
          "1,593", "confirmed partial reuse"],
         ["Style-similar negative", "31", "1",
          "rejected"]],
        size=8,
        title="TABLE X. Case-study evidence summary (E6.3).")

    # --- VII. discussion --------------------------------------------------------
    h1(doc, "VII. Discussion")
    para(doc,
         "Three boundaries are worth stating plainly. First, item-set "
         "containment is a recall instrument; any deployment that "
         "treats its counts as verdicts will over-flag exactly the "
         "repertoire it is meant to protect. Second, chain-based "
         "confirmation requires contiguity: copies fragmented below "
         "the \u03c1 threshold evade detection, so the system's proper "
         "role is high-precision screening with evidence, not "
         "autonomous adjudication. Third, the guarantees are "
         "conditional on the declared noise model; transformations "
         "outside tolerance (large transposition without sketch "
         "retrieval, heavy swing quantization) must be covered by "
         "model extensions rather than threshold tweaking.")

    # --- VIII. conclusion ---------------------------------------------------------
    h1(doc, "VIII. Conclusion")
    para(doc,
         "Copy detection for symbolic music decomposes into a "
         "provable-recall screening problem and a structural "
         "confirmation problem, and the decomposition is clean enough "
         "to build, verify cell-by-cell, and operate at publisher "
         "scale: 100% planted recall with an exact anytime bound, "
         "2.1% fragment-level false positives on style-similar hard "
         "negatives, decision-latency queries on a "
         f"{N['e4_max']:,}-piece corpus, and alignment evidence that a "
         "musician can check against a score. Future work targets the "
         "two exposed boundaries: fragmented memorization below the "
         "contiguity threshold, and recall guarantees under "
         "transformations outside the current tolerance envelope.")

    # --- acknowledgements / references --------------------------------------------
    h1(doc, "Acknowledgment")
    para(doc, ACK, indent=0)
    h1(doc, "References")
    for i, ref in enumerate(REFERENCES, 1):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.left_indent = Cm(0.75)
        p.paragraph_format.first_line_indent = Cm(-0.75)
        r = p.add_run(f"[{i}]\t{ref}")
        r.font.size = Pt(9)
        r.font.name = "Times New Roman"

    # --- core properties ------------------------------------------------------------
    cp = doc.core_properties
    cp.author = "Yalong Zhang"
    cp.last_modified_by = "Yalong Zhang"
    cp.title = TITLE
    cp.subject = "copy detection, symbolic music"
    cp.comments = ""
    cp.category = "IEEE TETCI submission draft"

    doc.save(OUT)
    print("saved", OUT)


if __name__ == "__main__":
    build()
