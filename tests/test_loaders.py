from app.ingestion.loaders import SCANNED_WARNING, load_file, normalize_text
from app.ingestion.parsers import parse_markdown, parse_text, table_to_markdown
from app.ingestion.splitter import chunk_blocks, split_table, strip_header
from scripts.simple_pdf import PdfBuilder, build_pdf


def _report_pdf() -> bytes:
    b = PdfBuilder(header="Northwind Annual Report 2025", footer="Confidential | Page {page} of {pages}")
    b.heading("1. Financial Highlights", 1).para("Revenue grew strongly in fiscal 2025 driven by cloud demand.")
    b.heading("1.1 Key Metrics", 2).table([["Metric", "FY2024", "FY2025"], ["Revenue", "812.4", "1,004.9"]])
    b.heading("1.2 Cloud Platform", 2).para("Revenue grew 24% year over year.")
    b.bullet("First risk item.").bullet("Second risk item.")
    b.page_break().heading("2. Outlook", 1).para("We expect growth to continue in 2026.")
    return b.build()


def test_pdf_pages_have_1_based_page_numbers(tmp_path):
    path = tmp_path / "a.pdf"
    path.write_bytes(build_pdf([["First page " * 10], ["Second page " * 10]]))
    loaded = load_file(path, "doc_1", "a.pdf")
    assert loaded.page_count == 2
    assert [p.metadata["page"] for p in loaded.pages] == [1, 2]
    assert loaded.pages[0].metadata == {"document_id": "doc_1", "filename": "a.pdf", "page": 1}
    assert "Second page" in loaded.pages[1].page_content
    assert loaded.warnings == []
    assert "--- Page 2 ---" in loaded.full_text


def test_scanned_pdf_warning(tmp_path):
    path = tmp_path / "scan.pdf"
    path.write_bytes(build_pdf([[]]))
    loaded = load_file(path, "doc_1", "scan.pdf")
    assert loaded.pages == []
    assert loaded.warnings == [SCANNED_WARNING]


def test_pdf_structure_headings_tables_and_margins(tmp_path):
    path = tmp_path / "report.pdf"
    path.write_bytes(_report_pdf())
    loaded = load_file(path, "doc_r", "report.pdf")
    kinds = [(b.kind, b.level, b.text.splitlines()[0]) for b in loaded.blocks]
    assert ("heading", 1, "1. Financial Highlights") in kinds
    assert ("heading", 2, "1.1 Key Metrics") in kinds
    assert ("table", 0, "| Metric | FY2024 | FY2025 |") in kinds
    assert ("heading", 1, "2. Outlook") == kinds[-2]
    text = loaded.full_text
    assert "Confidential" not in text and "Northwind Annual Report 2025" not in text  # repeating header/footer
    assert "| Revenue | 812.4 | 1,004.9 |" in text
    assert "# 1. Financial Highlights" in text
    bullets = [b.text for b in loaded.blocks if b.text.startswith("- ")]
    assert bullets == ["- First risk item.", "- Second risk item."]


def test_chunks_carry_section_path_page_and_type(tmp_path):
    path = tmp_path / "report.pdf"
    path.write_bytes(_report_pdf())
    loaded = load_file(path, "doc_r", "report.pdf")
    chunks = chunk_blocks(loaded.blocks, "doc_r", "report.pdf", chunk_size=1000, chunk_overlap=100)
    by_section = {c.metadata["section"]: c for c in chunks}
    cloud = by_section["1. Financial Highlights > 1.2 Cloud Platform"]
    assert cloud.page_content.startswith("[report.pdf | page 1 | 1. Financial Highlights > 1.2 Cloud Platform]\n")
    assert "Revenue grew 24%" in strip_header(cloud.page_content)
    table = by_section["1. Financial Highlights > 1.1 Key Metrics"]
    assert table.metadata["chunk_type"] == "table"
    assert by_section["2. Outlook"].metadata["page"] == 2
    assert [c.metadata["chunk_id"] for c in chunks if c.metadata["page"] == 2] == ["doc_r:2:0"]
    assert len({c.metadata["chunk_id"] for c in chunks}) == len(chunks)


def test_large_table_split_repeats_header():
    rows = [["Vendor", "Plan", "Price"]] + [[f"Vendor {i}", "Enterprise", f"{i * 100}"] for i in range(40)]
    parts = split_table(table_to_markdown(rows), max_chars=300)
    assert len(parts) > 1
    assert all(p.startswith("| Vendor | Plan | Price |\n| --- | --- | --- |") for p in parts)
    assert all(len(p) <= 300 for p in parts)
    assert sum(p.count("| Enterprise |") for p in parts) == 40


def test_oversized_paragraph_is_split_with_overlap():
    blocks = parse_text(" ".join(f"Sentence {i} about the contract terms." for i in range(80)))
    chunks = chunk_blocks(blocks, "d", "a.txt", chunk_size=300, chunk_overlap=50)
    assert len(chunks) > 3
    assert all(len(strip_header(c.page_content)) <= 300 for c in chunks)


def test_markdown_and_text_structure():
    md = "# Policy\nIntro text.\n\n## Limits\n| Item | Limit |\n| --- | --- |\n| Hotel | 250 |\n\nAfter table."
    blocks = parse_markdown(md)
    assert [b.kind for b in blocks] == ["heading", "text", "heading", "table", "text"]
    assert [b.level for b in blocks if b.kind == "heading"] == [1, 2]
    txt = parse_text("1. SERVICES\nThe provider shall deliver services.\n\nGENERAL TERMS\nOther text.")
    assert [(b.kind, b.text.splitlines()[0]) for b in txt] == [
        ("heading", "1. SERVICES"),
        ("text", "The provider shall deliver services."),
        ("heading", "GENERAL TERMS"),
        ("text", "Other text."),
    ]


def test_text_file_and_form_feed_pages(tmp_path):
    path = tmp_path / "notes.md"
    path.write_text("# Title\n" + "alpha " * 20 + "\f" + "beta " * 20)
    loaded = load_file(path, "doc_2", "notes.md")
    assert [p.metadata["page"] for p in loaded.pages] == [1, 2]


def test_normalize_text():
    assert normalize_text("exam-\nple  text\x00\n\n\n\nnext") == "example text\n\nnext"


def test_table_keeps_short_lead_in_and_numeric_lines_are_not_headings(tmp_path):
    b = PdfBuilder()
    b.heading("2. Financial Highlights", 1).para("All figures are in USD millions.")
    b.table([["Metric", "FY2025"], ["Revenue", "1,004.9"]])
    b.para("VAT 19%: EUR 760.00")
    path = tmp_path / "t.pdf"
    path.write_bytes(b.build())
    loaded = load_file(path, "d", "t.pdf")
    assert not any(bl.kind == "heading" and "VAT" in bl.text for bl in loaded.blocks)
    chunks = chunk_blocks(loaded.blocks, "d", "t.pdf", chunk_size=1000, chunk_overlap=100)
    table = next(c for c in chunks if c.metadata["chunk_type"] == "table")
    assert strip_header(table.page_content).startswith("All figures are in USD millions.\n\n| Metric | FY2025 |")
