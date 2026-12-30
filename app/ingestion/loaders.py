import re
from dataclasses import dataclass, field
from pathlib import Path

from langchain_core.documents import Document

from app.ingestion.parsers import Block, parse_file

SUPPORTED_EXTENSIONS = {".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/markdown"}
SCANNED_WARNING = "Document appears to be scanned or image-based; OCR is not supported in this PoC."
MIN_CHARS_PER_PAGE = 50


@dataclass
class LoadedDocument:
    pages: list[Document]
    page_count: int
    blocks: list[Block] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(f"--- Page {p.metadata['page']} ---\n{p.page_content}" for p in self.pages)


def normalize_text(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def render_block(block: Block) -> str:
    return f"{'#' * max(block.level, 1)} {block.text}" if block.kind == "heading" else block.text


def load_file(path: Path, document_id: str, filename: str) -> LoadedDocument:
    """Parse a file into structural blocks plus per-page Markdown text (headings as `#`, tables as Markdown)."""
    blocks, page_count = parse_file(path)
    base = {"document_id": document_id, "filename": filename}
    pages = []
    for number in range(1, page_count + 1):
        text = normalize_text("\n\n".join(render_block(b) for b in blocks if b.page == number))
        if text:
            pages.append(Document(page_content=text, metadata={**base, "page": number}))
    warnings: list[str] = []
    if page_count == 0 or sum(len(p.page_content) for p in pages) / page_count < MIN_CHARS_PER_PAGE:
        warnings.append(SCANNED_WARNING if path.suffix.lower() == ".pdf" else "Document contains little or no text.")
    return LoadedDocument(pages=pages, page_count=page_count, blocks=blocks, warnings=warnings)
