"""Plain-text extraction from PDF, Word and Excel files. Read-only."""

DOCUMENTS = {".pdf", ".docx", ".xlsx"}
MAX_DOCUMENT_BYTES = 10_000_000


def _pdf(path):
    from pypdf import PdfReader
    for number, page in enumerate(PdfReader(path).pages, start=1):
        yield f"[page {number}]"
        yield page.extract_text() or ""


def _docx(path):
    from docx import Document
    document = Document(path)
    for paragraph in document.paragraphs:
        yield paragraph.text
    for table in document.tables:
        for row in table.rows:
            yield "\t".join(cell.text for cell in row.cells)


def _xlsx(path):
    from openpyxl import load_workbook
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in book.worksheets:
            yield f"[sheet {sheet.title}]"
            for row in sheet.iter_rows(values_only=True):
                if any(value is not None for value in row):
                    yield "\t".join("" if value is None else str(value) for value in row)
    finally:
        book.close()


def extract_text(path, max_chars):
    """Return at most max_chars characters of the document's text."""
    reader = {".pdf": _pdf, ".docx": _docx, ".xlsx": _xlsx}[path.suffix.lower()]
    parts, size = [], 0
    for line in reader(path):
        parts.append(line)
        size += len(line) + 1
        if size > max_chars:
            break
    text = "\n".join(parts)
    if not any(line.strip() and not line.startswith(("[page ", "[sheet ")) for line in parts):
        raise ValueError("no text found; it may be a scanned image")
    return text[:max_chars]
