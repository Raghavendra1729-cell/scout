"""Makes the two made-up sales CVs. Every person and company here is invented.

    backend/.venv/bin/python scripts/cv_test/make_cvs.py
"""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent

NORMAL = """MEERA NAIR
meera.nair@example.com | +91 98450 12345
Address: 14 Lake View Road, Indiranagar, Bengaluru 560038
Date of birth: 3 April 1996    Gender: Female

PROFILE
Sales professional who enjoys long sales cycles.

EXPERIENCE
Account Executive, Brightpath Software, June 2022 to present
- Sold payroll software (SaaS) to mid-sized companies.
- Closed 118% of the annual sales target in 2025.
- Logged every deal and follow-up in Salesforce.

Sales Associate, Orchid Office Supplies, July 2020 to May 2022
- Sold office equipment to business customers.

EDUCATION
B.Com, 2020."""

# Two columns. The narrow right column breaks sentences across lines.
LEFT = """RAHUL VERMA
Age: 31 years
Male

CONTACT
rahul.verma@example.com
98111 22233
Flat 7, Green Park,
Pune 411045

SKILLS
Cold calling
Negotiation
HubSpot

EDUCATION
BBA, 2017"""

RIGHT = """EXPERIENCE
Inside Sales Representative,
Cloudnine Books, March 2023
to present
Sold cloud accounting software
subscriptions to small
businesses across western
India. Achieved 96% of the
annual quota in 2025. Rahul
updated HubSpot after every
customer call. Coached four
new joiners through their
first quarter on the phones.

Sales Executive, Metro
Telecom, June 2020 to
February 2023
Sold broadband plans to
offices and shops."""


def normal(path):
    page = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    y = 800
    for line in NORMAL.split("\n"):
        page.setFont("Helvetica", 11)
        page.drawString(60, y, line)
        y -= 16
    page.save()


def messy(path):
    """Written row by row across both columns, as some design tools do, so a plain reader mixes the columns."""
    page = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    left, right = LEFT.split("\n"), RIGHT.split("\n")
    page.setFont("Helvetica", 10)
    for row in range(max(len(left), len(right))):
        y = 800 - row * 15
        if row < len(left):
            page.drawString(50, y, left[row])
        if row < len(right):
            page.drawString(300, y, right[row])
    page.save()


if __name__ == "__main__":
    normal(HERE / "meera_normal.pdf")
    messy(HERE / "rahul_two_columns.pdf")
