"""Source-preserving nutrition arithmetic; absent values remain null."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Mapping

from backend.meals.contracts import NUTRIENT_KEYS, NutritionRecord, as_decimal


_MILLI = Decimal("0.001")


def encode_nutrients(values: Mapping[str, Decimal | None]) -> str:
    payload = {key: None if values.get(key) is None else str(values[key]) for key in NUTRIENT_KEYS}
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def decode_nutrients(payload: str) -> dict[str, Decimal | None]:
    raw = json.loads(payload)
    return {
        key: None if raw.get(key) is None else as_decimal(raw[key], key)
        for key in NUTRIENT_KEYS
    }


def nutrient_totals(
    nutrients_per_100g: Mapping[str, Decimal | None], mass_mg: int
) -> dict[str, Decimal | None]:
    mass_g = Decimal(mass_mg) / Decimal(1000)
    result: dict[str, Decimal | None] = {}
    for key in NUTRIENT_KEYS:
        per_100 = nutrients_per_100g.get(key)
        result[key] = (
            None
            if per_100 is None
            else (per_100 * mass_g / Decimal(100)).quantize(_MILLI, rounding=ROUND_HALF_UP)
        )
    return result


def record_payload(record: NutritionRecord) -> str:
    return encode_nutrients(record.nutrients_per_100g)
