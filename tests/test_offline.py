from pathlib import Path

import pytest

from hurricane_model.io.download import ensure_data_local
from tests.helpers import write_test_cache


def test_ensure_data_local_offline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_test_cache(tmp_path)
    config = {
        "boundaries": {"url": "unused", "cache_geojson": "world_countries.geojson"},
        "ibtracs": {"url": "unused", "cache_geojson": "ibtracs_all_lines.geojson"},
    }

    def _blocked(*args, **kwargs):
        raise RuntimeError("Network call attempted")

    monkeypatch.setattr("hurricane_model.io.download.requests.get", _blocked)

    data_raw = tmp_path / "raw"
    paths = ensure_data_local(config, data_raw)
    assert paths["boundaries"].exists()
    assert paths["ibtracs"].exists()
