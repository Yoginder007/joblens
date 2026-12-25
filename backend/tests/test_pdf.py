"""Reading PDFs, also ones that are built to do harm."""
import subprocess
import sys

import pytest

from app.services import pdf
from app.services.pdf import UnreadablePdf, read_pdf
from tests.pdfs import LOCKED_PDF, make_bomb, make_pdf


@pytest.fixture
def saved(tmp_path):
    def save(content: bytes) -> str:
        path = tmp_path / "file.pdf"
        path.write_bytes(content)
        return str(path)
    return save


def test_reads_every_page_in_order(saved):
    text = read_pdf(saved(make_pdf(["Jane Doe", "Backend Engineer"], ["5 years of Python"])))
    assert text.split("\n") == ["Jane Doe", "Backend Engineer", "5 years of Python"]


def test_stops_after_the_page_limit(saved):
    text = read_pdf(saved(make_pdf(*([f"page {n}."] for n in range(40)))))
    assert f"page {pdf.MAX_PAGES - 1}." in text
    assert f"page {pdf.MAX_PAGES}." not in text


def test_stops_after_the_text_limit(saved):
    text = read_pdf(saved(make_pdf(*[["x" * 5000] * 5] * 6)))
    assert len(text) <= pdf.MAX_CHARS + 100


@pytest.mark.parametrize(("content", "message"), [
    (b"%PDF-1.4 but nothing else", "couldn't open"),
    (LOCKED_PDF, "password"),
    (make_pdf([]), "couldn't read any text"),
])
def test_says_why_a_file_cannot_be_read(saved, content, message):
    with pytest.raises(UnreadablePdf, match=message):
        read_pdf(saved(content))


def test_gives_up_when_it_takes_too_long(saved, monkeypatch):
    def too_slow(*args, timeout, **kwargs):
        raise subprocess.TimeoutExpired("reader", timeout)

    monkeypatch.setattr(pdf.subprocess, "run", too_slow)
    with pytest.raises(UnreadablePdf, match="too long"):
        read_pdf(saved(make_pdf(["Jane"])))


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no memory limit per process")
def test_a_small_file_cannot_use_up_the_memory(saved):
    import resource

    bomb = make_bomb(300)
    assert len(bomb) < 1024 * 1024
    with pytest.raises(UnreadablePdf):
        read_pdf(saved(bomb))
    assert resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * 1024 < 1.3 * pdf.MEMORY_LIMIT
