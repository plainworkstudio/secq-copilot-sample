"""Load and chunk local Markdown / text policy files.

Every chunk keeps the exact source line numbers and a verbatim quote so that
citations can be checked against the file by a human reviewer.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, List

from .model import Chunk
from .retrieval import canonical_tokens

POLICY_SUFFIXES = {".md", ".markdown", ".txt"}
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
MAX_CHUNK_LINES = 14
MAX_CHUNK_CHARS = 1000


class KnowledgeError(ValueError):
    """Raised when no usable policy files are found."""


def _policy_files(path: Path) -> List[Path]:
    if path.is_file():
        if path.suffix.lower() not in POLICY_SUFFIXES:
            raise KnowledgeError(f"Unsupported policy file type: {path.suffix}")
        return [path]
    if not path.is_dir():
        raise KnowledgeError(f"Policy path does not exist: {path}")
    files = sorted(
        p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in POLICY_SUFFIXES
    )
    if not files:
        raise KnowledgeError(f"No .md/.markdown/.txt policy files found in {path}")
    return files


def _sections(lines: List[str]):
    """Yield (heading, [(line_number, line_text), ...]) in document order."""
    heading_stack: List[tuple] = []
    current_heading = "Preamble"
    buffer: List[tuple] = []

    for number, raw in enumerate(lines, start=1):
        match = HEADING_RE.match(raw.strip())
        if match:
            if buffer:
                yield current_heading, buffer
                buffer = []
            level = len(match.group(1))
            title = match.group(2).strip()
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            heading_stack.append((level, title))
            current_heading = " > ".join(title for _, title in heading_stack)
            continue
        if raw.strip():
            buffer.append((number, raw.strip()))

    if buffer:
        yield current_heading, buffer


def _split_lines(entries: List[tuple]) -> Iterable[List[tuple]]:
    window: List[tuple] = []
    for entry in entries:
        projected = "\n".join(text for _, text in window + [entry])
        if window and (len(window) >= MAX_CHUNK_LINES or len(projected) > MAX_CHUNK_CHARS):
            yield window
            window = []
        window.append(entry)
    if window:
        yield window


def load_knowledge(path) -> List[Chunk]:
    """Load policy files into deterministic, line-addressable chunks."""
    base = Path(path)
    files = _policy_files(base)
    chunks: List[Chunk] = []

    for file in files:
        lines = file.read_text(encoding="utf-8").splitlines()
        for heading, entries in _sections(lines):
            for window in _split_lines(entries):
                text = "\n".join(text for _, text in window).strip()
                if not text:
                    continue
                quote_number, quote = max(
                    window,
                    key=lambda item: (len(set(canonical_tokens(item[1]))), -item[0]),
                )
                chunks.append(
                    Chunk(
                        source_file=file.name,
                        source_path=str(file),
                        heading=heading,
                        start_line=window[0][0],
                        end_line=window[-1][0],
                        text=text,
                        quote_line=quote_number,
                        quote=quote,
                        tokens=tuple(canonical_tokens(text)),
                        lines=tuple(window),
                    )
                )

    if not chunks:
        raise KnowledgeError(f"No non-empty policy sections found in {base}")
    return chunks
