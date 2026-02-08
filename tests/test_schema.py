from hurricane_model.io.exporters import REQUIRED_COLUMNS
from hurricane_model.scenario import generate_scenarios
from tests.helpers import write_test_cache


def test_schema_columns(tmp_path) -> None:
    config_path = write_test_cache(tmp_path)
    results = generate_scenarios(
        landfall_lat=40.7,
        landfall_lon=-74.0,
        category=3,
        landfall_datetime="2025-09-15T12:00:00+00:00",
        n_candidates=2,
        seed=7,
        config_path=str(config_path),
    )

    track = results[0].track_df
    for col in REQUIRED_COLUMNS:
        assert col in track.columns

    metadata = results[0].metadata
    expected_keys = {
        "scenario_id",
        "creation_timestamp",
        "target_landfall_point",
        "target_category",
        "landfall_datetime",
        "stress_test_flag",
        "seed",
        "analog_source_ids",
        "model_version",
    }
    assert expected_keys.issubset(metadata.keys())
