"""
Reads the text of a PDF, in a process of its own.

A small PDF can be built to need gigabytes of memory or minutes of work. With a
separate process and hard limits such a file only stops itself, not the server.

This file is also that process: ``python -P pdf.py <file>`` prints the text. It
must stay light, so nothing from ``app`` is imported here.
"""
import logging
import subprocess
import sys
import threading

MAX_PAGES = 15
MAX_CHARS = 100_000
MEMORY_LIMIT = 256 * 1024 * 1024
TIME_LIMIT_S = 60
_EXIT_LOCKED = 3

logger = logging.getLogger(__name__)
# Each file may use half of the server's memory, so they take turns.
_turn = threading.Lock()


class UnreadablePdf(Exception):
    """The message is written for the person who uploaded the file."""


def read_pdf(path: str) -> str:
    try:
        with _turn:
            # -P: this folder has an email.py that must not replace Python's own.
            done = subprocess.run(
                [sys.executable, "-P", __file__, path], capture_output=True, timeout=TIME_LIMIT_S
            )
    except subprocess.TimeoutExpired:
        raise UnreadablePdf("This PDF takes too long to read. Please upload a simpler version.") from None
    if done.returncode == _EXIT_LOCKED:
        raise UnreadablePdf("This PDF is protected with a password. Please upload an unlocked copy.")
    if done.returncode != 0:
        logger.warning("PDF reader stopped with %s: %s", done.returncode, done.stderr.decode("utf-8", "replace")[-300:])
        raise UnreadablePdf("We couldn't open this PDF. Please export it again and retry.")
    text = done.stdout.decode("utf-8", "replace").strip()
    if not text:
        raise UnreadablePdf(
            "We couldn't read any text in this PDF. If it is a scan or a picture, please upload a version with real text."
        )
    return text


def _main(path: str) -> int:
    try:
        import resource
    except ImportError:  # Windows, only used for local dev
        pass
    else:
        resource.setrlimit(resource.RLIMIT_DATA, (MEMORY_LIMIT, MEMORY_LIMIT))

    import pypdfium2
    from pypdfium2.raw import FPDF_ERR_PASSWORD

    try:
        pdf = pypdfium2.PdfDocument(path)
    except pypdfium2.PdfiumError as exc:
        if exc.err_code == FPDF_ERR_PASSWORD:
            return _EXIT_LOCKED
        raise
    room = MAX_CHARS
    for number in range(min(len(pdf), MAX_PAGES)):
        page = pdf[number].get_textpage()
        text = page.get_text_range(count=min(page.count_chars(), room))
        sys.stdout.buffer.write((text.replace("\r\n", "\n").replace("\x00", "") + "\n").encode("utf-8", "replace"))
        room -= len(text)
        if room <= 0:
            break
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1]))
