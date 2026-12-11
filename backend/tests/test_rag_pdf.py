"""PDF extraction tests with an injected reader (no real PDF parser needed)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from portfolio_ai.rag.pdf import (
    PdfError,
    build_resume_document,
    extract_pdf_pages,
    page_count,
)


@dataclass
class FakePage:
    text: str | None

    def extract_text(self) -> str | None:
        return self.text


class FakeReader:
    def __init__(self, pages: list[FakePage], encrypted: bool = False) -> None:
        self.pages = pages
        self.is_encrypted = encrypted


def _pdf(tmp_path: Path, size: int = 10) -> Path:
    path = tmp_path / "resume.pdf"
    path.write_bytes(b"x" * size)
    return path


def test_extracts_pages_and_skips_blank(tmp_path: Path) -> None:
    reader = FakeReader([FakePage("Page one text"), FakePage("  "), FakePage("Page three")])
    pages = extract_pdf_pages(_pdf(tmp_path), reader_factory=lambda _: reader)
    assert [(page.number, page.text) for page in pages] == [
        (1, "Page one text"),
        (3, "Page three"),
    ]


def test_builds_resume_document_with_page_metadata(tmp_path: Path) -> None:
    reader = FakeReader(
        [FakePage("Summary\nBuilt retrieval systems."), FakePage("Experience\nEngineer at ACME.")]
    )
    document = build_resume_document(
        _pdf(tmp_path),
        max_chars=500,
        overlap_chars=0,
        reader_factory=lambda _: reader,
    )
    assert document.external_id == "resume:resume"
    assert page_count(document) == 2
    assert any(chunk.metadata.get("page") == "2" for chunk in document.chunks)


def test_safety_limits(tmp_path: Path) -> None:
    path = _pdf(tmp_path)
    with pytest.raises(PdfError, match="larger than"):
        extract_pdf_pages(path, max_bytes=5, reader_factory=lambda _: FakeReader([FakePage("x")]))
    with pytest.raises(PdfError, match="Encrypted"):
        extract_pdf_pages(
            path,
            reader_factory=lambda _: FakeReader([FakePage("x")], encrypted=True),
        )
    with pytest.raises(PdfError, match="no extractable text"):
        extract_pdf_pages(path, reader_factory=lambda _: FakeReader([FakePage(" ")]))
    with pytest.raises(PdfError, match="not a PDF"):
        other = tmp_path / "resume.txt"
        other.write_text("text", encoding="utf-8")
        extract_pdf_pages(other, reader_factory=lambda _: FakeReader([FakePage("x")]))
