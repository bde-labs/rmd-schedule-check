from datetime import date
from decimal import Decimal
from typing import Optional, Tuple

from .model import Account
from .tables import joint, single_life, uniform

HALF = Decimal("70.5")


def applicable_age(birth: date, assume: Optional[int]) -> Decimal:
    if birth < date(1949, 7, 1):
        return HALF
    if birth <= date(1950, 12, 31):
        return Decimal(72)
    if birth.year <= 1958:
        return Decimal(73)
    if birth.year == 1959:
        return Decimal(assume if assume is not None else 73)
    return Decimal(75)


def age_year(birth: date, age: Decimal) -> int:
    if age == HALF:
        return birth.year + (70 if birth.month <= 6 else 71)
    return birth.year + int(age)


def first_year(a: Account) -> int:
    y = age_year(a.birth, applicable_age(a.birth, a.assume))
    if a.kind == "plan" and not a.five_percent and a.retirement_year is not None:
        y = max(y, a.retirement_year)
    return y


def rbd(a: Account) -> date:
    return date(first_year(a) + 1, 4, 1)


def lifetime_divisor(a: Account, year: int) -> Tuple[str, Optional[Decimal]]:
    age = year - a.birth.year
    b = a.beneficiary
    if b.kind == "spouse" and b.sole and b.birth is not None and b.birth.year - a.birth.year > 10:
        return "joint", joint(age, year - b.birth.year)
    return "uniform", uniform(age)


def inherited_terms(a: Account, year: int) -> Tuple[Decimal, Decimal]:
    """Beneficiary and owner Single Life divisors, each reduced by the years elapsed."""
    assert a.death is not None and a.beneficiary.birth is not None
    d = a.death.year
    return single_life(d + 1 - a.beneficiary.birth.year) - (year - d - 1), single_life(d - a.birth.year) - (year - d)


def inherited_divisor(a: Account, year: int) -> Decimal:
    return max(inherited_terms(a, year)[0], inherited_terms(a, year)[1], Decimal(1))
