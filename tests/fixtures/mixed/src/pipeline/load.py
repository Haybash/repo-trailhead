"""Read station CSV files."""

import csv
from pathlib import Path


def load(folder: Path) -> list[dict]:
    rows = []
    for path in sorted(folder.glob("*.csv")):
        with path.open() as handle:
            rows += list(csv.DictReader(handle))
    return rows
