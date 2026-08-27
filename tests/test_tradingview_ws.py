import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path


MODULE_PATH = (
    Path(__file__).parents[1]
    / "skill"
    / "price-action-assistant"
    / "scripts"
    / "tradingview_ws.py"
)
SPEC = importlib.util.spec_from_file_location("tradingview_ws", MODULE_PATH)
collector = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = collector
SPEC.loader.exec_module(collector)


class FramingTests(unittest.TestCase):
    def test_load_session_requires_signed_session_cookies(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "session.json"
            path.write_text(json.dumps({"cookies": [
                {"key": "sessionid", "value": "secret"},
                {"key": "sessionid_sign", "value": "signed"},
            ]}), encoding="utf-8")
            cookies = collector.load_tradingview_cookies(path)
            self.assertEqual(cookies["sessionid"], "secret")

    def test_known_market_mappings(self):
        self.assertEqual(collector.MARKETS["MHI"], ("HKEX:MHI1!", "Asia/Hong_Kong"))
        self.assertEqual(collector.MARKETS["ZB"][0], "CBOT:ZB1!")

    def test_encode_message_uses_utf8_byte_length(self):
        payload = json.dumps({"m": "echo", "p": ["港"]}, ensure_ascii=False)
        framed = collector.frame_payload(payload)
        self.assertEqual(framed, f"~m~{len(payload.encode('utf-8'))}~m~{payload}")

    def test_parse_concatenated_messages_and_heartbeat(self):
        first = json.dumps({"m": "one", "p": []}, separators=(",", ":"))
        second = "~h~123"
        data = collector.frame_payload(first) + collector.frame_payload(second)
        self.assertEqual(collector.parse_frames(data), [first, second])

    def test_parse_ignores_malformed_tail(self):
        payload = json.dumps({"m": "ok", "p": []}, separators=(",", ":"))
        data = collector.frame_payload(payload) + "~m~99~m~short"
        self.assertEqual(collector.parse_frames(data), [payload])

    def test_command_is_compact_json(self):
        framed = collector.command("quote_create_session", "qs_abc")
        payload = collector.parse_frames(framed)[0]
        self.assertEqual(
            json.loads(payload), {"m": "quote_create_session", "p": ["qs_abc"]}
        )


class SeriesTests(unittest.TestCase):
    def test_parse_timescale_update(self):
        message = {
            "m": "timescale_update",
            "p": [
                "cs_test",
                {
                    "s1": {
                        "s": [
                            {"i": 0, "v": [1724630400, 17600, 17620, 17580, 17610, 91]},
                            {"i": 1, "v": [1724630700, 17610, 17630, 17600, 17625, 102]},
                        ],
                        "ns": {"d": "HKEX:MHI1!"},
                    }
                },
            ],
        }
        bars = collector.extract_bars(message, "HKEX:MHI1!")
        self.assertEqual(len(bars), 2)
        self.assertEqual(bars[0]["open"], 17600.0)
        self.assertEqual(bars[1]["timestamp"], 1724630700)

    def test_partition_and_hong_kong_counts(self):
        bars = [
            {"timestamp": 1724687700, "open": 1, "high": 2, "low": 1, "close": 2, "volume": 1},
            {"timestamp": 1724688000, "open": 2, "high": 3, "low": 2, "close": 3, "volume": 1},
            {"timestamp": 1724688300, "open": 3, "high": 4, "low": 3, "close": 4, "volume": 1},
        ]
        confirmed, live = collector.prepare_storage(bars, "MHI", "Asia/Hong_Kong")
        self.assertEqual([b["session_bar_count"] for b in confirmed], [1, 1])
        self.assertEqual(live["session_bar_count"], 2)
        self.assertFalse(live["confirmed"])

    def test_persist_snapshot_writes_confirmed_and_live(self):
        bars = [
            {"timestamp": 1724688000, "open": 1, "high": 2, "low": 1, "close": 2, "volume": 1},
            {"timestamp": 1724688300, "open": 2, "high": 3, "low": 2, "close": 3, "volume": 1},
        ]
        with tempfile.TemporaryDirectory() as temp_dir:
            collector.persist_snapshot(Path(temp_dir), "MHI", bars, "Asia/Hong_Kong")
            symbol_dir = Path(temp_dir) / "bars" / "MHI"
            recent = json.loads((symbol_dir / "recent-bars.json").read_text("utf-8"))
            live = json.loads((symbol_dir / "live-bar.json").read_text("utf-8"))
            self.assertEqual(len(recent), 1)
            self.assertTrue(recent[0]["confirmed"])
            self.assertFalse(live["confirmed"])


if __name__ == "__main__":
    unittest.main()
