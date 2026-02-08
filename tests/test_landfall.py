from hurricane_model.scenario import generate_scenarios
from hurricane_model.utils import haversine_km
from tests.helpers import write_test_cache


def test_landfall_proximity(tmp_path) -> None:
    config_path = write_test_cache(tmp_path)
    target_lat = 40.7
    target_lon = -74.0

    result = generate_scenarios(
        landfall_lat=target_lat,
        landfall_lon=target_lon,
        category=1,
        landfall_datetime="2025-09-15T12:00:00+00:00",
        n_candidates=2,
        seed=5,
        config_path=str(config_path),
    )[0]

    landfall_rows = result.track_df[result.track_df["landfall_flag"]]
    assert not landfall_rows.empty
    landfall = landfall_rows.iloc[0]
    distance = haversine_km(landfall["lat"], landfall["lon"], target_lat, target_lon)
    assert distance <= 50
