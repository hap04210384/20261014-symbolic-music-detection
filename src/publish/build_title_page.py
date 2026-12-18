# -*- coding: utf-8 -*-
"""Build the separate title page for double-anonymous JNMR submission.

ScholarOne wants the anonymized main document plus an identifying title
page as a separate file; this script produces Title_Page.docx.
"""
from pathlib import Path

from docx import Document
from docx.shared import Pt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Title_Page.docx"

TITLE = (ROOT / "src/publish/paper_title.txt").read_text(encoding="utf-8").strip()
AUTHORS = ("Xuemei Li\u00b9, Jianping Deng\u00b9, Meng Huang\u00b2, "
           "Bao Wang\u00b2, and Yalong Zhang\u00b2*")
AFFIL = ("1. Faculty of Teacher Education, Quzhou University, "
         "Quzhou 324000, China\n"
         "2. College of Electrical and Information Engineering, "
         "Quzhou University, Quzhou 324000, China")
CORR = ("* Corresponding author: Yalong Zhang, "
        "ylzhang@qzc.edu.cn")
ACK = ("Acknowledgements: This work was supported by the Key Science "
       "and Technology Tackling Program of the Quzhou Municipal Bureau "
       "of Science and Technology under Grant 2025K192, and by the "
       "\u201cPioneer and Leading Goose+X\u201d R&D Program of the "
       "Department of Science and Technology of Zhejiang Province "
       "under Grant 2024C01227.")


def main():
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(12)

    p = doc.add_paragraph()
    r = p.add_run(TITLE)
    r.bold = True
    r.font.size = Pt(14)
    doc.add_paragraph("")
    doc.add_paragraph(AUTHORS)
    for line in AFFIL.split("\n"):
        doc.add_paragraph(line)
    doc.add_paragraph("")
    doc.add_paragraph(CORR)
    doc.add_paragraph("")
    doc.add_paragraph(ACK)

    cp = doc.core_properties
    cp.author = "Yalong Zhang"
    cp.last_modified_by = "Yalong Zhang"
    cp.title = TITLE
    doc.save(OUT)
    print("saved", OUT)


if __name__ == "__main__":
    main()
