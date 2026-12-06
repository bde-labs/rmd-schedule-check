from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from .calc import applicable_age, first_year, inherited_divisor, inherited_terms, lifetime_divisor
from .model import CENT, ZERO, Account, Finding, Row, q2

TAX_25 = Decimal("0.25")
TAX_10 = Decimal("0.10")
WAIVED = (2021, 2024)


def paid(rows: Dict[int, Row], year: int, lo: date, hi: date) -> Decimal:
    r = rows.get(year)
    return sum((d.amount for d in r.dists if lo <= d.day <= hi), ZERO) if r is not None else ZERO


def audit_account(a: Account) -> Tuple[List[Finding], Decimal, Decimal]:
    out: List[Finding] = []
    totals = [ZERO, ZERO]
    rows = {r.year: r for r in a.years}
    used: Dict[int, Decimal] = {}
    fy = first_year(a)
    due = date(fy + 1, 4, 1)
    death = a.death
    pre = death is not None and death < due
    b = a.beneficiary

    def add(year: Optional[int], check: str, sev: str, msg: str) -> None:
        out.append(Finding(a.id, year, check, sev, msg))

    def divisor_check(r: Row, table: str, div: Decimal, why: str) -> None:
        if r.table != table:
            add(r.year, "divisor", "error", "stated table " + r.table + ", expected " + table + why)
        elif r.divisor != div:
            add(r.year, "divisor", "error", "stated divisor " + str(r.divisor) + ", expected " + str(div) + " (" + table + " table)" + why)

    def balance(r: Row) -> Decimal:
        prev = rows.get(r.year - 1)
        if prev is None:
            return r.prior
        if r.prior != prev.end:
            late = paid(rows, r.year, date(r.year, 1, 1), due) if r.year == fy + 1 else ZERO
            if late > 0 and r.prior == prev.end - late:
                add(r.year, "amount", "error", "late first-year RMD subtracted from next year's balance: stated prior-year-end balance " + str(r.prior) + " is " + str(q2(prev.end)) + " less " + str(q2(late)) + " paid by " + str(due) + "; expected " + str(q2(prev.end)))
            else:
                add(r.year, "amount", "error", "stated prior-year-end balance " + str(r.prior) + ", expected " + str(q2(prev.end)) + " (previous year-end balance)")
        return prev.end

    def amount(r: Row, bal: Decimal, div: Decimal) -> Decimal:
        exp = q2(bal / div)
        totals[0] += exp
        if abs(r.rmd - exp) > CENT:
            add(r.year, "amount", "error", "stated RMD " + str(r.rmd) + ", expected " + str(exp) + " (" + str(q2(bal)) + " / " + str(div) + ")")
        return exp

    def shortfall(y: int, exp: Decimal, distributed: Decimal, deadline: date) -> None:
        sf = exp - distributed
        if sf > 0:
            totals[1] += sf
            add(y, "shortfall", "error", "shortfall " + str(q2(sf)) + ": RMD " + str(exp) + ", distributed " + str(q2(distributed)) + " by " + str(deadline) + "; excise tax 25% is " + str(q2(sf * TAX_25)) + " (10% if corrected in time is " + str(q2(sf * TAX_10)) + ")")

    add(None, "start", "info", "applicable age " + str(applicable_age(a.birth, a.assume)) + "; first distribution year " + str(fy) + "; required beginning date " + str(due))
    if a.birth.year == 1959:
        add(None, "start", "info", "1959 reserved in final regs; proposed regs say 73; assuming " + str(a.assume))
    if death is not None and b.kind == "non_eligible":
        add(None, "beneficiary", "info", "10-year deadline " + str(date(death.year + 10, 12, 31)))
    for r in a.years:
        y = r.year
        if death is not None and y > death.year:
            if b.kind != "non_eligible":
                add(y, "beneficiary", "warning", "beneficiary type " + b.kind + " after death is not modelled; nothing checked")
            elif y == death.year + 10:
                if r.end > CENT:
                    add(y, "beneficiary", "error", "balance " + str(q2(r.end)) + " remains at the end of " + str(y) + "; the full balance was due by " + str(date(y, 12, 31)))
            elif y > death.year + 10:
                continue
            elif pre:
                add(y, "beneficiary", "info", "no annual RMD: death before the required beginning date (10-year rule)")
            elif WAIVED[0] <= y <= WAIVED[1]:
                add(y, "beneficiary", "info", "waived: the annual RMD for " + str(y) + " was waived (Notices 2022-53, 2023-54, 2024-35)")
            else:
                div = inherited_divisor(a, y)
                why = " (the beneficiary-only divisor was used; the greater of the beneficiary and owner divisors applies)" if r.divisor == inherited_terms(a, y)[0] != div else ""
                divisor_check(r, "single", div, why)
                exp = amount(r, balance(r), div)
                shortfall(y, exp, paid(rows, y, date(y, 1, 1), date(y, 12, 31)), date(y, 12, 31))
            continue
        if y < fy:
            add(y, "start", "info", "no RMD is due before the first distribution year " + str(fy))
            continue
        if pre:
            add(y, "start", "info", "death before the required beginning date: no RMD is due")
            continue
        table, div = lifetime_divisor(a, y)
        if div is None and table == "joint":
            add(y, "divisor", "warning", "joint divisor not verified: using the stated divisor " + str(r.divisor))
            div = r.divisor
        if div is None:
            add(y, "divisor", "warning", "no Uniform Lifetime row below age 72; divisor not checked")
            continue
        why = " (gap is not more than 10 years)" if table == "uniform" and r.table == "joint" and b.kind == "spouse" and b.sole else ""
        divisor_check(r, table, div, why)
        exp = amount(r, balance(r), div)
        in_year = paid(rows, y, date(y, 1, 1), date(y, 12, 31))
        if y == fy:
            early = min(max(exp - in_year, ZERO), paid(rows, y + 1, date(y + 1, 1, 1), due))
            used[y + 1] = early
            shortfall(y, exp, in_year + early, due)
        else:
            shortfall(y, exp, in_year - used.get(y, ZERO), date(y, 12, 31))
    return out, totals[0], totals[1]
