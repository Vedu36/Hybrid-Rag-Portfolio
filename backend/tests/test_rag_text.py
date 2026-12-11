"""Unit tests for deterministic RAG text handling."""

from __future__ import annotations

from portfolio_ai.rag.text import (
    TextBlock,
    build_document,
    chunk_blocks,
    content_hash,
    markdown_blocks,
    merge_metadata,
    normalize_text,
    query_terms,
    term_frequencies,
    tokenize,
)


def test_normalize_text_is_stable() -> None:
    raw = "Line one\r\n\r\n\r\nLine   two\x00\x01\n"
    assert normalize_text(raw) == "Line one\n\nLine two"
    assert content_hash(raw) == content_hash("Line one\n\nLine two")


def test_tokenize_and_query_terms_remove_stop_words() -> None:
    assert tokenize("RAG with pgvector, BM25 and C#") == [
        "rag",
        "with",
        "pgvector",
        "bm25",
        "and",
        "c#",
    ]
    assert query_terms("What about the RAG pipeline?") == ["rag", "pipeline"]
    assert term_frequencies("rag rag bm25") == {"rag": 2, "bm25": 1}


def test_markdown_blocks_track_headings() -> None:
    blocks = markdown_blocks("# Overview\nIntro text.\n\n## Build\nUse uv.")
    assert [(block.heading, block.text) for block in blocks] == [
        ("Overview", "Intro text."),
        ("Build", "Use uv."),
    ]


def test_chunking_is_contextual_bounded_and_deduplicated() -> None:
    text = "Sentence one. " * 80
    chunks = chunk_blocks(
        [TextBlock(text=text, heading="Details", metadata={"page": "1"})],
        document_title="Resume",
        kind="resume",
        max_chars=220,
        overlap_chars=40,
    )
    assert len(chunks) > 1
    assert all(len(chunk.content) < 400 for chunk in chunks)
    assert all(chunk.content.startswith("Resume — Details\n") for chunk in chunks)
    assert all(chunk.metadata["page"] == "1" for chunk in chunks)
    assert all(chunk.token_count > 0 for chunk in chunks)
    assert len({chunk.content_hash for chunk in chunks}) == len(chunks)
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))


def test_duplicate_blocks_are_deduplicated() -> None:
    block = TextBlock(text="The same paragraph is repeated verbatim in this document.")
    chunks = chunk_blocks(
        [block, block],
        document_title="Doc",
        kind="github_repo",
        max_chars=500,
        overlap_chars=0,
    )
    assert len(chunks) == 1


def test_build_document_skips_empty_text() -> None:
    assert (
        build_document(
            external_id="x",
            title="X",
            uri=None,
            blocks=[TextBlock(text="   ")],
            kind="resume",
        )
        is None
    )


def test_merge_metadata_flattens_scalars() -> None:
    merged = merge_metadata(
        {"repo": "alpha", "stars": 3, "archived": False, "topics": ["mcp", "rag"], "drop": None}
    )
    assert merged == {
        "repo": "alpha",
        "stars": "3",
        "archived": "false",
        "topics": "mcp, rag",
    }
