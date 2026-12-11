# Scientific integrity — first remediation after Codex audit

Base: `84e0acbbabd8d445773932f44550e1105d9f0b1c`. Audit: `4a5b11527838e732f3bf886939fb820bf047e096` (original evidence, separately published). Scope: S1–S4. No release number is changed in this PR. No real workspace has been used or modified.

## S1: Spearman

The two-sided test uses all labeled permutations of paired ranks through n=8, including ties; n=9–500 uses 4,999 Monte Carlo permutations with fixed seed 20261210 and (b+1)/(B+1), explicitly reported. For n>500 the inference is asymptotic. It assumes exchangeability under the null and independent pairs. Monte Carlo estimates have finite resolution and are not exact; borderline decisions require a larger independent calculation. Old results are not overwritten; re-evaluate small-n Spearman (and all historical analyses for which the p-value method was not documented). The former asymptotic regression for n=24 is replaced with an independent seeded permutation loop, not skipped. Pearson remains unchanged. Auto method selection/estimand (S5) is a separate task.

## S2: import and transport

CSV integer tokens are parsed without a float intermediary. Any unsafe JS-sized integral token, leading zero, explicit text selection or unsafe decimal integer token keeps the whole column textual. Ordinary integers with missing cells use nullable Int64. JSON values are decoded by the standard parser before per-column inference. Excel text identifiers are preserved, but no program can restore digits already lost in Excel's stored numeric cells; store long identifiers as text in the original workbook. Browser transport returns integers outside ±(2^53−1) as strings; editing source cells and previews displays their full available precision. A binary64 measurement is not arbitrary-precision decimal arithmetic.

## S3/S4: exact storage, report tables and row fingerprints

New snapshots use verified Parquet when pyarrow is present; otherwise the new explicitly tagged `json-table-v2` stores typed columns with Python's round-trip-safe numeric representation. Both paths verify the data and types after decoding before committing. Unsupported data types are rejected rather than silently coerced. Historical `json-table` and report format 1 remain readable, not repaired. New reports use format 2 with exact tabular values. Historical row IDs are retained; old row fingerprints are recomputed for matching new snapshots, with previously ambiguous rows kept conservative. API and raw data grid use full cell values; separately formatted summary statistics are still rounded for display. The independent evidence cases cover small float64, adjacent long IDs, API/CSV consistency and rank permutation. Original source files remain immutable.

**Downgrade warning:** versions before this PR do not understand the new JSON snapshot/report format. Use a verified backup or a separate pre-upgrade copy if reverting the program. Do not point older code at a workspace written by this build. No automatic workspace migration is performed. The future version manager must enforce the storage compatibility rule; the original local updater did not enforce it. The release candidate 2.10.5 adds a guarded launcher, verified pre-transition backups and a one-time bridge for the known legacy supervisor; see [RELEASE_2_10_5.md](RELEASE_2_10_5.md). The previous warning applies to installations that have not upgraded the launcher. No claim of safe direct execution of historical binaries is made.

## Review existing projects

1. Back up the full workspace; keep the original source files and all existing reports.
2. Run `python scripts/scientific_integrity_inventory.py <workspace>` locally. It lists legacy JSON snapshots and candidate datasets, not any patient data. It does not change the database. Metadata cannot reliably detect previously collapsed identifiers or measurements.
3. Compare original files against the current snapshot and identifier types; verify keys and duplicates; re-import into a separate dataset when needed.
4. Recalculate affected analyses in the corrected build, preserving the old results and linking the new findings. Review with the responsible statistician before citing any results.

## Outstanding gates

CI for Windows/Linux/macOS; Parquet tests in an environment with pyarrow; actual browser acceptance; independent statistical review of the new methods. W1/W6 server fixes, W2 dependency update, W3–W5, performance, version manager and actual GitHub permission configuration are separate tasks. The public server remains closed; real medical data are not authorized. No release or deployment is performed by this package.
