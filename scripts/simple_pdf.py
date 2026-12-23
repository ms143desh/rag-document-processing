"""Dependency-free writer for text PDFs (used to generate samples and test fixtures).

`build_pdf` writes plain lines; `PdfBuilder` lays out headings, wrapped paragraphs, bullets, ruled tables and
repeating page headers/footers - enough structure to exercise the structure-aware ingestion pipeline.
"""

from dataclasses import dataclass, field

LINES_PER_PAGE = 50
PAGE_W, PAGE_H = 595, 842
MARGIN_X, TOP_Y, BOTTOM_Y = 50, 790, 60


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _assemble(page_streams: list[bytes]) -> bytes:
    objects: list[bytes] = [
        b"",
        b"",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
    ]
    page_ids = []
    for stream in page_streams:
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        content_id = len(objects)
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] " % (PAGE_W, PAGE_H)
            + b"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents %d 0 R >>" % content_id
        )
        page_ids.append(len(objects))
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    kids = " ".join(f"{i} 0 R" for i in page_ids).encode()
    objects[1] = b"<< /Type /Pages /Kids [" + kids + b"] /Count %d >>" % len(page_ids)

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def build_pdf(pages: list[list[str]] | list[str]) -> bytes:
    """Build a PDF. `pages` is a list of pages (each a list of lines) or a flat list of lines (auto-paginated)."""
    if pages and isinstance(pages[0], str):
        flat: list[str] = pages  # type: ignore[assignment]
        pages = [flat[i : i + LINES_PER_PAGE] for i in range(0, len(flat), LINES_PER_PAGE)] or [[]]
    streams = []
    for lines in pages:
        body = "BT /F1 10 Tf 14 TL 50 790 Td " + " ".join(f"({_escape(line)}) Tj T*" for line in lines) + " ET"
        streams.append(body.encode("latin-1", errors="replace"))
    return _assemble(streams)


def _wrap(text: str, size: float, width: float) -> list[str]:
    max_chars = max(10, int(width / (size * 0.5)))
    lines, current = [], ""
    for word in text.split():
        if current and len(current) + 1 + len(word) > max_chars:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    return lines + ([current] if current else [])


@dataclass
class PdfBuilder:
    header: str | None = None
    footer: str | None = None  # may contain {page} and {pages}
    body_size: float = 10
    _pages: list[list[str]] = field(default_factory=lambda: [[]])
    _y: float = TOP_Y

    def _ops(self) -> list[str]:
        return self._pages[-1]

    def _text(self, x: float, y: float, text: str, size: float, bold: bool = False) -> None:
        font = "F2" if bold else "F1"
        self._ops().append(f"BT /{font} {size} Tf {x:.1f} {y:.1f} Td ({_escape(text)}) Tj ET")

    def _line(self, x1: float, y1: float, x2: float, y2: float) -> None:
        self._ops().append(f"0.6 w {x1:.1f} {y1:.1f} m {x2:.1f} {y2:.1f} l S")

    def _ensure(self, height: float) -> None:
        if self._y - height < BOTTOM_Y:
            self.page_break()

    def page_break(self) -> "PdfBuilder":
        self._pages.append([])
        self._y = TOP_Y
        return self

    def heading(self, text: str, level: int = 1) -> "PdfBuilder":
        size = {1: 18, 2: 14, 3: 12}.get(level, 12)
        self._ensure(size * 3)
        self._y -= size * 0.6
        self._text(MARGIN_X, self._y, text, size, bold=True)
        self._y -= size * 1.1
        return self

    def para(self, text: str, indent: float = 0, prefix: str = "") -> "PdfBuilder":
        lead = self.body_size * 1.45
        lines = _wrap(text, self.body_size, PAGE_W - 2 * MARGIN_X - indent - 12)
        for i, line in enumerate(lines):
            self._ensure(lead)
            lead_in = prefix if i == 0 else ("  " if prefix else "")
            self._text(MARGIN_X + indent, self._y, lead_in + line, self.body_size)
            self._y -= lead
        self._y -= self.body_size * 0.6
        return self

    def bullet(self, text: str) -> "PdfBuilder":
        self._y += self.body_size * 0.6
        return self.para(text, indent=10, prefix="- ")

    def table(self, rows: list[list[str]], col_widths: list[float] | None = None) -> "PdfBuilder":
        width = PAGE_W - 2 * MARGIN_X
        ncols = len(rows[0])
        col_widths = col_widths or [width / ncols] * ncols
        scale = width / sum(col_widths)
        col_widths = [w * scale for w in col_widths]
        row_h = self.body_size * 1.9
        header = rows[0]
        self._y -= 4

        def draw_row(cells: list[str], bold: bool) -> None:
            top = self._y
            bottom = top - row_h
            x = MARGIN_X
            self._line(MARGIN_X, top, MARGIN_X + width, top)
            self._line(MARGIN_X, bottom, MARGIN_X + width, bottom)
            for cell, w in zip(cells, col_widths, strict=True):
                self._line(x, top, x, bottom)
                self._text(x + 4, bottom + row_h * 0.33, cell, self.body_size, bold=bold)
                x += w
            self._line(x, top, x, bottom)
            self._y = bottom

        draw_row(header, bold=True)
        for row in rows[1:]:
            if self._y - row_h < BOTTOM_Y:
                self.page_break()
                draw_row(header, bold=True)  # repeat header row on the new page
            draw_row(row, bold=False)
        self._y -= self.body_size * 1.4
        return self

    def build(self) -> bytes:
        total = len(self._pages)
        streams = []
        for number, ops in enumerate(self._pages, start=1):
            extra = []
            if self.header:
                extra.append(f"BT /F1 8 Tf {MARGIN_X} {PAGE_H - 30} Td ({_escape(self.header)}) Tj ET")
            if self.footer:
                footer = self.footer.format(page=number, pages=total)
                extra.append(f"BT /F1 8 Tf {MARGIN_X} 30 Td ({_escape(footer)}) Tj ET")
            streams.append("\n".join(extra + ops).encode("latin-1", errors="replace"))
        return _assemble(streams)
