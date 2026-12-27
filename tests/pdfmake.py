"""Small PDFs for the tests. Positions are measured from the top left corner, in points."""

import io

from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas


def make_pdf(path, pages, width=420, height=595, picture=None):
    """pages: one list of (x, y, text, size) per page. picture: (x, y, w, h, png bytes) drawn on every page."""
    doc = canvas.Canvas(str(path), pagesize=(width, height))
    for lines in pages:
        for x, y, text, size in lines:
            doc.setFont("Helvetica", size)
            doc.drawString(x, height - y, text)
        if picture:
            x, y, w, h, data = picture
            doc.drawImage(ImageReader(io.BytesIO(data)), x, height - y - h, w, h)
        doc.showPage()
    doc.save()
