"""Shared document-text extraction for the upload/index path.

The document-digestion standard (PocketPro-wide, first built for
funkStudio Nov 2026): ingestion must digest

  (a) extensionless clean printable text (Google Docs exports),
  (b) .csv,
  (c) Sheets exported as CSV but still named .xlsx,
  (d) binary .xlsx via a stdlib-only zipfile/shared-strings/
      first-sheet reader,
  (e) .docx via python-docx when installed, else a stdlib OOXML
      read (word/document.xml <w:t> runs),
  (f) skip binary garbage and empty files — never fail the import.

No new dependency. .pdf stays lib-gated (pypdf, with a PyPDF2
fallback for environments that still carry it).

Callers: backend/routes/files.py (_read_text, the live upload),
backend/services/doc_index.py (the built-in keyword index),
backend/routes/data.py (the legacy upload). Each keeps its own
return contract; this module only answers "what text is in these
bytes".
"""
from __future__ import annotations

import io


def _local(tag):
    """XML tag name without its namespace — OOXML tags are
    namespaced, and the prefix is not stable across producers."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _text_from_docx_bytes(data):
    """Stdlib-only .docx text: a .docx is a zip, and its words live
    in word/document.xml as <w:t> runs inside <w:p> paragraphs
    (table cells are paragraphs too, so their text is included).
    Used when python-docx is not installed — no new dependency.
    Raises on a malformed file; the caller turns that into a skip."""
    import zipfile
    from xml.etree import ElementTree as ET

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        xml = archive.read("word/document.xml")
    root = ET.fromstring(xml)
    lines = []
    for paragraph in root.iter():
        if _local(paragraph.tag) != "p":
            continue
        runs = "".join(
            (node.text or "")
            for node in paragraph.iter()
            if _local(node.tag) == "t"
        )
        if runs:
            lines.append(runs)
    return "\n".join(lines)


def _text_from_xlsx_bytes(data):
    """Stdlib-only .xlsx text: the first worksheet, with shared
    strings resolved, rendered one row per line, cells
    comma-separated. Used instead of openpyxl — no new dependency.
    Raises on a malformed file; the caller turns that into a skip
    (or, for a .xlsx name carrying CSV bytes — a Drive Sheets
    export — into the clean-text fallback below)."""
    import zipfile
    from xml.etree import ElementTree as ET

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = set(archive.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            for item in root.iter():
                if _local(item.tag) != "si":
                    continue
                shared.append("".join(
                    (node.text or "")
                    for node in item.iter()
                    if _local(node.tag) == "t"
                ))
        sheet = None
        for entry in ("xl/worksheets/sheet1.xml",):
            if entry in names:
                sheet = archive.read(entry)
                break
        if sheet is None:
            for entry in sorted(names):
                if (entry.startswith("xl/worksheets/sheet")
                        and entry.endswith(".xml")):
                    sheet = archive.read(entry)
                    break
        if sheet is None:
            return ""
    root = ET.fromstring(sheet)
    rows = []
    for row in root.iter():
        if _local(row.tag) != "row":
            continue
        cells = []
        for cell in row:
            if _local(cell.tag) != "c":
                continue
            kind = cell.get("t")
            value = ""
            if kind == "s":
                for node in cell.iter():
                    if _local(node.tag) == "v":
                        try:
                            value = shared[int(node.text or "0")]
                        except (ValueError, IndexError):
                            value = ""
                        break
            elif kind == "inlineStr":
                value = "".join(
                    (node.text or "")
                    for node in cell.iter()
                    if _local(node.tag) == "t"
                )
            else:
                for node in cell.iter():
                    if _local(node.tag) == "v":
                        value = node.text or ""
                        break
            cells.append(value)
        if cells:
            rows.append(", ".join(cells))
    return "\n".join(rows)


def text_from_bytes(name, data):
    """(heading, text) for a file's bytes, by name.

    Plain text, markdown and CSV always work. A file with no
    recognised extension still digests when its bytes decode as
    clean printable text — that is how Google Docs arrive
    (exported as text, named with no extension) and how Sheets
    arrive (exported as CSV, still named .xlsx). PDF works only
    if pypdf (or PyPDF2) is installed; where no reader is
    installed the clean-text gate below is the fallback, but
    where a reader is installed and rejects the file the file is
    skipped — a broken PDF's header bytes are not its text.
    DOCX uses python-docx when present and a stdlib OOXML read
    otherwise; when both reject the file it is skipped. .xlsx
    reads through the stdlib too, and a .xlsx name carrying CSV
    bytes falls through to the clean-text gate (a Drive Sheets
    export). No new dependency is required, and an unsupported
    file is skipped, never failed.
    """
    lowered = (name or "").lower()
    if lowered.endswith((".txt", ".md", ".markdown")):
        text = data.decode("utf-8", errors="replace")
        if lowered.endswith((".md", ".markdown")):
            for line in text.splitlines():
                if line.startswith("# "):
                    return line[2:].strip(), text
        return None, text
    if lowered.endswith(".csv"):
        return None, data.decode("utf-8", errors="replace")
    if lowered.endswith(".pdf"):
        reader_cls = None
        try:
            from pypdf import PdfReader as _PdfReader

            reader_cls = _PdfReader
        except ImportError:
            try:
                from PyPDF2 import PdfReader as _PdfReader2  # noqa: F401 — legacy fallback

                reader_cls = _PdfReader2
            except ImportError:
                reader_cls = None
        if reader_cls is None:
            # No PDF reader installed: fall through to the clean-text gate.
            pass
        else:
            try:
                reader = reader_cls(io.BytesIO(data))
                text = "\n".join((page.extract_text() or "") for page in reader.pages)
                return None, text
            except Exception:
                # A reader is installed and rejected the file: not a
                # readable PDF. Skip it — never index a broken file's
                # header bytes as if they were its text.
                return None, None
    if lowered.endswith(".docx"):
        try:
            from docx import Document

            doc = Document(io.BytesIO(data))
            parts = [para.text for para in doc.paragraphs]
            for table in doc.tables:
                for row in table.rows:
                    parts.append(" | ".join(cell.text for cell in row.cells))
            return None, "\n".join(parts)
        except Exception:
            pass
        try:
            return None, _text_from_docx_bytes(data)
        except Exception:
            # Both readers rejected it: not a readable .docx. Skip it
            # rather than indexing the raw bytes as text.
            return None, None
    if lowered.endswith(".xlsx"):
        try:
            return None, _text_from_xlsx_bytes(data)
        except Exception:
            pass
    # Anything else — including extensionless names. Take it as
    # text only when it decodes as clean printable text; binary
    # content (images, zips, a spreadsheet that failed to parse)
    # is skipped, never failed.
    try:
        decoded = data.decode("utf-8")
    except Exception:
        return None, None
    if not decoded.strip() or "\x00" in decoded:
        return None, None
    printable = sum(1 for ch in decoded if ch.isprintable() or ch in "\n\r\t")
    if printable >= 0.9 * max(len(decoded), 1):
        return None, decoded
    return None, None
