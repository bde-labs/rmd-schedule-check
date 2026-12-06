import contextlib
import io
import json
import os
import unittest
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from rmd_schedule_check import calc, cli, tables
from rmd_schedule_check.checks import audit_account
from rmd_schedule_check.load import load_text
from rmd_schedule_check.model import Account, Finding, InputError

HERE = os.path.dirname(os.path.abspath(__file__))
D = Decimal
NL = chr(10)


def sample(name: str) -> str:
    return os.path.join(HERE, "..", "samples", name)


def row(year: int, prior: str, end: str, dists: Optional[List[Tuple[str, str]]] = None, rmd: str = "0", div: str = "1", table: str = "uniform") -> Dict[str, Any]:
    return {"year": year, "prior_year_end_balance": prior, "year_end_balance": end, "distributions": [{"date": d, "amount": a} for d, a in (dists or [])],
            "stated_rmd": rmd, "stated_divisor": div, "stated_table": table}


def acct(years: List[Dict[str, Any]], birth: str = "1953-05-10", bene: Optional[Dict[str, Any]] = None, aid: str = "a1", **kw: Any) -> Dict[str, Any]:
    d: Dict[str, Any] = {"id": aid, "kind": "ira", "owner_birth_date": birth, "beneficiary": bene or {"type": "none"}, "years": years}
    d.update(kw)
    return d


def spouse(birth: str, sole: bool = True) -> Dict[str, Any]:
    return {"type": "spouse", "birth_date": birth, "sole": sole}


def heir(birth: str = "1985-08-01") -> Dict[str, Any]:
    return {"type": "non_eligible", "birth_date": birth, "sole": True}


def load(accts: List[Dict[str, Any]]) -> List[Account]:
    return load_text("mem.json", json.dumps({"accounts": accts})).accounts


def run(accts: List[Dict[str, Any]]) -> List[Finding]:
    out: List[Finding] = []
    for a in load(accts):
        out += audit_account(a)[0]
    return out


def sel(found: List[Finding], check: str, sev: Optional[str] = None, year: Optional[int] = None) -> List[str]:
    return [f.message for f in found if f.check == check and (sev is None or f.severity == sev) and (year is None or f.year == year)]


def errors(found: List[Finding]) -> List[str]:
    return [f.ref() + " " + f.check + ": " + f.message for f in found if f.severity == "error"]


def cli_run(args: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(args)
    return code, out.getvalue(), err.getvalue()


def double_rmd(**kw: Any) -> Dict[str, Any]:
    ys = [row(2026, "500000", "520000", [], "18867.92", "26.5"),
          row(2027, "520000", "530000", [("2027-02-15", "18867.92"), ("2027-12-01", "20392.16")], "20392.16", "25.5")]
    return acct(ys, **kw)


class TestStart(unittest.TestCase):
    def test_applicable_age_boundaries(self) -> None:
        for birth, age in (("1949-06-30", "70.5"), ("1949-07-01", "72"), ("1950-12-31", "72"), ("1951-01-01", "73"), ("1958-12-31", "73"), ("1960-01-01", "75")):
            self.assertEqual(calc.applicable_age(date.fromisoformat(birth), None), D(age), birth)

    def test_born_1959_without_assumption_exits_2(self) -> None:
        with self.assertRaises(InputError):
            load([acct([row(2032, "1", "1")], birth="1959-05-01")])

    def test_born_1959_assumption_info_and_rbd(self) -> None:
        for assume, rbd in ((73, "2033-04-01"), (75, "2035-04-01")):
            a = load([acct([row(2040, "1", "1")], birth="1959-05-01", assume_1959=assume)])[0]
            self.assertEqual(str(calc.rbd(a)), rbd)
        m = sel(run([acct([row(2040, "1", "1")], birth="1959-05-01", assume_1959=73)]), "start", "info")
        self.assertIn("1959 reserved in final regs; proposed regs say 73; assuming 73", m)

    def test_first_year_and_rbd(self) -> None:
        a = load([acct([row(2026, "1", "1")])])[0]
        self.assertEqual((calc.first_year(a), str(calc.rbd(a))), (2026, "2027-04-01"))

    def test_plan_retirement_prong(self) -> None:
        for kind, extra, rbd in (("plan", {"retirement_year": 2028}, "2029-04-01"), ("ira", {"retirement_year": 2028}, "2027-04-01"),
                                 ("plan", {"retirement_year": 2028, "five_percent_owner": True}, "2027-04-01"), ("plan", {"retirement_year": 2020}, "2027-04-01")):
            a = load([acct([row(2026, "1", "1")], kind=kind, **extra)])[0]
            self.assertEqual(str(calc.rbd(a)), rbd, kind + str(extra))

    def test_seventy_and_a_half_year(self) -> None:
        self.assertEqual(calc.age_year(date(1949, 3, 1), D("70.5")), 2019)
        self.assertEqual(calc.age_year(date(1948, 9, 1), D("70.5")), 2019)

    def test_no_rmd_before_first_distribution_year(self) -> None:
        found = run([acct([row(2025, "500000", "500000")])])
        self.assertEqual(errors(found), [])
        self.assertIn("no RMD is due before the first distribution year 2026", sel(found, "start", "info", 2025)[0])


class TestDivisor(unittest.TestCase):
    def test_table_values(self) -> None:
        self.assertEqual((tables.uniform(73), tables.uniform(75), tables.uniform(72), tables.uniform(125), tables.uniform(71)), (D("26.5"), D("24.6"), D("27.4"), D("2.0"), None))
        self.assertEqual((tables.single_life(0), tables.single_life(41), tables.single_life(75), tables.single_life(130)), (D("84.6"), D("44.8"), D("14.8"), D("1.0")))
        self.assertEqual(len(tables.TABLES["single"]), 121)
        self.assertEqual(len(tables.TABLES["uniform"]), 49)

    def test_joint_when_spouse_more_than_10_years_younger(self) -> None:
        a = load([acct([row(2026, "1", "1")], birth="1951-06-01", bene=spouse("1964-06-01"))])[0]
        self.assertEqual(calc.lifetime_divisor(a, 2026), ("joint", D("26.8")))
        b = load([acct([row(2026, "1", "1")], birth="1953-06-01", bene=spouse("1964-06-01"))])[0]
        self.assertEqual(calc.lifetime_divisor(b, 2026), ("joint", D("27.2")))

    def test_gap_of_exactly_ten_years_stays_uniform(self) -> None:
        y = [row(2026, "800000", "800000", [("2026-12-15", "32520.33")], "32520.33", "24.6", "joint")]
        found = run([acct(y, birth="1951-06-01", bene=spouse("1961-06-01"))])
        self.assertIn("stated table joint, expected uniform (gap is not more than 10 years)", sel(found, "divisor", "error")[0])
        self.assertEqual(len(errors(found)), 1)

    def test_joint_needs_a_sole_spouse(self) -> None:
        a = load([acct([row(2026, "1", "1")], birth="1951-06-01", bene=spouse("1964-06-01", False))])[0]
        self.assertEqual(calc.lifetime_divisor(a, 2026), ("uniform", D("24.6")))

    def test_unverified_joint_cell_warns_and_uses_stated_divisor(self) -> None:
        y = [row(2026, "700000", "700000", [("2026-12-15", "26923.08")], "26923.08", "26.0", "joint")]
        found = run([acct(y, birth="1950-08-01", bene=spouse("1962-02-01"))])
        self.assertIn("joint divisor not verified", sel(found, "divisor", "warning")[0])
        self.assertEqual(errors(found), [])

    def test_wrong_stated_divisor_error(self) -> None:
        y = [row(2026, "500000", "500000", [("2026-12-01", "18867.92")], "18867.92", "26.4")]
        self.assertIn("stated divisor 26.4, expected 26.5 (uniform table)", sel(run([acct(y)]), "divisor", "error")[0])

    def test_below_72_has_no_uniform_row(self) -> None:
        found = run([acct([row(2025, "500000", "500000")], birth="1954-01-01", retirement_year=2025, kind="plan")])
        self.assertEqual(errors(found), [])
        found = run([acct([row(2025, "500000", "500000")], birth="1954-01-01")])
        self.assertEqual(sel(found, "divisor"), [])


class TestAmount(unittest.TestCase):
    def test_first_year_rmd_500000_over_26_5(self) -> None:
        for stated, bad in (("18867.92", 0), ("18867.93", 0), ("18867.94", 1), ("18867.00", 1)):
            y = [row(2026, "500000", "500000", [("2026-12-01", "18867.92")], stated, "26.5")]
            self.assertEqual(len(sel(run([acct(y)]), "amount", "error")), bad, stated)

    def test_double_rmd_year_is_clean(self) -> None:
        a = load([double_rmd()])[0]
        found, exp, short = audit_account(a)
        self.assertEqual((errors(found), exp, short), ([], D("39260.08"), D("0")))

    def test_late_first_year_rmd_subtracted_error(self) -> None:
        a = double_rmd()
        a["years"][1]["prior_year_end_balance"] = "501132.08"
        m = sel(run([a]), "amount", "error", 2027)
        self.assertEqual(len(m), 1)
        self.assertIn("late first-year RMD subtracted from next year's balance", m[0])

    def test_other_balance_mismatch_is_a_plain_error(self) -> None:
        a = double_rmd()
        a["years"][1]["prior_year_end_balance"] = "510000"
        m = sel(run([a]), "amount", "error", 2027)
        self.assertIn("stated prior-year-end balance 510000, expected 520000.00 (previous year-end balance)", m[0])

    def test_joint_amount_and_uniform_mistake(self) -> None:
        y = [row(2026, "800000", "800000", [("2026-12-15", "32520.33")], "32520.33", "24.6")]
        found = run([acct(y, birth="1951-06-01", bene=spouse("1964-06-01"))])
        self.assertIn("stated RMD 32520.33, expected 29850.75 (800000.00 / 26.8)", sel(found, "amount", "error")[0])
        self.assertEqual(len(sel(found, "divisor", "error")), 1)

    def test_first_year_rmd_paid_by_rbd_does_not_count_twice(self) -> None:
        a = double_rmd()
        a["years"][1]["distributions"] = a["years"][1]["distributions"][:1]
        found = run([a])
        self.assertEqual(sel(found, "shortfall", "error", 2026), [])
        self.assertIn("shortfall 20392.16", sel(found, "shortfall", "error", 2027)[0])

    def test_first_year_rmd_paid_after_rbd_is_short(self) -> None:
        a = double_rmd()
        a["years"][1]["distributions"][0]["date"] = "2027-04-02"
        self.assertIn("shortfall 18867.92", sel(run([a]), "shortfall", "error", 2026)[0])


class TestBeneficiary(unittest.TestCase):
    def inherited(self, **kw: Any) -> Account:
        return load([acct([row(2026, "400000", "380000")], birth="1950-03-01", bene=heir(), owner_death_date="2025-06-15", **kw)])[0]

    def test_divisors_44_8_and_36_8(self) -> None:
        a = self.inherited()
        self.assertEqual((calc.inherited_divisor(a, 2026), calc.inherited_divisor(a, 2034)), (D("44.8"), D("36.8")))
        found = run([acct([row(2026, "400000", "380000", [("2026-12-01", "8928.57")], "8928.57", "44.8", "single")], birth="1950-03-01", bene=heir(), owner_death_date="2025-06-15")])
        self.assertEqual(errors(found), [])
        self.assertIn("10-year deadline 2035-12-31", sel(found, "beneficiary", "info")[0])

    def test_greater_of_rule_uses_the_owner_term(self) -> None:
        a = load([acct([row(2026, "200000", "190000")], birth="1950-03-01", bene=heir("1944-04-01"), owner_death_date="2025-06-15")])[0]
        self.assertEqual(calc.inherited_divisor(a, 2026), D("13.8"))
        y = [row(2026, "200000", "190000", [("2026-12-01", "14492.75")], "20202.02", "9.9", "single")]
        found = run([acct(y, birth="1950-03-01", bene=heir("1944-04-01"), owner_death_date="2025-06-15")])
        self.assertIn("beneficiary-only divisor was used", sel(found, "divisor", "error")[0])
        self.assertIn("expected 14492.75 (200000.00 / 13.8)", sel(found, "amount", "error")[0])

    def test_waived_years_then_2025_divisor_40_8(self) -> None:
        ys = [row(2022, "1", "1"), row(2023, "1", "1"), row(2024, "1", "300000"), row(2025, "300000", "290000", [("2025-12-01", "7352.94")], "7352.94", "40.8", "single")]
        found = run([acct(ys, birth="1943-03-01", bene=heir("1980-01-01"), owner_death_date="2021-03-10")])
        self.assertEqual(errors(found), [])
        self.assertEqual(len([m for m in sel(found, "beneficiary", "info") if m.startswith("waived")]), 3)
        self.assertIn("10-year deadline 2031-12-31", sel(found, "beneficiary", "info")[0])

    def test_year_without_a_distribution_is_a_shortfall(self) -> None:
        m = sel(run([acct([row(2026, "400000", "400000", [], "8928.57", "44.8", "single")], birth="1950-03-01", bene=heir(), owner_death_date="2025-06-15")]), "shortfall", "error", 2026)
        self.assertIn("shortfall 8928.57", m[0])

    def test_death_before_rbd_has_no_annual_rmd_but_a_10_year_deadline(self) -> None:
        ys = [row(2027, "500000", "500000"), row(2036, "5000", "5000")]
        found = run([acct(ys, birth="1953-05-10", bene=heir(), owner_death_date="2026-02-01")])
        self.assertIn("no annual RMD", sel(found, "beneficiary", "info", 2027)[0])
        self.assertEqual(len(errors(found)), 1)
        self.assertIn("balance 5000.00 remains at the end of 2036", sel(found, "beneficiary", "error", 2036)[0])
        ys[1] = row(2036, "5000", "0")
        self.assertEqual(errors(run([acct(ys, birth="1953-05-10", bene=heir(), owner_death_date="2026-02-01")])), [])

    def test_death_year_rmd_is_still_due(self) -> None:
        ys = [row(2025, "420000", "400000", [], "17073.17", "24.6")]
        m = sel(run([acct(ys, birth="1950-03-01", bene=heir(), owner_death_date="2025-06-15")]), "shortfall", "error", 2025)
        self.assertIn("shortfall 17073.17", m[0])

    def test_other_beneficiary_types_are_not_modelled(self) -> None:
        found = run([acct([row(2026, "400000", "380000")], birth="1950-03-01", bene=spouse("1952-01-01"), owner_death_date="2025-06-15")])
        self.assertIn("not modelled", sel(found, "beneficiary", "warning", 2026)[0])


class TestShortfall(unittest.TestCase):
    def test_excise_figures(self) -> None:
        y = [row(2026, "500000", "500000", [("2026-12-01", "10000.00")], "18867.92", "26.5")]
        m = sel(run([acct(y)]), "shortfall", "error")
        self.assertEqual(len(m), 1)
        self.assertIn("shortfall 8867.92", m[0])
        self.assertIn("25% is 2216.98 (10% if corrected in time is 886.79)", m[0])

    def test_excess_has_no_credit_for_later_years(self) -> None:
        a = double_rmd()
        a["years"][0]["distributions"] = [{"date": "2026-12-01", "amount": "40000.00"}]
        a["years"][1]["distributions"] = []
        found = run([a])
        self.assertEqual(sel(found, "shortfall", "error", 2026), [])
        self.assertIn("shortfall 20392.16", sel(found, "shortfall", "error", 2027)[0])


class TestCli(unittest.TestCase):
    def test_valid_sample_exits_0(self) -> None:
        code, out, err = cli_run([sample("valid.json")])
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith("files: 1, accounts: 4, errors: 0, warnings: 0" + NL))

    def test_fail_sample_exits_1(self) -> None:
        code, out, err = cli_run([sample("fail.json")])
        self.assertEqual((code, err), (1, ""))
        self.assertTrue(out.endswith("files: 1, accounts: 8, errors: 10, warnings: 1" + NL))

    def test_finding_line_format(self) -> None:
        out = cli_run([sample("fail.json")])[1]
        self.assertIn(sample("fail.json") + ":gap-ten:2026 divisor error: stated table joint, expected uniform (gap is not more than 10 years)" + NL, out)

    def test_json_output_parses(self) -> None:
        code, out, err = cli_run(["--json", sample("fail.json")])
        data = json.loads(out)
        self.assertEqual((code, data["errors"], data["warnings"], len(data["accounts"])), (1, 10, 1, 8))

    def test_usage_errors_and_missing_file_exit_2(self) -> None:
        self.assertEqual(cli_run(["--bogus", sample("valid.json")]), (2, "", "error: expected [--json] FILE..." + NL))
        self.assertEqual(cli_run([sample("nope.json")])[:2], (2, ""))


class TestExit2(unittest.TestCase):
    def bad(self, accts: List[Dict[str, Any]]) -> None:
        with self.assertRaises(InputError):
            load(accts)

    def test_invalid_json(self) -> None:
        for raw in ("{", "[]", "", "NaN", '{"accounts": 1e3}'):
            with self.assertRaises(InputError):
                load_text("mem.json", raw)

    def test_stated_table_lifetime_is_unknown(self) -> None:
        self.bad([acct([row(2026, "1", "1", table="lifetime")])])

    def test_negative_balance(self) -> None:
        self.bad([acct([row(2026, "-1", "1")])])
        self.bad([acct([row(2026, "1", "-1")])])

    def test_missing_keys_bad_dates_and_enums(self) -> None:
        a = acct([row(2026, "1", "1")])
        for key in ("kind", "owner_birth_date", "beneficiary", "years"):
            self.bad([{k: v for k, v in a.items() if k != key}])
        self.bad([acct([row(2026, "1", "1")], birth="1953-02-30")])
        self.bad([acct([row(2026, "1", "1")], kind="roth")])
        self.bad([acct([row(2026, "1", "1")], bene={"type": "trust"})])
        self.bad([acct([row(2026, "1", "1")], bene={"type": "spouse", "sole": True})])

    def test_duplicate_years_and_bad_death_date(self) -> None:
        self.bad([acct([row(2026, "1", "1"), row(2026, "1", "1")])])
        self.bad([acct([row(2026, "1", "1")], owner_death_date="1950-01-01")])


if __name__ == "__main__":
    unittest.main()
