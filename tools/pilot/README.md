# Writing-workflow pilot measurement kit

This kit helps test whether a writing workflow creates **customer-visible value** before investing in a larger product. It uses only Python's standard library, processes data locally, stores no draft text, and makes no network calls.

It is an internal measurement tool, not a quality oracle or a substitute for customer research. It summarizes observed outcomes; it does not prove causality, willingness to pay, or company value.

## Quick start

Copy `template.csv` to a local, access-controlled location and fill **two rows per matched pair**: one `baseline`, one `workflow`.

```bash
python tools/pilot_metrics.py /path/to/pilot.csv
python tools/pilot_metrics.py /path/to/pilot.csv --quality-threshold 4 --output /path/to/pilot-report.md
python tools/tests/test_pilot_metrics.py
```

Do not commit real pilot data or reports. The repository intentionally does not contain customer records.

## CSV schema

| Column | Meaning | Validation |
|---|---|---|
| `pair_id` | Pseudonymous matched participant/task-family pair | 1–128 ASCII letters, digits, `.`, `_`, `:`, `-`; do not use names or emails |
| `condition` | `baseline` or `workflow` | Exactly one row for each condition per pair |
| `minutes` | Active user time from task start to submitted draft | Number greater than zero; use the same timing rule in both conditions |
| `accepted` | Whether the customer actually accepted the output in their workflow | `0` or `1`; not a model judge's preference |
| `revisions` | Number of revision rounds before acceptance or stopping | Whole number, zero or greater |
| `factual_errors` | Unsupported or incorrect claims found against supplied material | Whole number, zero or greater; use a pre-agreed definition |
| `quality_score` | Target-reader quality rating | 1–5 using a fixed rubric; rate anonymized outputs blind to condition where possible |

The schema intentionally has no text, prompt, customer name, email, or account identifier field. Don't add them. Keep the filled CSV outside Git and protect it under the customer's data policy.

## Recommended pilot design

1. Agree on one frequent, costly task and the success thresholds with the customer **before** the pilot. Do not choose a favorable threshold after looking at results.
2. Compare the existing process (`baseline`) with the proposed process (`workflow`). Change only the workflow component under test; keep model/version, source material, output constraints, and review rubric as comparable as possible.
3. Use matched, comparable tasks for each participant. Avoid giving the exact same prompt twice to the same person; familiarity and order create bias. Randomize or counterbalance condition order.
4. Blind target readers to condition when rating quality. Define what counts as acceptance, revision, and factual error in advance.
5. Collect only the operational measures needed. Use random pair IDs, not reversible identifiers. Obtain appropriate consent and follow customer retention/deletion rules.
6. Review both aggregate metrics and individual failure modes with the customer. A positive average must not conceal severe factual errors or a subgroup harmed by the workflow.

## What the report means

The report compares arm-level averages/rates and paired differences. Its “accepted, error-free, threshold-quality outputs/hour” is defined as outputs that were accepted, had zero counted factual errors, and met the selected reader-score threshold, divided by total active minutes.

The bootstrap interval resamples matched pairs, not individual rows. It is **descriptive and exploratory**, especially with small samples. Pairing alone does not fix selection bias, unblinded grading, order effects, inconsistent conditions, or dependence between participants. No pass/fail rule is built in; set a customer-specific decision rule before collecting data.

The throughput ratio is a pilot metric, not an automatic revenue multiplier. Customer willingness to pay, implementation/support cost, gross margin, retention, and acquisition cost must be measured separately before making commercial claims.
