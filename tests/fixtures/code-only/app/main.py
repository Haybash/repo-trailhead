"""Command-line entry for the sample app."""

import sys

import app.store
from app import models


def run() -> int:
    store = app.store.Store()
    store.add(models.Item("first"))
    return 0


if __name__ == "__main__":
    sys.exit(run())
