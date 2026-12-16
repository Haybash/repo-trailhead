"""Drop bad readings."""

from .load import load


def clean(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r.get("temp_c")]


__all__ = ["clean", "load"]
