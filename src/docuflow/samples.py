"""Generate synthetic demo documents. All names, numbers and companies are made up.

Only the core dependencies are needed.
"""

from __future__ import annotations

from pathlib import Path

SAMPLES: dict[str, str] = {
    "invoice_abc_trading.pdf": """ABC Trading Co.
88 Sample Avenue, Makati City
INVOICE
Invoice Number: INV-2026-0142
Invoice Date: 2026-11-28
Due Date: 2026-12-28
Bill To: Northwind Bookkeeping Services
Description            Qty   Price
Printer paper (box)     10   25.00
Toner cartridge          4   62.50
Subtotal: 500.00
VAT (12%): 60.00
Total Due: PHP 560.00
Payment terms: Net 30""",
    "receipt_sunrise_mart.png": """Sunrise Mart Example Branch
Store #118  Register 2
OFFICIAL RECEIPT
Receipt No: OR-558201
Date: 12/03/2026 08:14
Cashier: Sam
Ballpen (12 pcs)        145.00
Bond paper A4           289.50
Total                 P 434.50
Paid by VISA debit
Thank you for shopping!""",
    "bank_statement_bayview.pdf": """Bayview Savings Bank
ACCOUNT STATEMENT
Account holder: Jordan Sample
Account Number: 0000 1111 2222 3456
Statement Period: November 1, 2026 to November 30, 2026
Opening Balance: 241,055.00 PHP
Page 1 of 2
\fBayview Savings Bank - Account Statement (continued)
Date        Description                 Amount
2026-11-05  Client payment - Example Co  320,000.00
2026-11-20  Office rent                 -150,000.00
2026-11-28  Utilities                    -37,530.00
Deposits: 320,000.00
Withdrawals: 187,530.00
Closing Balance: 373,525.00 PHP
Page 2 of 2""",
    "purchase_order_xyz.pdf": """Northwind Bookkeeping Services
PURCHASE ORDER
PO Number: PO1024
Order Date: 2026-12-02
Supplier: XYZ Company Inc.
Ship To: 12 Example Road, Quezon City
Item                    Qty   Unit price
Ergonomic chair           3     4,500.00
Standing desk             1    12,000.00
Total Amount: PHP 25,500.00
Authorized by: Operations Manager""",
    "expense_report_dec.docx": """EXPENSE REPORT
Employee Name: Alex Placeholder
Department: Audit
Report Date: 2026-12-10
Expense Category: Travel
Purpose: Client visit, Cebu
Airfare                        6,200.00
Hotel (2 nights)               5,400.00
Meals                          1,150.00
Total Reimbursement: PHP 12,750.00
Approved by: Finance Lead""",
    "scanned_invoice_rotated.pdf": """Delta Office Supplies
INVOICE
Invoice No: DOS-7781
Invoice Date: December 5, 2026
Due Date: January 4, 2027
Bill To: Northwind Bookkeeping Services
Filing cabinets (2)       9,800.00
Total Due: PHP 9,800.00""",
    "meeting_notes.txt": """Team sync notes
We talked about the year-end closing schedule and the office party.
Action items: book the venue, share the slides.""",
}

# Image samples are drawn with some realistic scan problems, to exercise the clean-up.
IMAGE_EFFECTS: dict[str, dict[str, float]] = {
    "receipt_sunrise_mart.png": {"skew": 3.0, "noise": 12.0},
    "scanned_invoice_rotated.pdf": {"rotate": 90.0, "noise": 8.0},
}


def _write_pdf(path: Path, text: str) -> None:
    """Write a simple text PDF (no extra dependencies). A form feed (\\f) starts a new page."""

    def esc(line: str) -> str:
        return line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    pages = text.split("\f")
    count = len(pages)
    # Objects: 1 catalog, 2 page tree, 3-4 fonts, then a (page, content) pair per page.
    kids = " ".join(f"{5 + 2 * i} 0 R" for i in range(count))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
    ]
    for i, page_text in enumerate(pages):
        title, *body = page_text.strip("\n").splitlines() or [""]
        # Bold title, a thin rule under it, then the body text.
        ops = ["BT", "/F2 17 Tf", "64 772 Td", f"({esc(title)}) Tj", "ET"]
        ops += ["0.75 G", "0.6 w", "64 760 m 531 760 l S", "0 G"]
        ops += ["BT", "/F1 11 Tf", "16 TL", "64 734 Td"]
        ops += [f"({esc(line)}) Tj T*" for line in body]
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1", "replace")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {6 + 2 * i} 0 R >>".encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")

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


def _render_image(text: str, effects: dict[str, float] | None = None):  # type: ignore[no-untyped-def]
    """Draw text on a white page, optionally tilted, rotated and noisy like a real scan."""
    import random

    from PIL import Image, ImageDraw, ImageFont

    effects = effects or {}
    lines = text.splitlines()
    try:
        font = ImageFont.load_default(size=30)
    except TypeError:  # older Pillow
        font = ImageFont.load_default()
    image = Image.new("L", (1240, 120 + 46 * len(lines)), 255)
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        draw.text((70, 60 + 46 * i), line, fill=20, font=font)
    if noise := effects.get("noise"):
        rng = random.Random(42)  # noqa: S311 (deterministic noise, not security)
        pixels = image.load()
        for _ in range(int(image.width * image.height * 0.002 * noise / 10)):
            x, y = rng.randrange(image.width), rng.randrange(image.height)
            pixels[x, y] = rng.choice((0, 90, 160))
    if skew := effects.get("skew"):
        image = image.rotate(skew, expand=True, fillcolor=255, resample=Image.BICUBIC)
    if rotate := effects.get("rotate"):
        image = image.rotate(rotate, expand=True, fillcolor=255)
    return image.convert("RGB")


def write_samples(directory: Path, names: list[str] | None = None) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, text in SAMPLES.items():
        if names and name not in names:
            continue
        path = directory / name
        suffix = path.suffix
        effects = IMAGE_EFFECTS.get(name)
        if suffix == ".pdf" and effects:
            # A scanned PDF: one page that is only an image, with no text layer.
            _render_image(text, effects).save(path, format="PDF", resolution=150)
        elif suffix == ".pdf":
            _write_pdf(path, text)
        elif suffix == ".docx":
            _write_docx(path, text)
        elif suffix in {".png", ".jpg"}:
            _render_image(text, effects).save(path)
        else:
            path.write_text(text, encoding="utf-8")
        written.append(path)
    return written
