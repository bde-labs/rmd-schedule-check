# rmd-schedule-check

Catch wrong required minimum distribution (RMD) start dates, divisors, amounts and missed 10-year deadlines in made-up retirement-account files before anyone relies on them.

[![Checks](https://github.com/bde-labs/rmd-schedule-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/rmd-schedule-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/rmd-schedule-check rmd-schedule-check accounts.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/rmd-schedule-check
rmd-schedule-check accounts.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/rmd-schedule-check.git && cd rmd-schedule-check
python3 -B -m rmd_schedule_check samples/valid.json
python3 -B -m rmd_schedule_check samples/fail.json
bash check
```

Output of `python3 -B -m rmd_schedule_check samples/fail.json` (exit code 1, middle lines cut):

```text
samples/fail.json:late-first start info: applicable age 73; first distribution year 2026; required beginning date 2027-04-01
samples/fail.json:late-first:2027 amount error: late first-year RMD subtracted from next year's balance: stated prior-year-end balance 501132.08 is 520000.00 less 18867.92 paid by 2027-04-01; expected 520000.00
samples/fail.json:late-first summary: years=2 expected_rmd=39260.08 shortfall=0.00
samples/fail.json:gap-ten start info: applicable age 73; first distribution year 2024; required beginning date 2025-04-01
samples/fail.json:gap-ten:2026 divisor error: stated table joint, expected uniform (gap is not more than 10 years)
samples/fail.json:gap-ten summary: years=1 expected_rmd=32520.33 shortfall=0.00
samples/fail.json:wrong-uniform start info: applicable age 73; first distribution year 2024; required beginning date 2025-04-01
samples/fail.json:wrong-uniform:2026 divisor error: stated table uniform, expected joint
...
files: 1, accounts: 8, errors: 10, warnings: 1
```

An offline engineering demo that rechecks made-up retirement-account years against the federal required minimum distribution (RMD) rules: the start age and required beginning date (RBD), the divisor table, the amount, inherited-account deadlines and shortfalls. It reads JSON files and writes nothing.

**This is a demo on made-up data. It is not tax or financial advice.**
- Birth year 1959 is unsettled in the final rules, so the input must declare `assume_1959` (73 or 75).
- Joint and Last Survivor cells outside the embedded subset are not verified: the stated divisor is used and a `warning` is printed.
- Trusts, Roth designated accounts, QLACs, annuities and rollovers are out of scope, and so are spouse and eligible beneficiaries after the owner's death (a `warning` is printed).
- The excise figures ignore waivers and correction-window events the tool cannot see.

## Run it

```
python3 -B -m rmd_schedule_check [--json] FILE...
bash check
```

Each file is UTF-8 JSON, at most 200,000 bytes: `accounts`, each with `id`, `kind` (ira or plan), `owner_birth_date`, `assume_1959`, `five_percent_owner`, `retirement_year`, `owner_death_date`, `beneficiary` (`type` none, spouse, non_eligible or eligible; `birth_date`; `sole`) and `years` (`year`, `prior_year_end_balance`, `year_end_balance`, `distributions` of `date` and `amount`, `stated_rmd`, `stated_divisor`, `stated_table` uniform, joint or single). `tables.json` holds the Single Life and Uniform Lifetime tables from 26 CFR 1.401(a)(9)-9 and a joint subset. Output is one line per finding, `<file>:<id>[:<year>] <check-id> <severity>: <message>`, one `summary` line per account and a totals line. Exit 1 if any `error`, else 0; exit 2 with one `error:` line on stderr for invalid input.

## What it checks

- **start** (26 CFR 1.401(a)(9)-2, 1.408-8): applicable age by birth date; RBD is April 1 after the later of the applicable-age year and the retirement year (plans only, not 5-percent owners); the first-year RMD may be paid by the RBD, every later one by December 31.
- **divisor** (-5(c), -9): Uniform Lifetime, or Joint only when the sole beneficiary is a spouse more than 10 years younger (exactly 10 is Uniform), or Single Life after death with the greater of the beneficiary and owner terms.
- **amount** (-5(a), (b)): the balance is the previous year-end balance, not reduced by a first-year RMD paid in the next year; RMD = balance / divisor to the cent, within a cent.
- **beneficiary** (Notices 2022-53, 2023-54, 2024-35): death before the RBD means no annual RMD and the account empty by the end of year 10; after the RBD there are annual RMDs (2021 to 2024 waived) and the same year-10 rule.
- **shortfall** (26 U.S.C. 4974): RMD not distributed by the deadline, with the 25% and 10% figures.

## Contributing

Bug reports and rule corrections are welcome. Open an issue at https://github.com/bde-labs/rmd-schedule-check/issues, or start a
thread at https://github.com/bde-labs/rmd-schedule-check/discussions. Run `bash check` before you send a change; it must exit 0.
