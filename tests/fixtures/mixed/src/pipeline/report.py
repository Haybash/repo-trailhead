"""Write the summary."""

from pipeline import clean


def report(rows: list[dict]) -> str:
    return f"{len(clean.clean(rows))} readings"
