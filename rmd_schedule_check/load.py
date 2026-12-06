import json
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

from .model import BENEFICIARIES, KINDS, MAX_BYTES, TABLES, Account, Beneficiary, Dist, Doc, InputError, Row


def parse_float(raw: str) -> Decimal:
    if "e" in raw.lower():
        raise ValueError("exponent")
    return Decimal(raw)


def parse_json(text: str) -> Any:
    def bad_const(name: str) -> Any:
        raise ValueError("invalid constant " + name)

    return json.loads(text, parse_float=parse_float, parse_constant=bad_const)


def need(obj: Dict[str, Any], key: str, where: str) -> Any:
    if key not in obj:
        raise InputError(where + ": missing key " + key)
    return obj[key]


def as_obj(v: Any, where: str) -> Dict[str, Any]:
    if not isinstance(v, dict):
        raise InputError(where + " must be an object")
    return v


def as_list(v: Any, where: str, low: int, high: int) -> List[Any]:
    if not isinstance(v, list) or not low <= len(v) <= high:
        raise InputError(where + " must be a list of " + str(low) + " to " + str(high) + " items")
    return v


def as_text(v: Any, where: str) -> str:
    if not isinstance(v, str) or not 1 <= len(v) <= 40:
        raise InputError(where + " must be a string of 1 to 40 characters")
    return v


def as_int(v: Any, where: str, low: int, high: int) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not low <= v <= high:
        raise InputError(where + " must be a whole number from " + str(low) + " to " + str(high))
    return v


def as_date(v: Any, where: str) -> date:
    if not isinstance(v, str) or len(v) != 10 or v[4] != "-" or v[7] != "-":
        raise InputError(where + " is not an ISO date")
    try:
        out = date(int(v[0:4]), int(v[5:7]), int(v[8:10]))
    except ValueError:
        raise InputError(where + " is not an ISO date")
    if not 1900 <= out.year <= 2100:
        raise InputError(where + " must be in the years 1900 to 2100")
    return out


def as_dec(v: Any, where: str) -> Decimal:
    if isinstance(v, bool) or not isinstance(v, (int, str, Decimal)):
        raise InputError(where + " must be a number or a decimal string")
    if isinstance(v, str) and (not v or v.strip() != v or "e" in v.lower() or "n" in v.lower()):
        raise InputError(where + " is not a decimal")
    try:
        out = Decimal(v)
    except InvalidOperation:
        raise InputError(where + " is not a decimal")
    if not out.is_finite() or abs(out) > 10 ** 12:
        raise InputError(where + " is out of range")
    return out


def enum(v: Any, allowed: Tuple[str, ...], where: str) -> str:
    if not isinstance(v, str) or v not in allowed:
        raise InputError(where + " must be one of " + ", ".join(allowed))
    return v


def as_bool(v: Any, where: str) -> bool:
    if not isinstance(v, bool):
        raise InputError(where + " must be true or false")
    return v


def load_row(raw: Any, where: str) -> Row:
    o = as_obj(raw, where)
    year = as_int(need(o, "year", where), where + ".year", 1950, 2100)
    where = where + " (year " + str(year) + ")"
    bal = []
    for k in ("prior_year_end_balance", "year_end_balance"):
        v = as_dec(need(o, k, where), where + "." + k)
        if v < 0:
            raise InputError(where + "." + k + " must be 0 or more")
        bal.append(v)
    dists = []
    for i, d in enumerate(as_list(need(o, "distributions", where), where + ".distributions", 0, 200)):
        do = as_obj(d, where + ".distributions[" + str(i) + "]")
        amount = as_dec(need(do, "amount", where), where + ".distributions.amount")
        if amount < 0:
            raise InputError(where + ".distributions.amount must be 0 or more")
        dists.append(Dist(as_date(need(do, "date", where), where + ".distributions.date"), amount))
    rmd = as_dec(need(o, "stated_rmd", where), where + ".stated_rmd")
    div = as_dec(need(o, "stated_divisor", where), where + ".stated_divisor")
    if rmd < 0 or div <= 0:
        raise InputError(where + ": stated_rmd must be 0 or more and stated_divisor above 0")
    return Row(year, bal[0], bal[1], dists, rmd, div, enum(need(o, "stated_table", where), TABLES, where + ".stated_table"))


def load_account(raw: Any, where: str) -> Account:
    o = as_obj(raw, where)
    aid = as_text(need(o, "id", where), where + ".id")
    where = "account " + aid
    kind = enum(need(o, "kind", where), KINDS, where + ".kind")
    birth = as_date(need(o, "owner_birth_date", where), where + ".owner_birth_date")
    assume: Optional[int] = None
    if o.get("assume_1959") is not None:
        assume = as_int(o["assume_1959"], where + ".assume_1959", 73, 75)
        if assume not in (73, 75):
            raise InputError(where + ".assume_1959 must be 73 or 75")
    if birth.year == 1959 and assume is None:
        raise InputError(where + ": born in 1959, so assume_1959 (73 or 75) is required")
    five = as_bool(o["five_percent_owner"], where + ".five_percent_owner") if o.get("five_percent_owner") is not None else False
    retire = as_int(o["retirement_year"], where + ".retirement_year", 1950, 2100) if o.get("retirement_year") is not None else None
    death = as_date(o["owner_death_date"], where + ".owner_death_date") if o.get("owner_death_date") is not None else None
    if death is not None and death < birth:
        raise InputError(where + ": owner_death_date is before the birth date")
    bo = as_obj(need(o, "beneficiary", where), where + ".beneficiary")
    bkind = enum(need(bo, "type", where + ".beneficiary"), BENEFICIARIES, where + ".beneficiary.type")
    bbirth = as_date(bo["birth_date"], where + ".beneficiary.birth_date") if bo.get("birth_date") is not None else None
    if bkind != "none" and bbirth is None:
        raise InputError(where + ".beneficiary: birth_date is required unless the type is none")
    sole = as_bool(bo["sole"], where + ".beneficiary.sole") if bo.get("sole") is not None else False
    rows = [load_row(r, where + ".years[" + str(i) + "]") for i, r in enumerate(as_list(need(o, "years", where), where + ".years", 1, 60))]
    if len({r.year for r in rows}) != len(rows):
        raise InputError(where + ": duplicate year")
    rows.sort(key=lambda r: r.year)
    return Account(aid, kind, birth, assume, five, retire, death, Beneficiary(bkind, bbirth, sole), rows)


def load_text(path: str, text: str) -> Doc:
    try:
        data = parse_json(text)
    except ValueError:
        raise InputError("invalid JSON")
    root = as_obj(data, "top level")
    accounts = [load_account(a, "accounts[" + str(i) + "]") for i, a in enumerate(as_list(need(root, "accounts", "top level"), "accounts", 1, 100))]
    if len({a.id for a in accounts}) != len(accounts):
        raise InputError("duplicate account id")
    return Doc(path, accounts)


def load_file(path: str) -> Doc:
    try:
        with open(path, "rb") as fh:
            raw = fh.read(MAX_BYTES + 1)
    except OSError:
        raise InputError("cannot read the file")
    if len(raw) > MAX_BYTES:
        raise InputError("file is larger than 200000 bytes")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("invalid JSON")
    return load_text(path, text)
