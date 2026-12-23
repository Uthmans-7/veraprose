"""Document loaders and writers supporting .txt, .md, .tex, and optional .docx / .pdf."""

from __future__ import annotations

from pathlib import Path


def read_document(path: Path) -> str:
    """Read text from .txt, .md, .tex, .docx, or .pdf files."""
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md", ".markdown", ".tex", ".rst", ""}:
        return path.read_text(encoding="utf-8")

    if suffix == ".docx":
        try:
            import docx  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "Reading .docx files requires python-docx. Install with: pip install 'veraprose[docs]'"
            ) from exc
        doc = docx.Document(str(path))
        return "\n\n".join(p.text for p in doc.paragraphs if p.text.strip())

    if suffix == ".pdf":
        try:
            from pypdf import PdfReader  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "Reading .pdf files requires pypdf. Install with: pip install 'veraprose[docs]'"
            ) from exc
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(p.strip() for p in pages if p.strip())

    # Default fallback to UTF-8 text
    return path.read_text(encoding="utf-8")


def write_document(path: Path, content: str) -> None:
    """Write text to .txt, .md, .tex, or optional .docx files."""
    suffix = path.suffix.lower()
    if suffix == ".docx":
        try:
            import docx  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "Writing .docx files requires python-docx. Install with: pip install 'veraprose[docs]'"
            ) from exc
        doc = docx.Document()
        for para in content.split("\n\n"):
            if para.strip():
                doc.add_paragraph(para.strip())
        doc.save(str(path))
        return

    path.write_text(content, encoding="utf-8")
