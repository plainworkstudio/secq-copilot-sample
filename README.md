# Security Questionnaire Copilot — 6-question free sample

An offline demo: fill a security questionnaire from your own policy files, with a
verbatim source citation for every answer. No API keys, no accounts, no network
calls. Built for security, procurement and sales-engineering teams who are tired
of copy-pasting the same answers into vendor portals.

This free sample contains **six synthetic questions** and a small sample policy
pack so you can see the format. It is not a substitute for your own policies and
it does not make compliance claims for you.

## The 6 sample questions

| # | Question |
| --- | --- |
| 1 | Does the provider require multi-factor authentication for all remote and privileged access? |
| 2 | Is customer data encrypted at rest using AES-256 or equivalent? |
| 3 | Does the provider maintain a documented incident response plan that is reviewed annually? |
| 4 | Are security reviews completed for vendors before they receive access to production systems? |
| 5 | Does the provider hold a current SOC 2 Type II attestation? |
| 6 | Does the provider comply with ISO 27001 certification requirements? |

Questions 5 and 6 are deliberately unsupported by the sample policy pack. The
tool marks both `INSUFFICIENT EVIDENCE` rather than guessing.

## Run it locally

Requires Python 3.9+ and `openpyxl`.

```bash
python3 -m pip install openpyxl
python3 -m secq_copilot answer \
  --policy fixtures/policies \
  --input fixtures/caiq_style_questionnaire.xlsx \
  --output answered.xlsx
```

Works with `.xlsx`, `.xlsm` and `.csv`. Existing sheets, styles, merged cells and formulas
are preserved; three columns are appended: `Proposed Answer`,
`Exact Source Citation`, `Confidence / Status`. The existing Yes/No answer
column is filled conservatively (`Yes` / `No` / `Partial`); unsupported rows
keep their original `Pending` value.

## Example output

| Question | Proposed Answer | Exact Source Citation | Confidence / Status |
| --- | --- | --- | --- |
| 1 | All remote and privileged access MUST require multi-factor authentication (MFA). | `access-control.md#Access Control > Multi-Factor Authentication (line 5: "All remote and privileged access MUST require multi-factor authentication (MFA).")` | ANSWERED |
| 5 | INSUFFICIENT EVIDENCE - no matching policy excerpt in the supplied knowledge base. Verify manually before responding. | *(empty)* | INSUFFICIENT EVIDENCE |

The citation names the exact line the proposed answer was copied from, so a
reviewer can verify it in the policy file. "Is data encrypted in transit?" is
answered from `Encryption in Transit`, not `Encryption at Rest`.

## What it does not do

- It does not invent certifications, audit results or compliance claims.
- It does not phone home, upload your policies or keep a copy of your data.
- It is not legal, audit or certification advice, and is not affiliated with the Cloud Security Alliance.

## Full toolkit

The full offline toolkit (sample pack, CLI, tests and documentation) is sold as a
downloadable toolkit by Plainwork Studio — see the product page at
<https://payhip.com/b/JtZrF>. **No purchase is required to use this sample.**
Questions: open an issue on `plainworkstudio/secq-copilot-sample` or
email `plainworkstudio.hq@gmail.com`.
