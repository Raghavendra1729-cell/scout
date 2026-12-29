"""Builds small PDF and Word files for tests."""

import io

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def pdf(*pages, password=None):
    """Each page is a list of (x, y, text)."""
    out = io.BytesIO()
    page = canvas.Canvas(out, pagesize=A4, encrypt=password)
    for items in pages:
        page.setFont("Helvetica", 10)
        for x, y, text in items:
            page.drawString(x, y, text)
        page.showPage()
    page.save()
    return out.getvalue()


def lines(*texts, x=50):
    return [(x, 800 - i * 15, text) for i, text in enumerate(texts)]


def word(paragraphs=(), table=(), header=""):
    document = Document()
    if header:
        document.sections[0].header.paragraphs[0].text = header
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    if table:
        grid = document.add_table(rows=len(table), cols=len(table[0]))
        for r, row in enumerate(table):
            for c, cell in enumerate(row):
                grid.cell(r, c).text = cell
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()
