from hurricane_model.scenario import generate_scenarios
from tests.helpers import write_test_cache


def test_landfall_intensity_target(tmp_path) -> None:
    config_path = write_test_cache(tmp_path)
    target_category = 3

    result = generate_scenarios(
        landfall_lat=40.7,
        landfall_lon=-74.0,
        category=target_category,
        landfall_datetime="2025-09-15T12:00:00+00:00",
        n_candidates=2,
        seed=9,
        config_path=str(config_path),
    )[0]

    landfall = result.track_df[result.track_df["landfall_flag"]].iloc[0]
    vmax = landfall["vmax_kt"]
    assert 110 <= vmax <= 130
