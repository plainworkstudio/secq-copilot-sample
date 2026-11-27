"""Generate the bundled SYNTHETIC questionnaire and policy fixtures.

Lives inside the installable package so ``secq-copilot fixtures`` works after
``pip install``.  Only openpyxl is used; generation is deterministic and offline.
"""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

CAIQ_QUESTIONS = [
    ("AC-02", "Does the provider require multi-factor authentication for all remote and privileged access?"),
    ("DS-03", "Is customer data encrypted at rest using AES-256 or equivalent?"),
    ("IR-01", "Does the provider maintain a documented incident response plan that is reviewed annually?"),
    ("TP-01", "Are security reviews completed for vendors before they receive access to production systems?"),
    ("AC-04", "Does the provider hold a current SOC 2 Type II attestation?"),
    ("IS-01", "Does the provider comply with ISO 27001 certification requirements?"),
]

VENDOR_QUESTIONS = [
    "Does the organization require MFA for privileged access?",
    "Is customer data encrypted at rest with AES-256?",
    "Does the organization maintain a documented incident response plan?",
    "Do all employees undergo annual background checks?",
    "Are vendors reviewed before they are granted access to production?",
]

POLICY_FILES = {
    "access-control.md": """# Access Control

## Multi-Factor Authentication

All remote and privileged access MUST require multi-factor authentication (MFA).
MFA is enforced for VPN, administrative consoles, and cloud provider accounts.

## Least Privilege

Access is granted on a least-privilege basis and reviewed quarterly.
Administrative privileges are separated from standard user accounts.
""",
    "encryption.md": """# Data Protection

## Encryption at Rest

Customer data is encrypted at rest with AES-256 using managed key management services.
Encryption keys are rotated annually and access to keys is restricted to the security team.

## Encryption in Transit

All external traffic is protected with TLS 1.2 or later.
Internal service-to-service traffic is authenticated with short-lived certificates.
""",
    "incident-response.md": """# Incident Response

## Response Plan

The organization maintains a documented incident response plan that is reviewed and tested annually.
Security incidents are triaged within one hour of detection and escalated to the incident commander.

## Breach Notification

Customers are notified of confirmed security incidents without undue delay and no later than 72 hours after confirmation.
""",
    "vendor-management.md": """# Third-Party Risk

## Vendor Due Diligence

Security reviews are completed for all new vendors before access to production systems is granted.
High-risk vendors are reassessed every twelve months.

## Data Sharing

Customer data is never sold to third parties.
Processors are contractually required to protect confidential information.
""",
}

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
TITLE_FILL = PatternFill("solid", fgColor="D9E2F3")
HEADER_FONT = Font(bold=True, color="FFFFFF")
THIN = Side(style="thin", color="B4C6E7")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _title(worksheet, text, last_column):
    worksheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=last_column)
    cell = worksheet.cell(row=1, column=1, value=text)
    cell.font = Font(bold=True, size=13, color="1F3864")
    cell.fill = TITLE_FILL
    cell.alignment = Alignment(horizontal="center", vertical="center")
    worksheet.row_dimensions[1].height = 26


def _headers(worksheet, row, labels):
    for column, label in enumerate(labels, start=1):
        cell = worksheet.cell(row=row, column=column, value=label)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.border = BORDER
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    worksheet.row_dimensions[row].height = 30


def build_caiq() -> Workbook:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "CAIQ"
    _title(sheet, "CAIQ-style Security Questionnaire (SYNTHETIC SAMPLE)", 5)
    _headers(sheet, 2, ["Control ID", "Question", "Answer (Yes/No/N/A)", "Notes", "Evidence Link"])
    for row_number, (control_id, question) in enumerate(CAIQ_QUESTIONS, start=3):
        values = [control_id, question, "Pending", "Manual review required", ""]
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row=row_number, column=column, value=value)
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        sheet.row_dimensions[row_number].height = 42
    for column, width in enumerate((14, 78, 22, 28, 24), start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.freeze_panes = "A3"
    sheet.auto_filter.ref = "A2:E8"

    metadata = workbook.create_sheet("Metadata")
    _title(metadata, "Workbook metadata (SYNTHETIC SAMPLE)", 2)
    _headers(metadata, 3, ["Field", "Value"])
    rows = [
        ("Template", "CAIQ-style"),
        ("Question count", "=COUNTA(CAIQ!B3:B8)"),
        ("Generated by", "secq_copilot.generate_fixtures"),
        ("Classification", "Public sample - no real customer data"),
    ]
    for row_number, (field, value) in enumerate(rows, start=4):
        metadata.cell(row=row_number, column=1, value=field).font = Font(bold=True)
        metadata.cell(row=row_number, column=2, value=value)
    metadata.merge_cells("A9:B9")
    metadata["A9"] = "Formulas, merges and styles must survive the copilot round-trip."
    metadata.column_dimensions["A"].width = 24
    metadata.column_dimensions["B"].width = 58
    return workbook


def build_vendor() -> Workbook:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Vendor Security Review"
    _title(sheet, "Vendor Security Review (SYNTHETIC SAMPLE)", 4)
    _headers(sheet, 2, ["No.", "Question", "Current Answer", "Owner"])
    for row_number, question in enumerate(VENDOR_QUESTIONS, start=3):
        values = [row_number - 2, question, "TBD", "Security team"]
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row=row_number, column=column, value=value)
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        sheet.row_dimensions[row_number].height = 38
    footer_row = len(VENDOR_QUESTIONS) + 3
    sheet.merge_cells(start_row=footer_row, start_column=1, end_row=footer_row, end_column=4)
    note = sheet.cell(row=footer_row, column=1, value="Internal use only - synthetic sample, no real vendor data.")
    note.font = Font(italic=True, color="595959")
    for column, width in enumerate((8, 84, 20, 20), start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.freeze_panes = "A3"
    return workbook


def generate(out_dir) -> list:
    """Write a complete synthetic demo pack (workbooks, CSV and policies)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for filename, workbook in (
        ("caiq_style_questionnaire.xlsx", build_caiq()),
        ("vendor_questionnaire.xlsx", build_vendor()),
    ):
        path = out / filename
        workbook.save(path)
        paths.append(path)
    csv_path = out / "vendor_questionnaire.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["No.", "Question", "Current Answer"])
        for number, question in enumerate(VENDOR_QUESTIONS, start=1):
            writer.writerow([number, question, "TBD"])
    paths.append(csv_path)
    policy_dir = out / "policies"
    policy_dir.mkdir(parents=True, exist_ok=True)
    for filename, text in POLICY_FILES.items():
        path = policy_dir / filename
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    return paths
