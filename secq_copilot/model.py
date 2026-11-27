"""Immutable data structures shared by the retrieval and rendering layers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

ANSWERED = "ANSWERED"
ANSWERED_NEGATIVE = "ANSWERED (negative)"
PARTIAL = "PARTIAL"
INSUFFICIENT_EVIDENCE = "INSUFFICIENT EVIDENCE"


@dataclass(frozen=True)
class Chunk:
    """A verbatim excerpt of a local policy file, with traceable coordinates."""

    source_file: str
    source_path: str
    heading: str
    start_line: int
    end_line: int
    text: str
    quote_line: int
    quote: str
    tokens: Tuple[str, ...]
    lines: Tuple[Tuple[int, str], ...] = ()

    def citation(self) -> str:
        """Return an exact, human-verifiable citation: file#heading (line/quote)."""
        return self.citation_for(self.quote_line, self.quote)

    def citation_for(self, line_number: int, line_text: str) -> str:
        """Cite the *exact* source line an answer excerpt was taken from.

        The quote is kept verbatim (no quote-character escaping) so that a
        reviewer can search for it byte-for-byte in the policy file.
        """
        return f'{self.source_file}#{self.heading} (line {line_number}: "{line_text.strip()}")'


@dataclass(frozen=True)
class AnswerResult:
    """One proposed answer plus its evidence status and provenance.

    ``citation``/``evidence_line`` remain the primary citation for backward
    compatibility; ``citations``/``evidence_lines`` carry every cited line for
    multi-part questions.
    """

    question: str
    answer: str
    citation: str
    status: str
    score: float = 0.0
    coverage: float = 0.0
    evidence_file: str = ""
    evidence_heading: str = ""
    evidence_line: int = 0
    sheet: str = ""
    row: int = 0
    citations: Tuple[str, ...] = ()
    evidence_lines: Tuple[int, ...] = ()
    review_flag: str = ""
    answer_value: str = ""
