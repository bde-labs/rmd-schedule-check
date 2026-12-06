from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, getcontext
from typing import List, Optional

getcontext().prec = 50

MAX_BYTES = 200000
KINDS = ("ira", "plan")
BENEFICIARIES = ("none", "spouse", "non_eligible", "eligible")
TABLES = ("uniform", "joint", "single")
CENT = Decimal("0.01")
ZERO = Decimal(0)


class InputError(Exception):
    pass


def q2(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class Finding:
    account: str
    year: Optional[int]
    check: str
    severity: str
    message: str

    def ref(self) -> str:
        return self.account if self.year is None else self.account + ":" + str(self.year)


@dataclass
class Beneficiary:
    kind: str
    birth: Optional[date]
    sole: bool


@dataclass
class Dist:
    day: date
    amount: Decimal


@dataclass
class Row:
    year: int
    prior: Decimal
    end: Decimal
    dists: List[Dist]
    rmd: Decimal
    divisor: Decimal
    table: str


@dataclass
class Account:
    id: str
    kind: str
    birth: date
    assume: Optional[int]
    five_percent: bool
    retirement_year: Optional[int]
    death: Optional[date]
    beneficiary: Beneficiary
    years: List[Row]


@dataclass
class Doc:
    path: str
    accounts: List[Account]
