from hurricane_model.scenario import generate_scenarios
from tests.helpers import write_test_cache


def test_determinism(tmp_path) -> None:
    config_path = write_test_cache(tmp_path)

    result_a = generate_scenarios(
        landfall_lat=40.7,
        landfall_lon=-74.0,
        category=2,
        landfall_datetime="2025-09-15T12:00:00+00:00",
        n_candidates=3,
        seed=11,
        config_path=str(config_path),
    )[0]

    result_b = generate_scenarios(
        landfall_lat=40.7,
        landfall_lon=-74.0,
        category=2,
        landfall_datetime="2025-09-15T12:00:00+00:00",
        n_candidates=3,
        seed=11,
        config_path=str(config_path),
    )[0]

    assert result_a.track_df.equals(result_b.track_df)
    assert result_a.metadata == result_b.metadata
