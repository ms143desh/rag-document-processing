"""Structure-aware document parsing.

Turns PDFs / Markdown / text into an ordered list of `Block`s (heading, text, table) with page numbers:
- PDF (pdfplumber): ruled/aligned tables -> Markdown tables, headings from font size/weight and numbering
  patterns, repeating page headers/footers and page numbers removed, lines merged into paragraphs.
- Markdown: `#` headings and `|` tables are kept as structure.
- Text: numbered / ALL-CAPS lines become headings.
"""

import logging
import re
import statistics
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pdfplumber
from pdfminer.pdfparser import PDFSyntaxError
from pypdf import PdfReader

from app.errors import BadRequestError

logger = logging.getLogger(__name__)

BlockKind = Literal["heading", "text", "table"]

NUMBERED_HEADING = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+[A-Z][^\n]{1,80}$")
PAGE_NUMBER = re.compile(r"^(page\s*)?\d+(\s*(of|/)\s*\d+)?$", re.IGNORECASE)
BULLET = re.compile(r"^([-*\u2022\u25aa]|\d+[.)])\s+")
MARGIN_FRACTION = 0.08


@dataclass
class Block:
    kind: BlockKind
    text: str
    page: int
    level: int = 0  # heading level (1 = top)


@dataclass
class _Line:
    text: str
    top: float
    bottom: float
    size: float
    bold: bool


def _clean(text: str) -> str:
    text = text.replace("\x00", "").replace("\u00ad", "")
    return re.sub(r"[ \t]+", " ", text).strip()


def table_to_markdown(rows: list[list[str | None]]) -> str:
    cleaned = [[_clean((c or "").replace("\n", " ")).replace("|", "/") for c in row] for row in rows]
    cleaned = [r for r in cleaned if any(r)]
    if not cleaned:
        return ""
    width = max(len(r) for r in cleaned)
    cleaned = [r + [""] * (width - len(r)) for r in cleaned]
    header, body = cleaned[0], cleaned[1:]
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in body]
    return "\n".join(lines)


def _numbered_level(text: str) -> int | None:
    m = NUMBERED_HEADING.match(text)
    if not m or text.endswith((".", ",", ";")) or len(text.split()) > 12:
        return None
    return m.group(1).count(".") + 1


def _is_caps_heading(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    mostly_letters = len(letters) >= 0.7 * len(text.replace(" ", ""))  # "VAT 19%: EUR 760.00" is not a heading
    return (
        3 <= len(text) <= 60
        and len(letters) >= 3
        and mostly_letters
        and all(c.isupper() for c in letters)
        and not text.endswith((".", ":"))
        and ":" not in text
    )


# ---------------------------------------------------------------- PDF


def _page_lines(page, table_boxes: list[tuple]) -> list[_Line]:
    def in_table(w) -> bool:
        cx, cy = (w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2
        return any(x0 - 1 <= cx <= x1 + 1 and top - 1 <= cy <= bottom + 1 for x0, top, x1, bottom in table_boxes)

    words = [
        w
        for w in page.extract_words(extra_attrs=["size", "fontname"], keep_blank_chars=False, x_tolerance=1.5)
        if not in_table(w)
    ]
    words.sort(key=lambda w: (round(w["top"]), w["x0"]))
    lines: list[list[dict]] = []
    for w in words:
        if lines and abs(lines[-1][0]["top"] - w["top"]) <= 2.5:
            lines[-1].append(w)
        else:
            lines.append([w])
    result = []
    for ws in lines:
        ws.sort(key=lambda w: w["x0"])
        text = _clean(" ".join(w["text"] for w in ws))
        if not text:
            continue
        bold_chars = sum(len(w["text"]) for w in ws if "bold" in w["fontname"].lower())
        result.append(
            _Line(
                text=text,
                top=min(w["top"] for w in ws),
                bottom=max(w["bottom"] for w in ws),
                size=round(statistics.median(w["size"] for w in ws), 1),
                bold=bold_chars >= 0.6 * sum(len(w["text"]) for w in ws),
            )
        )
    return result


def _repeating_margin_texts(pages_lines: list[tuple[float, list[_Line]]]) -> set[str]:
    """Normalised texts that appear in the top/bottom margin of at least half of the pages."""
    if len(pages_lines) < 2:
        return set()
    counts: Counter[str] = Counter()
    for height, lines in pages_lines:
        seen = {
            re.sub(r"\d+", "#", ln.text.lower())
            for ln in lines
            if ln.top < height * MARGIN_FRACTION or ln.bottom > height * (1 - MARGIN_FRACTION)
        }
        counts.update(seen)
    return {t for t, c in counts.items() if c >= max(2, len(pages_lines) / 2)}


def _flush_paragraph(para: list[_Line], page: int, blocks: list[Block]) -> None:
    if para:
        text = re.sub(r"(\w)-\n(\w)", r"\1\2", "\n".join(ln.text for ln in para))
        blocks.append(Block("text", text, page))
        para.clear()


def parse_pdf(path: Path) -> tuple[list[Block], int]:
    try:
        pdf = pdfplumber.open(str(path))
    except (PDFSyntaxError, ValueError, KeyError, OSError) as e:
        raise BadRequestError(f"Could not read PDF: {e}") from e
    with pdf:
        page_count = len(pdf.pages)
        raw: list[tuple[int, float, list[_Line], list[tuple[float, str]]]] = []
        for number, page in enumerate(pdf.pages, start=1):
            try:
                tables = [t for t in page.find_tables() if len(t.rows) >= 2 and len(t.rows[0].cells) >= 2]
                table_items = [(t.bbox[1], table_to_markdown(t.extract())) for t in tables]
                lines = _page_lines(page, [t.bbox for t in tables])
            except Exception as e:  # malformed page: fall back to plain text for this page
                logger.warning("pdfplumber failed on page %d (%s); using plain text", number, type(e).__name__)
                text = page.extract_text() or ""
                lines = [_Line(t, i * 12.0, i * 12.0 + 10, 10, False) for i, t in enumerate(text.splitlines()) if t]
                table_items = []
            raw.append((number, float(page.height), lines, [t for t in table_items if t[1]]))

    sizes: Counter[float] = Counter()
    for _, _, lines, _ in raw:
        for ln in lines:
            sizes[ln.size] += len(ln.text)
    body_size = sizes.most_common(1)[0][0] if sizes else 10.0

    margin_texts = _repeating_margin_texts([(h, lines) for _, h, lines, _ in raw])
    kept: list[tuple[int, float, list[_Line], list[tuple[float, str]]]] = []
    for number, height, lines, tables in raw:
        body = []
        for ln in lines:
            in_margin = ln.top < height * MARGIN_FRACTION or ln.bottom > height * (1 - MARGIN_FRACTION)
            repeating = re.sub(r"\d+", "#", ln.text.lower()) in margin_texts
            # running headers/footers: repeated across pages, page numbers, or small print in the margin
            if in_margin and (repeating or PAGE_NUMBER.match(ln.text) or ln.size < body_size * 0.9):
                continue
            body.append(ln)
        kept.append((number, height, body, tables))
    sizes = Counter()
    for _, _, lines, _ in kept:
        for ln in lines:
            sizes[ln.size] += len(ln.text)
    heading_sizes = sorted({s for s in sizes if s >= body_size * 1.15}, reverse=True)

    def heading_level(ln: _Line) -> int | None:
        if len(ln.text) > 120 or ln.text.endswith((".", ",", ";", ":")) and ln.size < body_size * 1.15:
            return None
        if ln.size in heading_sizes:
            return heading_sizes.index(ln.size) + 1
        numbered = _numbered_level(ln.text)
        if ln.bold and ln.size >= body_size and len(ln.text) <= 90:
            return numbered or len(heading_sizes) + 1
        if numbered and (ln.bold or _is_caps_heading(re.sub(r"^[\d.]+\s*", "", ln.text))):
            return numbered
        if _is_caps_heading(ln.text) and len(ln.text.split()) <= 8:
            return len(heading_sizes) + 1
        return None

    blocks: list[Block] = []
    for number, _, lines, tables in kept:
        items: list[tuple[float, str, object]] = [(ln.top, "line", ln) for ln in lines]
        items += [(top, "table", md) for top, md in tables]
        items.sort(key=lambda i: i[0])
        para: list[_Line] = []
        for _, kind, item in items:
            if kind == "table":
                _flush_paragraph(para, number, blocks)
                blocks.append(Block("table", item, number))  # type: ignore[arg-type]
                continue
            ln: _Line = item  # type: ignore[assignment]
            level = heading_level(ln)
            if level is not None:
                _flush_paragraph(para, number, blocks)
                blocks.append(Block("heading", ln.text, number, level))
                continue
            if para:
                gap = ln.top - para[-1].bottom
                if gap > max(ln.size, para[-1].size) * 1.0 or BULLET.match(ln.text):
                    _flush_paragraph(para, number, blocks)
            para.append(ln)
        _flush_paragraph(para, number, blocks)
    return blocks, page_count


def parse_pdf_plain(path: Path) -> tuple[list[Block], int]:
    """Fallback when pdfplumber cannot open a file pypdf can still read."""
    pages = [page.extract_text() or "" for page in PdfReader(str(path)).pages]
    return [b for i, t in enumerate(pages, start=1) for b in parse_text(t, page=i)], len(pages)


# ---------------------------------------------------------------- Markdown / text


def parse_markdown(text: str, page: int = 1) -> list[Block]:
    blocks: list[Block] = []
    buffer: list[str] = []
    table: list[str] = []

    def flush_text() -> None:
        content = "\n".join(buffer).strip()
        if content:
            blocks.append(Block("text", content, page))
        buffer.clear()

    def flush_table() -> None:
        if table:
            blocks.append(Block("table", "\n".join(table), page))
        table.clear()

    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if stripped.startswith("|"):
            flush_text()
            table.append(stripped)
            continue
        flush_table()
        if m := re.match(r"^(#{1,6})\s+(.*)$", stripped):
            flush_text()
            blocks.append(Block("heading", m.group(2).strip(), page, len(m.group(1))))
        elif not stripped:
            flush_text()
        else:
            buffer.append(stripped)
    flush_table()
    flush_text()
    return blocks


def parse_text(text: str, page: int = 1) -> list[Block]:
    blocks: list[Block] = []
    for para in re.split(r"\n\s*\n", text):
        lines = [_clean(ln) for ln in para.splitlines() if _clean(ln)]
        while lines:
            first = lines[0]
            level = _numbered_level(first) if len(lines) > 1 or _is_caps_heading(first) else None
            if level or (_is_caps_heading(first) and len(first.split()) <= 8):
                blocks.append(Block("heading", first, page, level or 1))
                lines = lines[1:]
                continue
            break
        if lines:
            blocks.append(Block("text", "\n".join(lines), page))
    return blocks


def parse_file(path: Path) -> tuple[list[Block], int]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        try:
            return parse_pdf(path)
        except BadRequestError:
            try:
                return parse_pdf_plain(path)
            except Exception as e:
                raise BadRequestError(f"Could not read PDF: {e}") from e
    pages = path.read_text(encoding="utf-8", errors="ignore").split("\f")
    parse = parse_markdown if suffix == ".md" else parse_text
    return [b for i, p in enumerate(pages, start=1) for b in parse(p, page=i)], len(pages)
