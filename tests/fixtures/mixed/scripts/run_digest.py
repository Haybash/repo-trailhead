"""Run the whole digest."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pipeline.load import load
from pipeline.report import report


def main() -> int:
    settings = json.loads(Path("config/settings.json").read_text())
    print(report(load(Path(settings["data_folder"]))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
