"""Text from a CV file (PDF, Word or plain text), within size limits."""

import io
import json
import re
import resource
import subprocess
import sys
import threading
import unicodedata
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from docx import Document
from docx.oxml.ns import qn

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES = 10
# How pdfplumber writes a bullet whose letter it does not know. Only at the start of a line: a whole text like this is unreadable.
BULLET = re.compile(r"(?m)^[ \t]*\(cid:\d+\)[ \t]*(?!\(cid:)(?=\S)")
MAX_CHARS = 40_000
MIN_CHARS = 50  # fewer than this and there is nothing to judge
TYPES = (".pdf", ".docx", ".txt")
# A crafted PDF can be tiny and unpack into gigabytes, so each one is read by a separate process.
MEMORY = 700 * 1024 * 1024
SECONDS = 30
READER = "from app.services import extract; extract.child()"
AT_ONCE = threading.Semaphore(2)  # two readers and the app fit inside the container's 2 GB
WAIT = 20  # seconds for a free reader


class Refused(Exception):
    """Outside the limits. Nothing is saved."""


class Unreadable(Exception):
    """A CV we cannot read. It is saved, but never judged."""


@dataclass
class Text:
    text: str
    warning: str | None = None


def kind(file_name):
    name = (file_name or "").lower()
    found = next((ending for ending in TYPES if name.endswith(ending)), None)
    if not found:
        raise Refused("Only PDF, Word (.docx) and text files can be read. Save it as one of these and try again.")
    return found


def check_size(data):
    if not data:
        raise Refused("The file is empty. Choose another file.")
    if len(data) > MAX_BYTES:
        raise Refused("The file is larger than 5 MB. Save a smaller copy, for example without pictures.")


def child():
    """Runs in the separate process: PDF bytes in, the result out as JSON."""
    for limit, value in ((resource.RLIMIT_AS, MEMORY), (resource.RLIMIT_CPU, SECONDS + 5)):
        try:
            resource.setrlimit(limit, (value, value))
        except (ValueError, OSError):
            pass  # macOS does not allow a memory limit; the time limit still applies
    try:
        reader = {".pdf": _pdf, ".docx": _word}[sys.argv[1]]
        text, warning = reader(sys.stdin.buffer.read())
        answer = {"text": text, "warning": warning}
    except Refused as error:
        answer = {"refused": str(error)}
    json.dump(answer, sys.stdout)


def _apart(data, ending):
    if not AT_ONCE.acquire(timeout=WAIT):
        # Refused, not unreadable: nothing is saved, so a good CV is never marked as a bad one.
        raise Refused("Scout is busy reading other files. Please try again in a minute.")
    try:
        try:
            done = subprocess.run([sys.executable, "-c", READER, ending], input=data, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, timeout=SECONDS, cwd=Path(__file__).parents[2])
        finally:
            AT_ONCE.release()
    except subprocess.TimeoutExpired:
        raise Unreadable("This file took too long or too much memory to read.")
    if done.returncode != 0:
        raise Unreadable("The file could not be opened. It may be damaged, locked, or too much to read.")
    answer = json.loads(done.stdout)
    if "refused" in answer:
        raise Refused(answer["refused"])
    return answer["text"], answer["warning"]


def up_to_limit(file):
    """The bytes of an open file, but never much more than is allowed. `read` refuses one that is too big."""
    return file.read(MAX_BYTES + 1)


def read(data, file_name):
    ending = kind(file_name)
    check_size(data)
    try:
        text, warning = _plain(data) if ending == ".txt" else _apart(data, ending)
    except (Refused, Unreadable):
        raise
    except Exception:
        raise Unreadable("The file could not be opened. It may be damaged or locked with a password.")

    # NFKC turns joined letters such as "ﬁ" back into "fi", so quotes can match.
    text = unicodedata.normalize("NFKC", text.replace("\x00", "")).strip()
    text = BULLET.sub("- ", text)
    if len(text) > MAX_CHARS:
        raise Refused("The CV is too long to check. Upload a shorter version.")

    visible = "".join(text.split())
    letters = sum(char.isalpha() for char in visible)
    if len(visible) < MIN_CHARS or letters < len(visible) / 2 or text.count("(cid:") > 10:
        raise Unreadable("No readable text was found. It may be a scan or a picture.")
    return Text(text, warning)


def _plain(data):
    return data.decode("utf-8-sig", errors="replace"), None


def _pdf(data):
    with pdfplumber.open(io.BytesIO(data)) as document:
        if len(document.pages) > MAX_PAGES:
            raise Refused("The CV has more than 10 pages. Upload a shorter version.")
        pages, length = [], 0
        for page in document.pages:
            pages.append(_page(page))
            length += len(pages[-1])
            if length > MAX_CHARS:  # stop now rather than after reading everything
                raise Refused("The CV is too long to check. Upload a shorter version.")

    empty = [str(number) for number, text in enumerate(pages, 1) if not text.strip()]
    warning = None
    if empty and len(empty) < len(pages):
        warning = f"No text could be read on page {', '.join(empty)}. Something may be missing."
    return "\n".join(pages), warning


def _page(page):
    """One page of text. If it has two columns, the left one is read first, then the right one."""
    split = _columns(page)
    if not split:
        return page.extract_text() or ""

    x, top = split
    areas = [(0, 0, page.width, top), (0, top, x, page.height), (x, top, page.width, page.height)]
    parts = [page.within_bbox(area).extract_text() for area in areas if area[3] > area[1]]
    return "\n".join(part for part in parts if part)


def _columns(page):
    """(x of the gap between two columns, where the columns start), or None for a normal page."""
    words = page.extract_words()
    best = None
    for x in range(int(page.width * 0.25), int(page.width * 0.75), 4):
        crossing = [w for w in words if w["x0"] < x + 6 and w["x1"] > x - 6]
        # A title across the whole width is allowed, but only near the top of the page.
        if any(w["bottom"] > page.height * 0.2 for w in crossing):
            continue
        top = max((w["bottom"] + 0.5 for w in crossing), default=0)

        left = [w for w in words if w["top"] >= top and w["x1"] <= x]
        right = [w for w in words if w["top"] >= top and w["x0"] >= x]
        starts = {}
        for word in right:
            line = round(word["top"])
            starts[line] = min(starts.get(line, word["x0"]), word["x0"])
        if len({round(w["top"]) for w in left}) < 8 or len(starts) < 8:
            continue

        # A real column has a straight left edge and a good share of the text. Dates set at the right do not.
        edge, _ = Counter(round(s / 5) for s in starts.values()).most_common(1)[0]
        aligned = sum(abs(s / 5 - edge) <= 1 for s in starts.values())
        right_chars = sum(len(w["text"]) for w in right)
        all_chars = right_chars + sum(len(w["text"]) for w in left)
        # Of all the gaps that work, take the one that leaves the least above it mixed.
        if aligned >= len(starts) * 0.6 and right_chars >= all_chars * 0.25 and (best is None or top < best[1]):
            best = x, top
    return best


def _word(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if sum(item.file_size for item in archive.infolist()) > 50 * 1024 * 1024:
            raise Refused("The Word file is too large when opened. Save it without pictures and try again.")

    document = Document(io.BytesIO(data))
    parts = [section.header._element for section in document.sections if not section.header.is_linked_to_previous]
    parts.append(document.element.body)
    # Walking every paragraph element also finds text inside tables and text boxes.
    lines, length = [], 0
    for part in parts:
        for p in part.iter(qn("w:p")):
            line = "".join((node.text or "") if node.tag == qn("w:t") else " " for node in p.iter(qn("w:t"), qn("w:tab")))
            if line.strip():
                lines.append(line)
                length += len(line)
                if length > MAX_CHARS:  # stop now rather than after reading everything
                    raise Refused("The CV is too long to check. Upload a shorter version.")
    return "\n".join(lines), None
