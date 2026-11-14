"""Build small sample documents in memory, so tests need no binary fixture files."""

from __future__ import annotations

import io

from docx import Document


def make_docx(build) -> bytes:
    """`build(document)` adds content to a fresh python-docx Document."""
    document = Document()
    build(document)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_pdf(pages: list[list[tuple[str, float, bool]]]) -> bytes:
    """Minimal PDF writer. Each page is a list of (text, font_size, bold) lines, top to bottom.

    Uses the standard Helvetica fonts, so no font files are embedded.
    """

    def escape(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    objects: list[bytes] = []  # object n is objects[n - 1]
    font_regular, font_bold = 3, 4
    page_ids = []
    first_page_obj = 5
    for index in range(len(pages)):
        page_ids.append(first_page_obj + index * 2)

    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    for index, lines in enumerate(pages):
        y = 760.0
        ops = []
        for text, size, bold in lines:
            y -= size * 1.6
            font = "F2" if bold else "F1"
            ops.append(f"BT /{font} {size} Tf 72 {y:.1f} Td ({escape(text)}) Tj ET")
        stream = "\n".join(ops).encode("latin-1")
        content_id = page_ids[index] + 1
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {content_id} 0 R "
                f"/Resources << /Font << /F1 {font_regular} 0 R /F2 {font_bold} 0 R >> >> >>"
            ).encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


# A realistic, messy developer note: has overview/problem/approach/changes/QA,
# but nothing about deployment or risks. Used by the opt-in live AI test.
SAMPLE_DEV_NOTES = """\
PAY-482 retry for failed card payments

so basically customers were getting "payment failed" whenever the gateway (Stripe) took
longer than 10s to answer. support got ~40 tickets last week. the payment actually went
through on stripe's side in most cases so people got charged but our order stayed in FAILED.

what I did
- wrapped the charge call in PaymentService.charge_with_retry() with exponential backoff (1s, 2s, 4s), max 3 tries
- added idempotency key (order_id + attempt) so we never double charge
- new column orders.payment_attempts (migration 0042_add_payment_attempts)
- timeout raised from 10s to 25s in config/payments.yaml

Went with retries+idempotency instead of a webhook-only flow because webhooks would need the
new queue infra which isn't ready.

QA
unit tests for charge_with_retry (timeout, 5xx, success on 2nd try). ran the stripe test-mode
suite, all green. Priya also tested manually on staging with the slow-gateway toggle.

Must not double charge, order must end up PAID if stripe says succeeded, and we have to keep
working when stripe is slow.
"""
