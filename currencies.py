import csv
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path

MAX_MINOR_UNITS = 2**63 - 1
AMOUNT_PATTERN = re.compile(r"-?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


@dataclass(frozen=True)
class Currency:
    name: str
    minor_units: int

    @property
    def step(self):
        return format_minor_amount(1, self.minor_units)


with Path(__file__).with_name("currencies.tsv").open(encoding="utf-8", newline="") as data:
    CURRENCIES = {
        row["code"]: Currency(row["name"], int(row["minor_units"]))
        for row in csv.DictReader(data, delimiter="\t")
    }


def parse_minor_amount(text: str, minor_units: int) -> int:
    if len(text) > 64 or not AMOUNT_PATTERN.fullmatch(text):
        raise ValueError("Enter a valid number for the amount.")

    try:
        amount = Decimal(text)
    except InvalidOperation:
        raise ValueError("Enter a positive amount within the supported range.") from None
    if not amount.is_finite() or amount <= 0 or amount.adjusted() + minor_units > 18:
        raise ValueError("Enter a positive amount within the supported range.")

    precision_error = (
        "This currency requires a whole number."
        if minor_units == 0
        else f"This currency supports up to {minor_units} decimal places."
    )
    if amount.adjusted() < -minor_units:
        raise ValueError(precision_error)

    with localcontext() as context:
        context.prec = max(28, len(amount.as_tuple().digits))
        scaled = amount.scaleb(minor_units)
        if scaled != scaled.to_integral_value():
            raise ValueError(precision_error)

    if scaled > MAX_MINOR_UNITS:
        raise ValueError("Enter a positive amount within the supported range.")
    return int(scaled)


def format_minor_amount(amount: int, minor_units: int) -> str:
    if not minor_units:
        return str(amount)
    whole, fraction = divmod(amount, 10**minor_units)
    return f"{whole}.{fraction:0{minor_units}d}"
