"""Document-digestion standard (PocketPro-wide, first built for
funkStudio Nov 2026) applied to SBA: ingestion must digest

  (a) extensionless clean printable text (Google Docs exports),
  (b) .csv,
  (c) Sheets exported as CSV but still named .xlsx,
  (d) binary .xlsx via a stdlib-only reader,
  (e) .docx via python-docx when installed, else a stdlib OOXML read,
  (f) skip binary garbage and empty files — never fail the import.

No new dependency. .pdf stays lib-gated (pypdf, PyPDF2 fallback).

Covers the three SBA extraction points (routes/files._read_text,
services/doc_index.extract_text, src DocumentProcessor) and the
live upload path end to end.
"""
import io
import zipfile

import pytest

from backend.services.text_extract import text_from_bytes
from backend.services import doc_index
from backend.routes import files as files_routes
from backend.tests.auth_helpers import authenticate

DOC_TEXT = b"7(a) loan guide\nA 7(a) loan can fund working capital."
CSV_TEXT = b"Program,Max\n7(a),5000000\n504,5500000\n"
BINARY_GARBAGE = bytes([0, 1, 2, 3, 250, 251, 252, 0, 0, 9])


def _make_pdf_bytes(text="Hello SBA loan"):
    """A minimal valid one-page PDF, built in code (offsets
    computed, not hand-counted).

    No PDF-creation library is installed and the repo's one .pdf
    fixture is itself a fake, so the real-PDF path is proved with
    a hand-built document. Verified against pypdf: it extracts
    the text string."""
    stream = f"BT /F1 24 Tf 100 700 Td ({text}) Tj ET".encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i)
        out.write(body)
        out.write(b"\nendobj\n")
    xref_pos = out.tell()
    out.write(b"xref\n0 %d\n" % (len(objs) + 1))
    out.write(b"0000000000 65535 f \n")
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
              % (len(objs) + 1, xref_pos))
    return out.getvalue()


def _make_docx_bytes():
    """A minimal real .docx (zip + word/document.xml), built with
    the stdlib — the same structure Word and Drive produce."""
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/'
        'wordprocessingml/2006/main"><w:body>'
        "<w:p><w:r><w:t>7(a) loan checklist</w:t></w:r>"
        "<w:r><w:t> — gather these first</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Tax returns $0</w:t></w:r></w:p>"
        "</w:body></w:document>"
    ).encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("[Content_Types].xml", b"<Types/>")
        archive.writestr("word/document.xml", document)
    return buf.getvalue()


def _make_xlsx_bytes():
    """A minimal real .xlsx (zip + shared strings + one sheet),
    built with the stdlib — the same structure Excel and Drive
    produce."""
    shared = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/'
        '2006/main" count="4" uniqueCount="4">'
        "<si><t>Program</t></si><si><t>Max</t></si>"
        "<si><t>7(a)</t></si><si><t>504</t></si></sst>"
    ).encode("utf-8")
    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/'
        'spreadsheetml/2006/main"><sheetData>'
        '<row r="1"><c r="A1" t="s"><v>0</v></c>'
        '<c r="B1" t="s"><v>1</v></c></row>'
        '<row r="2"><c r="A2" t="s"><v>2</v></c>'
        '<c r="B2"><v>5000000</v></c></row>'
        '<row r="3"><c r="A3" t="s"><v>3</v></c>'
        '<c r="B3"><v>5500000</v></c></row>'
        "</sheetData></worksheet>"
    ).encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("[Content_Types].xml", b"<Types/>")
        archive.writestr("xl/sharedStrings.xml", shared)
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


# --- text_from_bytes: the digestion point --------------------

def test_extensionless_clean_text_digests():
    # A Google Doc export: text bytes, no extension in the name.
    heading, text = text_from_bytes("Loan Guide", DOC_TEXT)
    assert heading is None
    assert text.startswith("7(a) loan guide")


def test_xlsx_name_with_csv_bytes_digests():
    # A Google Sheet export: CSV bytes, still named .xlsx.
    heading, text = text_from_bytes("programs.xlsx", CSV_TEXT)
    assert heading is None
    assert "7(a),5000000" in text


def test_csv_digests():
    heading, text = text_from_bytes("programs.csv", CSV_TEXT)
    assert text.startswith("Program,Max")


def test_binary_xlsx_digests_via_stdlib():
    heading, text = text_from_bytes("programs.xlsx", _make_xlsx_bytes())
    assert text == "Program, Max\n7(a), 5000000\n504, 5500000"


def test_binary_docx_digests_via_stdlib():
    heading, text = text_from_bytes("checklist.docx", _make_docx_bytes())
    assert "7(a) loan checklist" in text
    assert "Tax returns $0" in text


def test_binary_garbage_is_skipped_not_failed():
    assert text_from_bytes("photo", BINARY_GARBAGE) == (None, None)
    assert text_from_bytes("photo.png", BINARY_GARBAGE) == (None, None)
    assert text_from_bytes("broken.xlsx", BINARY_GARBAGE) == (None, None)
    assert text_from_bytes("broken.docx", BINARY_GARBAGE) == (None, None)
    assert text_from_bytes("broken.pdf", BINARY_GARBAGE) == (None, None)


def test_empty_text_is_skipped():
    assert text_from_bytes("Empty Guide", b"  \n ") == (None, None)


def test_existing_txt_and_md_behaviour_unchanged():
    assert text_from_bytes("guide.txt", b"hello")[1] == "hello"
    heading, text = text_from_bytes("guide.md", b"# Loan Guide\nbody here\n")
    assert heading == "Loan Guide"
    assert "body here" in text


def test_malformed_pdf_is_skipped_not_indexed():
    # Same fake bytes as test_doc_rag's scan.pdf: pypdf is
    # installed here, so it rejects them, and the helper must
    # return (None, None) rather than the header string.
    # Where no PDF reader is installed the clean-text gate below
    # is the fallback instead (the funkStudio case).
    heading, text = text_from_bytes("scan.pdf", b"%PDF-1.4 not really a pdf")
    assert heading is None
    assert text is None


def test_real_pdf_digests():
    # A real PDF digests through pypdf (fixture built in code).
    heading, text = text_from_bytes("loan.pdf", _make_pdf_bytes())
    assert heading is None
    assert "Hello SBA loan" in text


# --- files._read_text: the live upload extraction ------------

def test_read_text_xlsx_and_extensionless(tmp_path):
    xlsx = tmp_path / "programs.xlsx"
    xlsx.write_bytes(_make_xlsx_bytes())
    assert "7(a), 5000000" in files_routes._read_text(str(xlsx), "programs.xlsx")
    doc = tmp_path / "Loan Guide"
    doc.write_bytes(DOC_TEXT)
    assert "7(a) loan guide" in files_routes._read_text(str(doc), "Loan Guide")
    garbage = tmp_path / "photo"
    garbage.write_bytes(BINARY_GARBAGE)
    assert files_routes._read_text(str(garbage), "photo") == ""


def test_allowed_gate_admits_xlsx_and_extensionless():
    assert files_routes._allowed("programs.xlsx")
    assert files_routes._allowed("Loan Guide")
    assert files_routes._allowed("notes.csv")
    assert not files_routes._allowed("setup.exe")
    assert not files_routes._allowed("photo.png")


# --- doc_index.extract_text: the keyword-index extraction ----

def test_doc_index_extracts_xlsx_and_extensionless(tmp_path):
    xlsx = tmp_path / "programs.xlsx"
    xlsx.write_bytes(_make_xlsx_bytes())
    text, pages = doc_index.extract_text(str(xlsx), "programs.xlsx")
    assert "7(a), 5000000" in text
    assert pages is None
    doc = tmp_path / "Loan Guide"
    doc.write_bytes(DOC_TEXT)
    text, _ = doc_index.extract_text(str(doc), "Loan Guide")
    assert "working capital" in text


def test_doc_index_rejects_binary_garbage(tmp_path):
    garbage = tmp_path / "photo"
    garbage.write_bytes(BINARY_GARBAGE)
    with pytest.raises(ValueError):
        doc_index.extract_text(str(garbage), "photo")


# --- DocumentProcessor (src stack): the assistant/startup path

def _processor_without_chroma():
    """Extraction needs no Chroma: build the processor without
    running __init__ (which connects the vector store)."""
    from src.services.document_processor import DocumentProcessor
    from src.utils.config import config

    proc = DocumentProcessor.__new__(DocumentProcessor)
    proc.supported_extensions = config.ALLOWED_EXTENSIONS
    return proc


def test_document_processor_imports_and_extracts(tmp_path):
    # The module used to fail at import: PyPDF2 is not installed.
    proc = _processor_without_chroma()
    xlsx = tmp_path / "programs.xlsx"
    xlsx.write_bytes(_make_xlsx_bytes())
    assert "7(a), 5000000" in proc._extract_text(str(xlsx), "programs.xlsx")
    doc = tmp_path / "Loan Guide"
    doc.write_bytes(DOC_TEXT)
    assert "7(a) loan guide" in proc._extract_text(str(doc), "Loan Guide")
    csv_file = tmp_path / "programs.csv"
    csv_file.write_bytes(CSV_TEXT)
    assert "504,5500000" in proc._extract_text(str(csv_file), "programs.csv")
    garbage = tmp_path / "photo"
    garbage.write_bytes(BINARY_GARBAGE)
    assert proc._extract_text(str(garbage), "photo") == ""


def test_document_processor_process_document_bytes():
    proc = _processor_without_chroma()
    chunks = proc.process_document(DOC_TEXT, "Loan Guide")
    assert chunks and "working capital" in " ".join(chunks)
    assert proc.process_document(BINARY_GARBAGE, "photo") == []
    assert proc.process_document(b"  ", "Empty Guide") == []


def test_document_processor_supported_gate():
    proc = _processor_without_chroma()
    assert proc.is_supported_file("programs.xlsx")
    assert proc.is_supported_file("Loan Guide")
    assert proc.is_supported_file("notes.csv")
    assert not proc.is_supported_file("setup.exe")


# --- Live upload path end to end -----------------------------

@pytest.fixture
def client(tmp_path, monkeypatch):
    from backend.app import create_app

    upload_dir = tmp_path / "uploads"
    monkeypatch.setattr(files_routes, "UPLOAD_FOLDER", str(upload_dir))
    # Never let the soft RAG ingest touch Chroma or the network.
    monkeypatch.setattr(
        "backend.services.rag.get_rag_manager", lambda: None, raising=False)
    app = create_app("testing")
    app.config["TESTING"] = True
    with app.test_client() as c:
        authenticate(c, app)
        c.upload_dir = upload_dir
        yield c


def _upload(client, filename, data):
    return client.post(
        "/api/files",
        data={"file": (io.BytesIO(data), filename)},
        content_type="multipart/form-data",
    )


def test_live_upload_xlsx_is_indexed_and_searchable(client):
    resp = _upload(client, "programs.xlsx", _make_xlsx_bytes())
    assert resp.status_code == 200, resp.get_data(as_text=True)
    body = resp.get_json()
    assert body["success"] is True
    assert body.get("indexed") is True
    hits = doc_index.index(str(client.upload_dir)).search("5000000")
    assert hits and hits[0]["doc"] == "programs.xlsx"


def test_live_upload_extensionless_is_indexed_and_searchable(client):
    resp = _upload(client, "Loan Guide", DOC_TEXT)
    assert resp.status_code == 200, resp.get_data(as_text=True)
    body = resp.get_json()
    assert body["success"] is True
    assert body.get("indexed") is True
    hits = doc_index.index(str(client.upload_dir)).search("working capital")
    assert hits and "Loan" in hits[0]["doc"]


def test_live_upload_binary_garbage_succeeds_but_is_not_indexed(client):
    resp = _upload(client, "photo", BINARY_GARBAGE)
    assert resp.status_code == 200, resp.get_data(as_text=True)
    body = resp.get_json()
    assert body["success"] is True
    assert body.get("indexed") is False
    assert doc_index.index(str(client.upload_dir)).documents() == {}
