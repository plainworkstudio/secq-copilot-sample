"""Offline Security Questionnaire Copilot.

Deterministic, offline-first tooling for filling security questionnaires from a
local policy knowledge base. No network calls, no external APIs, no telemetry.
"""

from .model import Chunk, AnswerResult, ANSWERED, INSUFFICIENT_EVIDENCE

__all__ = [
    "Chunk",
    "AnswerResult",
    "ANSWERED",
    "INSUFFICIENT_EVIDENCE",
]
__version__ = "0.1.0"
