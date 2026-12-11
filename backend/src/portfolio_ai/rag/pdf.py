"""Resume PDF extraction with size, page, and encoding limits."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from portfolio_ai.rag.text import DocumentDraft, TextBlock, build_document, plain_text_blocks


class PdfError(RuntimeError):
    """Raised when a PDF cannot be read safely."""


@dataclass(frozen=True, slots=True)
class PageText:
    number: int
    text: str


class _Page(Protocol):
    def extract_text(self) -> str | None: ...


class _Reader(Protocol):
    @property
    def pages(self) -> list[_Page]: ...

    @property
    def is_encrypted(self) -> bool: ...


ReaderFactory = Callable[[Path], _Reader]


def _pypdf_reader(path: Path) -> _Reader:
    from pypdf import PdfReader

    return PdfReader(str(path))  # type: ignore[return-value]


def extract_pdf_pages(
    path: Path,
    *,
    max_bytes: int = 10_000_000,
    max_pages: int = 40,
    reader_factory: ReaderFactory | None = None,
) -> list[PageText]:
    """Extract text per page, rejecting oversized, encrypted, or empty PDFs."""
    if path.suffix.lower() != ".pdf":
        raise PdfError(f"{path.name} is not a PDF file.")
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise PdfError(f"Could not read the resume PDF at {path}.") from exc
    if size == 0:
        raise PdfError("The resume PDF is empty.")
    if size > max_bytes:
        raise PdfError(f"The resume PDF is larger than {max_bytes // 1_000_000} MB.")

    factory = reader_factory or _pypdf_reader
    try:
        reader = factory(path)
    except Exception as exc:  # pypdf raises several unrelated parser errors
        raise PdfError("The resume PDF could not be parsed.") from exc

    if reader.is_encrypted:
        raise PdfError("Encrypted PDFs are not supported. Export an unencrypted copy.")
    pages = list(reader.pages)
    if not pages:
        raise PdfError("The resume PDF has no pages.")
    if len(pages) > max_pages:
        raise PdfError(f"The resume PDF has more than {max_pages} pages.")

    extracted: list[PageText] = []
    for index, page in enumerate(pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception as exc:
            raise PdfError(f"Text extraction failed on page {index}.") from exc
        if text.strip():
            extracted.append(PageText(number=index, text=text))
    if not extracted:
        raise PdfError("The resume PDF has no extractable text. Scanned images need OCR.")
    return extracted


def build_resume_document(
    path: Path,
    *,
    max_chars: int = 1200,
    overlap_chars: int = 150,
    reader_factory: ReaderFactory | None = None,
) -> DocumentDraft:
    """Turn the resume PDF into one document with page-level metadata."""
    pages = extract_pdf_pages(path, reader_factory=reader_factory)
    blocks = [
        TextBlock(
            text=page.text,
            heading=f"Page {page.number}",
            metadata={"page": str(page.number)},
        )
        for page in pages
    ]
    document = build_document(
        external_id=f"resume:{path.stem}",
        title="Resume",
        uri=path.name,
        blocks=blocks,
        kind="resume",
        metadata={"format": "pdf", "pages": str(len(pages))},
        max_chars=max_chars,
        overlap_chars=overlap_chars,
    )
    if document is None:
        raise PdfError("The resume PDF produced no indexable text.")
    return document


def build_text_resume_document(
    text: str,
    *,
    title: str = "Resume",
    external_id: str = "resume:text",
    max_chars: int = 1200,
    overlap_chars: int = 150,
) -> DocumentDraft | None:
    """Used by tests and by plain-text resume exports."""
    return build_document(
        external_id=external_id,
        title=title,
        uri=None,
        blocks=plain_text_blocks(text),
        kind="resume",
        metadata={"format": "text"},
        max_chars=max_chars,
        overlap_chars=overlap_chars,
    )


def summarize_pdf_error(error: BaseException) -> str:
    """Keep operator-facing messages short and free of document content."""
    message = str(error)
    return message[:300] if message else "PDF ingestion failed."


def page_count(document: DocumentDraft) -> int:
    values = {chunk.metadata.get("page") for chunk in document.chunks}
    return len({value for value in values if value})


__all__ = [
    "PageText",
    "PdfError",
    "build_resume_document",
    "build_text_resume_document",
    "extract_pdf_pages",
    "page_count",
    "summarize_pdf_error",
]
