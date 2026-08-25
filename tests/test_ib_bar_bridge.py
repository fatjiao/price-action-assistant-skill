import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path


MODULE_PATH = Path(__file__).parents[1] / "skill" / "price-action-assistant" / "scripts" / "ib_bar_bridge.py"
SPEC = importlib.util.spec_from_file_location("ib_bar_bridge", MODULE_PATH)
bridge = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = bridge
SPEC.loader.exec_module(bridge)


def utc(iso_text):
    return datetime.fromisoformat(iso_text).replace(tzinfo=timezone.utc)


class ExchangeDayCountingTests(unittest.TestCase):
    def test_chicago_count_resets_at_local_midnight(self):
        bars = [
            {"timestamp": utc("2026-08-25T04:55:00")},  # Aug 24 23:55 CDT
            {"timestamp": utc("2026-08-25T05:00:00")},  # Aug 25 00:00 CDT
            {"timestamp": utc("2026-08-25T05:05:00")},
        ]
        result = bridge.assign_exchange_day_counts(bars, "America/Chicago")
        self.assertEqual([bar["session_bar_count"] for bar in result], [1, 1, 2])
        self.assertEqual(
            [bar["session_date"] for bar in result],
            ["2026-08-24", "2026-08-25", "2026-08-25"],
        )

    def test_hong_kong_count_resets_at_local_midnight(self):
        bars = [
            {"timestamp": utc("2026-08-24T15:55:00")},
            {"timestamp": utc("2026-08-24T16:00:00")},
        ]
        result = bridge.assign_exchange_day_counts(bars, "Asia/Hong_Kong")
        self.assertEqual([bar["session_bar_count"] for bar in result], [1, 1])

    def test_closed_market_gap_does_not_create_synthetic_counts(self):
        bars = [
            {"timestamp": utc("2026-08-25T01:15:00")},
            {"timestamp": utc("2026-08-25T05:00:00")},
        ]
        result = bridge.assign_exchange_day_counts(bars, "Asia/Hong_Kong")
        self.assertEqual([bar["session_bar_count"] for bar in result], [1, 2])


class PersistenceTests(unittest.TestCase):
    def test_completed_bars_excludes_live_tail(self):
        bars = [1, 2, 3]
        self.assertEqual(bridge.completed_bars(bars, has_live_tail=True), [1, 2])
        self.assertEqual(bridge.completed_bars(bars, has_live_tail=False), [1, 2, 3])

    def test_store_deduplicates_timestamp_and_writes_recent(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            rows = [
                {
                    "timestamp": utc("2026-08-25T01:15:00"),
                    "symbol": "MHI",
                    "open": 1.0,
                    "high": 2.0,
                    "low": 0.5,
                    "close": 1.5,
                    "volume": 10.0,
                    "session_bar_count": 1,
                }
            ]
            first = bridge.persist_bars(Path(temp_dir), "MHI", rows, 100)
            second = bridge.persist_bars(Path(temp_dir), "MHI", rows, 100)
            self.assertEqual((first, second), (1, 0))
            recent = json.loads(
                (Path(temp_dir) / "bars" / "MHI" / "recent-bars.json").read_text()
            )
            self.assertEqual(len(recent), 1)
            self.assertEqual(recent[0]["session_bar_count"], 1)

    def test_store_updates_recalculated_count_without_duplicate_line(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            row = {
                "timestamp": utc("2026-08-25T01:15:00"),
                "symbol": "MHI", "open": 1.0, "high": 2.0,
                "low": 0.5, "close": 1.5, "volume": 10.0,
                "session_bar_count": 1, "session_date": "2026-08-25",
            }
            bridge.persist_bars(Path(temp_dir), "MHI", [row], 100)
            row["session_bar_count"] = 99
            added = bridge.persist_bars(Path(temp_dir), "MHI", [row], 100)
            day_path = Path(temp_dir) / "bars" / "MHI" / "bars-2026-08-25.jsonl"
            lines = day_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(added, 0)
            self.assertEqual(len(lines), 1)
            self.assertEqual(json.loads(lines[0])["session_bar_count"], 99)

    def test_live_bar_is_unconfirmed_and_overwritten(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            first = {
                "timestamp": utc("2026-08-25T01:20:00"),
                "symbol": "MHI", "open": 1.0, "high": 2.0,
                "low": 0.5, "close": 1.5, "volume": 10.0,
                "confirmed": False, "session_bar_count": 2,
                "session_date": "2026-08-25",
            }
            bridge.persist_live_bar(Path(temp_dir), "MHI", first)
            first["close"] = 1.8
            bridge.persist_live_bar(Path(temp_dir), "MHI", first)
            path = Path(temp_dir) / "bars" / "MHI" / "live-bar.json"
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertFalse(saved["confirmed"])
            self.assertEqual(saved["session_bar_count"], 2)
            self.assertEqual(saved["close"], 1.8)


if __name__ == "__main__":
    unittest.main()
