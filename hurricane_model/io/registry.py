"""Scenario registry stored in SQLite."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd


class ScenarioRegistry:
    """Simple SQLite-based scenario registry for tracking generated storms."""

    def __init__(self, db_path: str | Path = "data/scenarios.db") -> None:
        self.db_path = Path(db_path)
        self._init_db()

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scenarios (
                scenario_id TEXT PRIMARY KEY,
                created_at TEXT,
                target_lat REAL,
                target_lon REAL,
                target_category INTEGER,
                landfall_datetime TEXT,
                stress_test_flag INTEGER,
                seed INTEGER,
                analog_source_ids TEXT,
                model_version TEXT,
                scenario_intent TEXT,
                notes TEXT
            )
            """
        )
        conn.commit()
        conn.close()

    def register(self, metadata: dict[str, Any]) -> None:
        """Add scenario to registry."""
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            """
            INSERT OR REPLACE INTO scenarios VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            (
                metadata["scenario_id"],
                metadata["creation_timestamp"],
                metadata["target_landfall_point"]["lat"],
                metadata["target_landfall_point"]["lon"],
                metadata["target_category"],
                metadata.get("landfall_datetime"),
                int(metadata.get("stress_test_flag", False)),
                metadata.get("seed"),
                ",".join(metadata.get("analog_source_ids", [])),
                metadata.get("model_version", ""),
                metadata.get("scenario_intent", "unspecified"),
                metadata.get("notes", ""),
            ),
        )
        conn.commit()
        conn.close()

    def list_scenarios(self, limit: int = 20) -> pd.DataFrame:
        """List recent scenarios."""
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query(
            "SELECT * FROM scenarios ORDER BY created_at DESC LIMIT ?",
            conn,
            params=(limit,),
        )
        conn.close()
        return df

    def get_scenario(self, scenario_id: str) -> dict[str, Any] | None:
        """Get scenario metadata by ID."""
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query(
            "SELECT * FROM scenarios WHERE scenario_id = ?",
            conn,
            params=(scenario_id,),
        )
        conn.close()
        if len(df) == 0:
            return None
        return df.iloc[0].to_dict()
