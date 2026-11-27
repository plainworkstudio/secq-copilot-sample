"""Deterministic local scoring (specificity-weighted BM25-style + coverage gate).

No embeddings, no model downloads, no third-party ML dependencies, no network.

Design notes (audit TASK-005):
* Query tokens are ranked by *document frequency within the supplied corpus*,
  not by absolute corpus size.  The two rarest query tokens are treated as the
  question's "topic tokens" and must be present in a chunk before it can carry
  evidence.  This is what stops "encrypted in transit" from being answered by
  the "Encryption at Rest" chunk.
* The confidence score is a weighted coverage percentage in [0, 100].  Token
  weights are 1/(df+1), which contains no corpus-size term, so adding unrelated
  policy files cannot flip a verdict for an identically matching question.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from .model import Chunk

TOKEN_RE = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)*")

# Generic question scaffolding must not dilute coverage (audit §3b).
STOPWORDS = frozenset(
    """
    a an and any are as at be been being by can could did do does doing for from
    has have having how i if in into is it its may might must of on or our should
    that the their them then there these they this those to under we were what
    when where which who why will with would you your please provide provider
    company organisation organization providers currently yes no na n/a all also not nor
    never without into onto over via per among upon about before after during
    use uses using used require requires required provide provides provided
    have has had get gets got make makes made do does did done perform performs
    performed conduct conducts conducted hold holds held exist exists existing
    """.split()
)

# Conservative, explicit equivalences only.  They never invent evidence; they
# merely let the lexical matcher recognise vocabulary already present in text.
ALIASES = {
    "mfa": "multifactor",
    "2fa": "multifactor",
    "multi-factor": "multifactor",
    "two-factor": "multifactor",
    "twofactor": "multifactor",
    "multifactor": "multifactor",
    "ssl": "tls",
    "encrypted": "encrypt",
    "encrypt": "encrypt",
    "encrypts": "encrypt",
    "encrypting": "encrypt",
    "encryption": "encrypt",
    "pen": "pentest",
    "penetration": "pentest",
    "pentests": "pentest",
    "vendors": "vendor",
    "third-party": "thirdparty",
    "thirdparty": "thirdparty",
}

# Light stemming: inflectional variants of the vocabulary used by real policies.
# Kept explicit so behaviour stays deterministic and auditable.
STEMS = {
    "reviewed": "review", "reviews": "review", "reviewing": "review",
    "retained": "retain", "retaining": "retain", "retention": "retain",
    "rotated": "rotate", "rotating": "rotate", "rotation": "rotate",
    "authenticated": "authenticate", "authenticating": "authenticate",
    "authentication": "authenticate",
    "protected": "protect", "protects": "protect", "protecting": "protect",
    "protection": "protect",
    "tested": "test", "testing": "test", "tests": "test",
    "scans": "scan", "scanning": "scan", "scanned": "scan",
    "backups": "backup", "keys": "key",
    "privileges": "privilege", "privileged": "privilege",
    "administrative": "administrator", "administrators": "administrator",
    "consoles": "console", "certificates": "certificate",
    "logs": "log", "logging": "log", "incidents": "incident",
    "employees": "employee", "policies": "policy", "controls": "control",
    "audits": "audit", "certified": "certification",
    "granted": "grant", "grants": "grant",
    "maintains": "maintain", "maintained": "maintain",
    "triaged": "triage", "notified": "notify",
    "restricted": "restrict", "restrictions": "restrict",
    "enforced": "enforce", "enforces": "enforce",
    "months": "month", "years": "year", "days": "day", "hours": "hour",
    "contractors": "contractor", "standards": "standard",
    "services": "service", "transmitted": "transmit",
    "transmission": "transmit", "stored": "store", "storage": "store",
    "checks": "check", "checked": "check",
}

K1 = 1.5
B = 0.75
HEADING_BOOST = 2.0
MIN_SCORE = 45.0          # now a corpus-size-independent weighted coverage %
MIN_COVERAGE = 0.6
MIN_MATCHED_TERMS = 1     # short rows such as "MFA?" must be answerable
TOPIC_TERMS = 2
UNKNOWN_WEIGHT = 0.2


def _stem(token: str) -> str:
    if token in STEMS:
        return STEMS[token]
    # Small, guarded plural rule for otherwise unseen words ("backups", "days").
    if len(token) > 4 and token.endswith("s") and not token.endswith(
        ("ss", "us", "is")
    ):
        return token[:-1]
    return token


def raw_tokens(text: str) -> List[str]:
    return [
        token
        for token in TOKEN_RE.findall(str(text).lower())
        if token not in STOPWORDS and len(token) > 1
    ]


def canonical_tokens(text: str) -> Tuple[str, ...]:
    """Aliased, lightly stemmed tokens; hyphenated compounds also yield parts."""
    result: List[str] = []
    for raw in raw_tokens(text):
        token = _stem(ALIASES.get(raw, raw))
        if token not in result:
            result.append(token)
        if "-" in token and token not in ALIASES:
            for part in token.split("-"):
                if part and part not in STOPWORDS and len(part) > 1:
                    part = ALIASES.get(part, part)
                    part = _stem(part)
                    if part not in result:
                        result.append(part)
    return tuple(result)


@dataclass(frozen=True)
class RankedChunk:
    chunk: Chunk
    score: float
    coverage: float
    matched: Tuple[str, ...]
    topic_matched: Tuple[str, ...] = ()
    required_topics: int = 1
    body_matched: Tuple[str, ...] = ()

    @property
    def has_evidence(self) -> bool:
        return (
            self.score >= MIN_SCORE
            and self.coverage >= MIN_COVERAGE
            and len(self.matched) >= MIN_MATCHED_TERMS
            and len(self.topic_matched) >= self.required_topics
        )


class SearchIndex:
    """Immutable-in-practice specificity-weighted index over policy chunks."""

    def __init__(self, chunks: Sequence[Chunk]):
        self.chunks = tuple(chunks)
        self.tfs: List[Counter] = [Counter(chunk.tokens) for chunk in self.chunks]
        self.heading_tfs: List[Counter] = [
            Counter(canonical_tokens(chunk.heading)) for chunk in self.chunks
        ]
        self.lengths = [max(1, sum(tf.values())) for tf in self.tfs]
        self.avg_length = sum(self.lengths) / len(self.lengths) if self.lengths else 1.0
        self.body_sets = [set(tf) for tf in self.tfs]
        self.all_sets = [
            body | set(heading) for body, heading in zip(self.body_sets, self.heading_tfs)
        ]
        total = len(self.chunks)
        self.df: Dict[str, int] = Counter()
        for tokens in self.all_sets:
            for token in tokens:
                self.df[token] += 1
        # No corpus-size term: identical query-token dfs give identical weights.
        self.weights: Dict[str, float] = {
            token: 1.0 / (freq + 1) for token, freq in self.df.items()
        }

    def _topics(self, query: Sequence[str]) -> Tuple[str, ...]:
        known = [token for token in query if self.df.get(token, 0) > 0]
        ranked = sorted(known, key=lambda token: (self.df[token], query.index(token)))
        return tuple(ranked[:TOPIC_TERMS])

    def _weight(self, token: str) -> float:
        return self.weights.get(token, UNKNOWN_WEIGHT)

    def rank(self, question: str) -> List[RankedChunk]:
        query = tuple(dict.fromkeys(canonical_tokens(question)))
        if not query:
            return []
        topics = self._topics(query)
        required = len(topics) if topics else 1
        total_weight = sum(self._weight(token) for token in query)
        results: List[RankedChunk] = []
        for position, chunk in enumerate(self.chunks):
            all_tokens = self.all_sets[position]
            body = self.body_sets[position]
            heading = set(self.heading_tfs[position])
            matched = tuple(token for token in query if token in all_tokens)
            if not matched:
                continue
            body_matched = tuple(token for token in matched if token in body)
            heading_matched = tuple(token for token in matched if token in heading)
            topic_matched = tuple(token for token in topics if token in all_tokens)
            matched_weight = sum(self._weight(token) for token in matched)
            base = 100.0 * matched_weight / total_weight if total_weight else 0.0
            bonus = min(4.0, 2.0 * len(body_matched) / len(query)) + min(
                3.0, 1.5 * len(heading_matched) / len(query)
            )
            results.append(
                RankedChunk(
                    chunk=chunk,
                    score=round(min(100.0, base + bonus), 4),
                    coverage=round(len(matched) / len(query), 4),
                    matched=matched,
                    topic_matched=topic_matched,
                    required_topics=required,
                    body_matched=body_matched,
                )
            )
        results.sort(
            key=lambda item: (
                -len(item.topic_matched),
                -item.score,
                -item.coverage,
                -len(item.body_matched),
                item.chunk.source_file,
                item.chunk.start_line,
                item.chunk.heading,
            )
        )
        return results


def build_index(chunks: Sequence[Chunk]) -> SearchIndex:
    if not chunks:
        raise ValueError("Cannot build an index from an empty knowledge base")
    return SearchIndex(chunks)


def best_evidence(index: SearchIndex, question: str):
    """Return the first ranking entry that clears the evidence gate, or None."""
    for ranked in index.rank(question):
        if ranked.has_evidence:
            return ranked
    return None
