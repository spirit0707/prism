import hashlib
import io
from pathlib import Path


def parse_upload(filename: str, data: bytes) -> tuple[str, str]:
    ext = Path(filename).suffix.lower()
    if ext in {".txt", ".md", ".markdown"}:
        text = data.decode("utf-8", errors="replace").strip()
        title = Path(filename).stem.replace("_", " ").replace("-", " ")
        return title, text
    if ext == ".pdf":
        return _parse_pdf(filename, data)
    if ext in {".docx", ".doc"}:
        return _parse_docx(filename, data)
    raise ValueError(f"Unsupported file type: {ext or '(no extension)'}")


def file_external_id(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _parse_pdf(filename: str, data: bytes) -> tuple[str, str]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    parts: list[str] = []
    for page in reader.pages:
        t = page.extract_text()
        if t:
            parts.append(t)
    text = "\n\n".join(parts).strip()
    title = Path(filename).stem.replace("_", " ").replace("-", " ")
    return title, text


def _parse_docx(filename: str, data: bytes) -> tuple[str, str]:
    from docx import Document

    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    text = "\n\n".join(parts).strip()
    title = Path(filename).stem.replace("_", " ").replace("-", " ")
    return title, text
