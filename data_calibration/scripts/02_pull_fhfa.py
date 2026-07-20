#!/usr/bin/env python3
"""Pull FHFA monthly HPI master dataset to raw data folder."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

FHFA_MONTHLY_HPI_URL = "https://www.fhfa.gov/hpi/download/monthly/hpi_master.csv"
OUT_DIR = Path(__file__).resolve().parents[1] / "data/raw/fhfa"


def download(url: str, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with urlopen(url, timeout=120) as resp:
        data = resp.read()
    out_path.write_bytes(data)


def main() -> None:
    out_dir = OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    out_csv = out_dir / "hpi_master.csv"
    download(FHFA_MONTHLY_HPI_URL, out_csv)
    print(f"Wrote {out_csv}")

    metadata = {
        "pulled_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_url": FHFA_MONTHLY_HPI_URL,
        "path": str(out_csv),
    }
    meta_path = out_dir / "fhfa_pull_metadata.json"
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Wrote {meta_path}")


if __name__ == "__main__":
    main()
