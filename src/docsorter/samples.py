"""Generate synthetic demo documents. All names, numbers and companies are made up.

Only the core dependencies are needed.
"""

from __future__ import annotations

from pathlib import Path

SAMPLES: dict[str, str] = {
    "invoice_acme.pdf": """ACME Office Supplies Ltd.
42 Example Street, Springfield
INVOICE
Invoice Number: INV-2026-0142
Invoice Date: 2026-11-28
Due Date: 2026-12-28
Bill To: Northwind Traders
Description            Qty   Price
Printer paper (box)     10   25.00
Toner cartridge          4   62.50
Subtotal: 500.00
Tax (10%): 50.00
Total Due: $550.00 USD
Payment terms: Net 30""",
    "receipt_coffee.pdf": """Bean There Coffee
Store #118  Register 2
RECEIPT
Date: 12/03/2026 08:14
Cashier: Sam
Flat white            4.50
Blueberry muffin      3.25
Total                 $7.75
Paid by VISA debit
Thank you for your purchase!""",
    "bank_statement_dec.pdf": """First Example Bank
ACCOUNT STATEMENT
Account holder: Jordan Sample
Account Number: 0000 1111 2222 3456
Statement Period: November 1, 2026 to November 30, 2026
Opening Balance: 2,410.55 USD
Deposits: 3,200.00
Withdrawals: 1,875.30
Closing Balance: 3,735.25 USD""",
    "contract_services.docx": """SERVICES AGREEMENT
This Agreement is made on 15 October 2026 between Example Studio LLC ("Provider")
and Northwind Traders ("Client"), together the Parties.
Contract No: SA-7781
WHEREAS the Client wishes to engage the Provider for design services;
1. Term. The effective date is 2026-10-15 and the term is twelve (12) months.
2. Termination. Either party may terminate with 30 days written notice.
3. Governing law. This Agreement is governed by the laws of the State of Example.
Signed by both parties.""",
    "resume_alex.txt": """Alex Placeholder
Senior Data Analyst | alex.placeholder@example.com | linkedin.com/in/example
SUMMARY
Analyst with 7 years of experience turning data into decisions.
EXPERIENCE
2021 - present  Senior Data Analyst, Contoso Retail
2018 - 2021     Data Analyst, Fabrikam Logistics
EDUCATION
B.Sc. Statistics, Example State University
SKILLS
SQL, Python, Power BI, forecasting, stakeholder communication""",
    "passport_scan.png": """PASSPORT
Type P  Code EXA
Surname: SAMPLE
Given names: JORDAN
Nationality: EXAMPLELAND
Date of birth: 01 JAN 1990
Sex: X
Place of birth: SPRINGFIELD
Date of issue: 05 MAR 2022
Date of expiry: 04 MAR 2032
Passport No: X1234567""",
    "meeting_notes.txt": """Team sync notes
We talked about the roadmap and the offsite.
Action items: book the venue, share the slides.""",
}


def _write_pdf(path: Path, text: str) -> None:
    """Write a minimal one-page text PDF (no extra dependencies needed)."""

    def esc(line: str) -> str:
        return line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    ops = ["BT", "/F1 11 Tf", "14 TL", "50 790 Td"]
    ops += [f"({esc(line)}) Tj T*" for line in text.splitlines()]
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1", "replace")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    path.write_bytes(bytes(out))


def _write_docx(path: Path, text: str) -> None:
    import docx

    document = docx.Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    document.save(str(path))


def _write_png(path: Path, text: str) -> None:
    from PIL import Image, ImageDraw, ImageFont

    lines = text.splitlines()
    try:
        font = ImageFont.load_default(size=28)
    except TypeError:  # older Pillow
        font = ImageFont.load_default()
    image = Image.new("RGB", (1000, 60 + 42 * len(lines)), "white")
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        draw.text((40, 30 + 42 * i), line, fill="black", font=font)
    image.save(path)


def write_samples(directory: Path, names: list[str] | None = None) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, text in SAMPLES.items():
        if names and name not in names:
            continue
        path = directory / name
        suffix = path.suffix
        if suffix == ".pdf":
            _write_pdf(path, text)
        elif suffix == ".docx":
            _write_docx(path, text)
        elif suffix == ".png":
            _write_png(path, text)
        else:
            path.write_text(text, encoding="utf-8")
        written.append(path)
    return written
