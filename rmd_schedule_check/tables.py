import json
import os
from decimal import Decimal
from typing import Any, Dict, Optional

HERE = os.path.dirname(os.path.abspath(__file__))


def load_tables() -> Dict[str, Any]:
    with open(os.path.join(HERE, "tables.json"), "r", encoding="utf-8") as fh:
        return json.load(fh, parse_float=Decimal, parse_int=Decimal)


TABLES = load_tables()


def single_life(age: int) -> Decimal:
    return TABLES["single"][min(max(age, 0), 120)]


def uniform(age: int) -> Optional[Decimal]:
    return None if age < 72 else TABLES["uniform"][min(age, 120) - 72]


def joint(owner_age: int, spouse_age: int) -> Optional[Decimal]:
    return TABLES["joint_subset"].get(str(owner_age) + "|" + str(spouse_age))
