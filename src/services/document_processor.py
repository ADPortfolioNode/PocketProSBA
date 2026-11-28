"""
Document processing service for handling various file formats.
"""
import io
import os
import uuid
from typing import List, Dict, Any, Optional
from pathlib import Path
from src.utils.config import config
from src.services.chroma_service import get_chroma_service_instance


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


def _clean_text_gate(data):
    """Text for bytes with no recognised extension: only clean
    printable text digests (how Google Docs exports arrive).
    Binary content returns None — skipped, never failed."""
    try:
        decoded = data.decode("utf-8")
    except Exception:
        return None
    if not decoded.strip() or "\x00" in decoded:
        return None
    printable = sum(1 for ch in decoded if ch.isprintable() or ch in "\n\r\t")
    if printable >= 0.9 * max(len(decoded), 1):
        return decoded
    return None


class DocumentProcessor:
    """Service for processing and chunking documents."""

    def __init__(self):
        self.chroma_service = get_chroma_service_instance()
        self.supported_extensions = config.ALLOWED_EXTENSIONS

    def process_file(self, file_path: str, filename: str) -> Dict[str, Any]:
        """Process a file and add it to the vector database."""
        try:
            # Extract text from file
            text_content = self._extract_text(file_path, filename)

            if not text_content:
                return {
                    "success": False,
                    "error": "Could not extract text from file"
                }

            # Create chunks
            chunks = self._create_chunks(text_content)

            # Prepare metadata
            metadatas = []
            ids = []
            documents = []

            for i, chunk in enumerate(chunks):
                chunk_id = f"{filename}_{i}_{str(uuid.uuid4())[:8]}"
                metadata = {
                    "source": filename,
                    "chunk_index": i,
                    "total_chunks": len(chunks),
                    "file_type": self._get_file_extension(filename),
                    "file_path": file_path
                }

                ids.append(chunk_id)
                metadatas.append(metadata)
                documents.append(chunk)

            # Add to ChromaDB
            success = self.chroma_service.add_documents(
                documents=documents,
                metadatas=metadatas,
                ids=ids
            )

            if success:
                return {
                    "success": True,
                    "message": f"Successfully processed {filename}",
                    "chunks_created": len(chunks),
                    "filename": filename
                }
            else:
                return {
                    "success": False,
                    "error": "Failed to add documents to vector database"
                }

        except Exception as e:
            return {
                "success": False,
                "error": f"Error processing file: {str(e)}"
            }

    def process_document(self, file_content: bytes, filename: str) -> List[str]:
        """Chunks for raw file bytes (the startup-ingest path reads
        files as bytes). Returns [] when nothing readable is found —
        never raises for an unsupported file."""
        try:
            text = self._extract_text_from_bytes(file_content, filename)
        except Exception as e:
            print(f"Error extracting text from {filename}: {e}")
            return []
        if not text or not text.strip():
            return []
        return self._create_chunks(text)

    def _extract_text(self, file_path: str, filename: str) -> str:
        """Extract text content from various file formats."""
        try:
            with open(file_path, "rb") as handle:
                data = handle.read()
        except Exception as e:
            print(f"Error extracting text from {filename}: {e}")
            return ""
        try:
            return self._extract_text_from_bytes(data, filename)
        except Exception as e:
            print(f"Error extracting text from {filename}: {e}")
            return ""

    def _extract_text_from_bytes(self, data: bytes, filename: str) -> str:
        """Document-digestion standard (PocketPro-wide): plain text,
        markdown and CSV always work; extensionless clean text
        digests (Google Docs exports); Sheets exported as CSV but
        still named .xlsx digest; binary .xlsx and .docx digest
        through stdlib readers; PDF via pypdf (PyPDF2 fallback).
        Where a PDF reader is installed and rejects the file the
        file is skipped, and where both .docx readers reject it
        the file is skipped — a broken file's header bytes are
        not its text. Binary garbage and empty files return "" —
        skipped, never failed. No new dependency."""
        file_ext = self._get_file_extension(filename).lower()

        if file_ext in ("txt", "csv"):
            return data.decode("utf-8", errors="replace")
        if file_ext in ("md", "markdown"):
            return self._extract_text_from_markdown(
                data.decode("utf-8", errors="replace"))
        if file_ext == "pdf":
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
                    return "\n".join(
                        (page.extract_text() or "") for page in reader.pages)
                except Exception:
                    # A reader is installed and rejected the file: not a
                    # readable PDF. Skip it.
                    return ""
        if file_ext == "docx":
            try:
                from docx import Document

                doc = Document(io.BytesIO(data))
                parts = [para.text for para in doc.paragraphs]
                for table in doc.tables:
                    for row in table.rows:
                        parts.append(
                            " | ".join(cell.text for cell in row.cells))
                return "\n".join(parts)
            except Exception:
                pass
            try:
                return _text_from_docx_bytes(data)
            except Exception:
                # Both readers rejected it: not a readable .docx. Skip it.
                return ""
        if file_ext == "xlsx":
            try:
                return _text_from_xlsx_bytes(data)
            except Exception:
                pass
        # Extensionless or unknown: only clean printable text digests.
        return _clean_text_gate(data) or ""

    def _extract_text_from_markdown(self, md_content: str) -> str:
        """Convert markdown to plain text (HTML round-trip strips
        the markup). Falls back to the raw text if the markdown
        library is not installed."""
        try:
            import markdown

            html_content = markdown.markdown(md_content)
            import re
            return re.sub(r"<[^>]+>", "", html_content)
        except Exception:
            return md_content

    def _create_chunks(self, text: str) -> List[str]:
        """Split text into chunks for processing."""
        # Simple chunking by sentences and character count
        sentences = text.split(". ")
        chunks = []
        current_chunk = ""

        for sentence in sentences:
            # If adding this sentence would exceed chunk size, save current chunk
            if len(current_chunk) + len(sentence) > config.CHUNK_SIZE:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                current_chunk = sentence
            else:
                if current_chunk:
                    current_chunk += ". " + sentence
                else:
                    current_chunk = sentence

        # Add the last chunk if it's not empty
        if current_chunk:
            chunks.append(current_chunk.strip())

        return chunks

    def _get_file_extension(self, filename: str) -> str:
        """Get file extension from filename."""
        return Path(filename).suffix[1:] if "." in filename else ""

    def is_supported_file(self, filename: str) -> bool:
        """Check if file type is supported. Extensionless files are
        supported: that is how Google Docs exports arrive, and the
        extraction decides whether there is readable text."""
        extension = self._get_file_extension(filename).lower()
        return extension in self.supported_extensions or extension == ""
