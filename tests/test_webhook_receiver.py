import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "skill" / "price-action-assistant" / "scripts" / "webhook_receiver.py"
SPEC = importlib.util.spec_from_file_location("price_action_webhook", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class WebhookReceiverTests(unittest.TestCase):
    def test_load_config_resolves_output_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_path = root / "config.json"
            config_path.write_text(json.dumps({"output_dir": str(root / "data")}), encoding="utf-8")
            config = MODULE.load_config(config_path)
            self.assertEqual(Path(config["output_dir"]), (root / "data").resolve())
            self.assertEqual(config["host"], "127.0.0.1")

    def test_load_config_rejects_non_loopback_host(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "config.json"
            path.write_text(json.dumps({"output_dir": temp, "host": "0.0.0.0"}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "loopback"):
                MODULE.load_config(path)

    def test_validate_bar_rejects_inconsistent_ohlc(self):
        with self.assertRaisesRegex(ValueError, "high"):
            MODULE.validate_bar({"open": 10, "high": 9, "low": 8, "close": 9.5})

    def test_store_persists_bar_and_active_brief(self):
        with tempfile.TemporaryDirectory() as temp:
            config = {
                "output_dir": temp,
                "recent_bar_limit": 10,
                "host": "127.0.0.1",
                "port": 8787,
                "webhook_secret": "",
            }
            store = MODULE.BarStore(config)
            store.set_active(True)
            store.save({
                "symbol": "TEST",
                "exchange": "SIM",
                "timeframe": "5",
                "open": 10,
                "high": 12,
                "low": 9,
                "close": 11,
                "volume": 100,
                "ema20": 10.5,
                "time_close": 1,
                "session_bar_count": 3,
            })
            self.assertEqual(len(store.recent()), 1)
            brief = (Path(temp) / "briefs" / "latest.md").read_text(encoding="utf-8")
            self.assertIn("Session bar count: 3", brief)


if __name__ == "__main__":
    unittest.main()
