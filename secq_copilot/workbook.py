"""Fill .xlsx/.xlsm and .csv questionnaires without disturbing the original layout."""

from __future__ import annotations

import csv
import re
from copy import copy
from dataclasses import asdict, replace
from itertools import islice
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from openpyxl import load_workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

from .answering import answer_question
from .model import AnswerResult
from .retrieval import SearchIndex

NEW_HEADERS = ("Proposed Answer", "Exact Source Citation", "Confidence / Status")
SUPPORTED_SUFFIXES = {".xlsx", ".xlsm", ".csv"}

HEADER_SCAN_ROWS = 50
QUESTION_HEADER_LABELS = frozenset(
    {
        "question",
        "questions",
        "question text",
        "question id",
        "requirement",
        "requirements",
        "control",
        "control specification",
        "q#",
        "q #",
    }
)
ANSWER_HEADER_LABELS = frozenset(
    {
        "answer",
        "answer (yes/no/n/a)",
        "answer (yes/no)",
        "current answer",
        "response",
        "proposed response",
    }
)
# Only clear these placeholders; never overwrite a human's existing answer.
PLACEHOLDER_ANSWERS = frozenset(
    {"", "pending", "tbd", "to be determined", "n/a", "na", "needs review", "-"}
)
SECTION_ROW_RE = re.compile(r"^(?:section|part|category|module)\b", re.IGNORECASE)


class QuestionnaireError(ValueError):
    """Raised for unusable questionnaire inputs."""


NON_QUESTION_HEADER_TERMS = frozenset(
    {"count", "total", "number", "id", "template", "example", "score", "type"}
)


def _label(value) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().lower())


def _is_question_header(value) -> bool:
    label = _label(value)
    if label in QUESTION_HEADER_LABELS:
        return True
    tokens = re.sub(r"[^a-z0-9]+", " ", label).split()
    return (
        "question" in tokens
        and not (set(tokens) & NON_QUESTION_HEADER_TERMS)
        and "id" not in tokens
    )


def _is_answer_header(value) -> bool:
    return _label(value) in ANSWER_HEADER_LABELS


def _find_header(rows, limit: int = HEADER_SCAN_ROWS) -> Optional[Tuple[int, int]]:
    for row_number, row in enumerate(islice(rows, limit), start=1):
        for column_number, value in enumerate(row, start=1):
            if _is_question_header(value):
                return row_number, column_number
    return None


def _find_answer_column(row) -> Optional[int]:
    for column_number, value in enumerate(row, start=1):
        if _is_answer_header(value):
            return column_number
    return None


def _is_placeholder(value) -> bool:
    return _label(value) in PLACEHOLDER_ANSWERS


def _is_section_row(question: str) -> bool:
    stripped = str(question).strip()
    return bool(SECTION_ROW_RE.match(stripped)) or stripped.isupper() and len(stripped) > 8


def _style_like(source_cell, target_cell) -> None:
    target_cell.font = copy(source_cell.font)
    target_cell.fill = copy(source_cell.fill)
    target_cell.border = copy(source_cell.border)
    target_cell.number_format = source_cell.number_format
    target_cell.alignment = copy(source_cell.alignment)


def _fill_answer_cell(cell, result: AnswerResult) -> None:
    """Conservatively write Yes/No/Partial only over placeholder values (.xlsx)."""
    if result.answer_value and cell is not None and _is_placeholder(cell.value):
        cell.value = result.answer_value


def _fill_answer_row(row: List[str], column: int, result: AnswerResult) -> None:
    """Conservative answer-column write for CSV rows (plain strings)."""
    position = column - 1
    if result.answer_value and position < len(row) and _is_placeholder(row[position]):
        row[position] = result.answer_value


def fill_workbook(
    input_path, index: SearchIndex, output_path=None, sheet: str | None = None
) -> Tuple[Path, List[AnswerResult]]:
    """Load a workbook, add three answer columns, and save to *output_path*."""
    source = Path(input_path)
    suffix = source.suffix.lower()
    if suffix == ".xls":
        raise QuestionnaireError(
            "'.xls' is not supported. Convert it to .xlsx first "
            "(Excel/LibreOffice: File > Save As > Excel Workbook) and rerun."
        )
    if suffix not in {".xlsx", ".xlsm"}:
        raise QuestionnaireError(f"Expected an .xlsx/.xlsm questionnaire, got {suffix}")
    if not source.is_file():
        raise QuestionnaireError(f"Questionnaire not found: {source}")
    destination = Path(output_path) if output_path else source.with_name(
        f"{source.stem}_answered{suffix}"
    )
    workbook = load_workbook(source, keep_vba=(suffix == ".xlsm"))
    if sheet is not None and sheet not in workbook.sheetnames:
        raise QuestionnaireError(f"Sheet {sheet!r} not found in {source}")
    targets = [sheet] if sheet else workbook.sheetnames
    results: List[AnswerResult] = []

    for name in targets:
        worksheet = workbook[name]
        rows = (
            [cell.value for cell in row]
            for row in worksheet.iter_rows(
                min_row=1, max_row=min(HEADER_SCAN_ROWS, worksheet.max_row)
            )
        )
        header = _find_header(rows)
        if header is None:
            continue
        header_row, question_column = header
        header_values = [worksheet.cell(row=header_row, column=c).value for c in range(1, worksheet.max_column + 1)]
        answer_column = _find_answer_column(header_values)
        first_new_column = worksheet.max_column + 1
        template = worksheet.cell(row=header_row, column=question_column)
        for offset, title in enumerate(NEW_HEADERS):
            cell = worksheet.cell(row=header_row, column=first_new_column + offset, value=title)
            _style_like(template, cell)
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        for column_offset, width in enumerate((52, 88, 24)):
            letter = get_column_letter(first_new_column + column_offset)
            current = worksheet.column_dimensions[letter].width
            worksheet.column_dimensions[letter].width = max(current or 0, width)

        for row_number in range(header_row + 1, worksheet.max_row + 1):
            question_cell = worksheet.cell(row=row_number, column=question_column)
            question = question_cell.value
            if question is None or not str(question).strip():
                continue
            if _is_section_row(str(question)):
                continue
            result = replace(
                answer_question(str(question).strip(), index),
                sheet=name,
                row=row_number,
            )
            results.append(result)
            for offset, value in enumerate(
                (result.answer, result.citation, result.status)
            ):
                cell = worksheet.cell(
                    row=row_number, column=first_new_column + offset, value=value
                )
                cell.alignment = Alignment(vertical="top", wrap_text=True)
            if answer_column:
                _fill_answer_cell(
                    worksheet.cell(row=row_number, column=answer_column), result
                )

    if not results:
        raise QuestionnaireError(
            f"No question rows found in {source} "
            f"(accepted headers: {', '.join(sorted(QUESTION_HEADER_LABELS))}; "
            f"scanned the first {HEADER_SCAN_ROWS} rows of {targets})"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(destination)
    workbook.close()
    return destination, results


def fill_csv(input_path, index: SearchIndex, output_path=None) -> Tuple[Path, List[AnswerResult]]:
    source = Path(input_path)
    if source.suffix.lower() != ".csv":
        raise QuestionnaireError(f"Expected a .csv questionnaire, got {source.suffix}")
    destination = Path(output_path) if output_path else source.with_name(
        f"{source.stem}_answered.csv"
    )
    with source.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.reader(handle))
    header = _find_header(rows)
    if header is None:
        raise QuestionnaireError(f"No question header found in {source}")
    header_row, question_column = header
    answer_column = _find_answer_column(rows[header_row - 1])
    rows[header_row - 1].extend(NEW_HEADERS)
    results: List[AnswerResult] = []
    for position in range(header_row, len(rows)):
        row = rows[position]
        question = row[question_column - 1] if len(row) >= question_column else ""
        if not str(question).strip() or _is_section_row(str(question)):
            continue
        result = replace(answer_question(str(question).strip(), index), row=position + 1)
        results.append(result)
        row.extend((result.answer, result.citation, result.status))
        if answer_column:
            _fill_answer_row(row, answer_column, result)
    if not results:
        raise QuestionnaireError(f"No question rows found in {source}")
    # Blank/section rows must be padded so every CSV row has the same width.
    width = max(len(row) for row in rows)
    for row in rows:
        row.extend([""] * (width - len(row)))
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows(rows)
    return destination, results


def fill_questionnaire(
    input_path, index: SearchIndex, output_path=None, sheet: str | None = None
) -> Tuple[Path, List[AnswerResult]]:
    suffix = Path(input_path).suffix.lower()
    if suffix in {".xlsx", ".xlsm"}:
        return fill_workbook(input_path, index, output_path, sheet)
    if suffix == ".csv":
        if sheet is not None:
            raise QuestionnaireError("--sheet is only valid for .xlsx/.xlsm questionnaires")
        return fill_csv(input_path, index, output_path)
    if suffix == ".xls":
        raise QuestionnaireError(
            "'.xls' is not supported. Convert it to .xlsx first "
            "(Excel/LibreOffice: File > Save As > Excel Workbook) and rerun."
        )
    raise QuestionnaireError(f"Unsupported questionnaire format: {suffix}")


def report_json(results: Sequence[AnswerResult]) -> str:
    import json

    return json.dumps([asdict(result) for result in results], indent=2, ensure_ascii=False)
