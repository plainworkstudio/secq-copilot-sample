"""Answer synthesis: verbatim source lines only, with a strict evidence gate.

Audit TASK-005 fixes:
* The proposed answer is an exact, single source line.  Its citation points at
  that same line, so the reviewer sees precisely the text the answer came from.
* Negative policy statements are surfaced as ``ANSWERED (negative)`` with a
  review flag rather than being conflated with an affirmative ``ANSWERED``.
* Multi-clause questions can carry several citations; uncovered clauses produce
  ``PARTIAL`` with an explicit review flag.
"""

from __future__ import annotations

import re
from typing import List, Sequence, Tuple

from .model import (
    ANSWERED,
    ANSWERED_NEGATIVE,
    INSUFFICIENT_EVIDENCE,
    PARTIAL,
    AnswerResult,
    Chunk,
)
from .retrieval import SearchIndex, best_evidence, canonical_tokens

NO_EVIDENCE_ANSWER = (
    "INSUFFICIENT EVIDENCE - no matching policy excerpt in the supplied knowledge base. "
    "Verify manually before responding."
)

# Split only on true new clauses, not on noun lists such as "remote and
# privileged access".
CLAUSE_SPLIT_RE = re.compile(
    r"\s*;\s*|\s+and\s+(?=(?:is|are|was|were|do|does|did|will|can|must|should|"
    r"has|have|perform|conduct|review|rotate|maintain|store|transmit|encrypt|"
    r"enforce|allow)\b)",
    re.IGNORECASE,
)
NEGATION_RE = re.compile(
    r"\b(?:not|never|cannot|can't|doesn't|don't|isn't|aren't|won't|without|"
    r"prohibited|forbidden|denied|disallowed|fails?|lack|lacks|lacked)\b|"
    r"\bno\s+(?!later\b|less\b|more\b|fewer\b|longer\b)\w+",
    re.IGNORECASE,
)


def _is_negative(text: str) -> bool:
    return bool(NEGATION_RE.search(text))


def _answer_line(chunk: Chunk, question: str, index: SearchIndex) -> Tuple[int, str]:
    """Pick the single verbatim policy line most relevant to *question*."""
    if not chunk.lines:
        return chunk.quote_line, chunk.quote
    query = tuple(dict.fromkeys(canonical_tokens(question)))
    best_key = None
    chosen = (chunk.quote_line, chunk.quote)
    for number, text in chunk.lines:
        line_tokens = set(canonical_tokens(text))
        matched = [token for token in query if token in line_tokens]
        key = (len(matched), sum(index._weight(token) for token in matched), -number)
        if best_key is None or key > best_key:
            best_key = key
            chosen = (number, text)
    return chosen


def _status_for(parts: Sequence[Tuple[int, str]], complete: bool) -> Tuple[str, str]:
    negative = any(_is_negative(text) for _, text in parts)
    if not complete:
        return (
            PARTIAL,
            "PARTIAL EVIDENCE - not every question clause is supported by the policy pack.",
        )
    if negative:
        return (
            ANSWERED_NEGATIVE,
            "NEGATIVE POLICY STATEMENT - confirm polarity before answering the questionnaire.",
        )
    return ANSWERED, ""


def _answer_value(status: str) -> str:
    return {
        ANSWERED: "Yes",
        ANSWERED_NEGATIVE: "No",
        PARTIAL: "Partial",
    }.get(status, "")


def answer_question(question: str, index: SearchIndex) -> AnswerResult:
    clauses = [part.strip() for part in CLAUSE_SPLIT_RE.split(question) if part.strip()]
    if len(clauses) < 2:
        clauses = [question]

    parts: List[Tuple[object, int, str]] = []  # (ranked chunk, line number, line text)
    for clause in clauses:
        ranked = best_evidence(index, clause)
        if ranked is None:
            continue
        number, text = _answer_line(ranked.chunk, clause, index)
        parts.append((ranked, number, text))

    if not parts:
        top = index.rank(question)
        best = top[0] if top else None
        return AnswerResult(
            question=question,
            answer=NO_EVIDENCE_ANSWER,
            citation="",
            status=INSUFFICIENT_EVIDENCE,
            score=best.score if best else 0.0,
            coverage=best.coverage if best else 0.0,
        )

    primary = parts[0][0]
    complete = len(parts) == len(clauses)
    status, flag = _status_for(
        [(number, text) for _, number, text in parts], complete
    )
    citations = tuple(
        ranked.chunk.citation_for(number, text) for ranked, number, text in parts
    )
    chunk = primary.chunk
    return AnswerResult(
        question=question,
        answer=" | ".join(text for _, _, text in parts),
        citation=citations[0],
        status=status,
        score=primary.score,
        coverage=primary.coverage,
        evidence_file=chunk.source_file,
        evidence_heading=chunk.heading,
        evidence_line=parts[0][1],
        citations=citations,
        evidence_lines=tuple(number for _, number, _ in parts),
        review_flag=flag,
        answer_value=_answer_value(status),
    )


def answer_questions(questions: Sequence[str], index: SearchIndex) -> list:
    return [answer_question(question, index) for question in questions]
