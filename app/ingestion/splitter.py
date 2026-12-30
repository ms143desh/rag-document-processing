"""Structure-aware chunking.

- Chunks never cross a section (heading) or page boundary, so every chunk has one exact page and section.
- Each chunk is prefixed with a context header `[file | page N | Section > Subsection]` so its embedding and
  keyword index know where it came from (paragraphs that never repeat the section name stay findable).
- Tables are atomic chunks; oversized tables are split by rows with the header row repeated in every part.
  A short lead-in paragraph right before a table (e.g. "All figures are in USD millions") travels with it.
- Oversized paragraphs fall back to recursive character splitting with overlap.
"""

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.ingestion.parsers import Block

TABLE_LEAD_IN_MAX_CHARS = 300


def chunk_header(filename: str, page: int, section: str = "") -> str:
    return f"[{filename} | page {page}{f' | {section}' if section else ''}]\n"


def strip_header(text: str) -> str:
    if text.startswith("[") and "\n" in text:
        first, rest = text.split("\n", 1)
        if " | page " in first and first.endswith("]"):
            return rest
    return text


def split_table(markdown: str, max_chars: int) -> list[str]:
    lines = markdown.splitlines()
    if len(markdown) <= max_chars or len(lines) <= 3:
        return [markdown]
    head, rows = lines[:2], lines[2:]
    parts, current = [], []
    for row in rows:
        if current and len("\n".join(head + current + [row])) > max_chars:
            parts.append("\n".join(head + current))
            current = []
        current.append(row)
    return parts + (["\n".join(head + current)] if current else [])


def chunk_blocks(
    blocks: list[Block], document_id: str, filename: str, chunk_size: int, chunk_overlap: int
) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size, chunk_overlap=chunk_overlap, separators=["\n\n", "\n", ". ", " ", ""]
    )
    chunks: list[Document] = []
    per_page_index: dict[int, int] = {}
    headings: list[tuple[int, str]] = []
    buffer: list[str] = []
    buffer_page = 0

    def section() -> str:
        return " > ".join(text for _, text in headings)

    def emit(text: str, page: int, kind: str) -> None:
        i = per_page_index.get(page, 0)
        per_page_index[page] = i + 1
        chunk_id = f"{document_id}:{page}:{i}"
        sec = section()
        chunks.append(
            Document(
                id=chunk_id,
                page_content=chunk_header(filename, page, sec) + text,
                metadata={
                    "document_id": document_id,
                    "filename": filename,
                    "page": page,
                    "chunk_index": i,
                    "chunk_id": chunk_id,
                    "section": sec,
                    "chunk_type": kind,
                },
            )
        )

    def flush() -> None:
        if buffer:
            text = "\n\n".join(buffer)
            for part in [text] if len(text) <= chunk_size else splitter.split_text(text):
                emit(part, buffer_page, "text")
            buffer.clear()

    for block in blocks:
        if block.page != buffer_page:
            flush()
            buffer_page = block.page
        if block.kind == "heading":
            flush()
            while headings and headings[-1][0] >= block.level:
                headings.pop()
            headings.append((block.level, block.text))
        elif block.kind == "table":
            lead = ""
            if buffer and len(buffer[-1]) <= TABLE_LEAD_IN_MAX_CHARS:
                lead = buffer.pop() + "\n\n"
            flush()
            for part in split_table(block.text, max(chunk_size - len(lead), 400)):
                emit(lead + part, block.page, "table")
        else:
            if buffer and len("\n\n".join(buffer)) + len(block.text) + 2 > chunk_size:
                flush()
            buffer.append(block.text)
    flush()
    return chunks
