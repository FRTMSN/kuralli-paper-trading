"""config.yaml okuma ve parmak izi."""
from __future__ import annotations

import hashlib
from pathlib import Path

import yaml

KOK = Path(__file__).resolve().parent.parent
CONFIG_YOLU = KOK / "config.yaml"


def yukle(yol: Path | str = CONFIG_YOLU) -> dict:
    with open(yol, encoding="utf-8") as f:
        return yaml.safe_load(f)


def parmak_izi(yol: Path | str = CONFIG_YOLU) -> str:
    return hashlib.sha256(Path(yol).read_bytes()).hexdigest()[:12]
