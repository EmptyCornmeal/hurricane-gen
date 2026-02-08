"""Configuration loader."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[1] / "configs" / "default.yaml"


def load_config(path: str | None = None) -> dict[str, Any]:
    """Load configuration from YAML and apply defaults."""
    config_path = Path(path) if path else DEFAULT_CONFIG_PATH
    with config_path.open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    config["project_root"] = str(Path(__file__).resolve().parents[1])
    return config
