"""Local-only TradingView webhook receiver for price-action analysis."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

DEFAULT_CONFIG = Path.home() / "Desktop" / "PriceAction" / "config.json"
REQUIRED_PRICES = ("open", "high", "low", "close")


def load_config(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Config not found: {path}")
    config = json.loads(path.read_text(encoding="utf-8"))
    output_dir = config.get("output_dir")
    if not isinstance(output_dir, str) or not output_dir.strip():
        raise ValueError("config.output_dir must be a non-empty string")
    config["output_dir"] = str(Path(output_dir).expanduser().resolve())
    config.setdefault("host", "127.0.0.1")
    config.setdefault("port", 8787)
    config.setdefault("webhook_secret", "")
    config.setdefault("recent_bar_limit", 100)
    if config["host"] not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Receiver must remain loopback-only")
    return config


def validate_bar(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Payload must be a JSON object")
    clean = dict(payload)
    for key in REQUIRED_PRICES:
        value = clean.get(key)
        if isinstance(value, bool):
            raise ValueError(f"{key} must be numeric")
        try:
            clean[key] = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{key} must be numeric") from exc
    if clean["high"] < max(clean["open"], clean["close"], clean["low"]):
        raise ValueError("high is inconsistent with OHLC")
    if clean["low"] > min(clean["open"], clean["close"], clean["high"]):
        raise ValueError("low is inconsistent with OHLC")
    for key in ("volume", "ema20"):
        if clean.get(key) is not None:
            try:
                clean[key] = float(clean[key])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{key} must be numeric or null") from exc
    return clean


def atomic_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=path.parent) as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        temp_name = handle.name
    os.replace(temp_name, path)


class BarStore:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.root = Path(config["output_dir"])
        self.bars_dir = self.root / "bars"
        self.briefs_dir = self.root / "briefs"
        self.state_dir = self.root / "state"
        for directory in (self.bars_dir, self.briefs_dir, self.root / "logs", self.root / "context", self.state_dir):
            directory.mkdir(parents=True, exist_ok=True)
        self.state_path = self.state_dir / "session.json"
        if not self.state_path.exists():
            atomic_json(self.state_path, {"active": False, "started_at": None, "stopped_at": None})

    def state(self) -> dict[str, Any]:
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"active": False, "started_at": None, "stopped_at": None}

    def set_active(self, active: bool) -> dict[str, Any]:
        state = self.state()
        now = datetime.now(timezone.utc).isoformat()
        state["active"] = active
        state["started_at" if active else "stopped_at"] = now
        if active:
            state["stopped_at"] = None
        atomic_json(self.state_path, state)
        return state

    def recent(self) -> list[dict[str, Any]]:
        path = self.bars_dir / "recent-bars.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def save(self, payload: dict[str, Any]) -> dict[str, Any]:
        record = {
            "received_at": datetime.now(timezone.utc).isoformat(),
            "source": "tradingview",
            "bar": validate_bar(payload),
        }
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        history = self.bars_dir / f"bars-{day}.jsonl"
        with history.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        bars = self.recent()
        identity = str(record["bar"].get("time_close") or record["bar"].get("bar_index") or record["received_at"])
        previous = ""
        if bars:
            previous = str(bars[-1].get("time_close") or bars[-1].get("bar_index") or "")
        if identity != previous:
            bars.append(record["bar"])
        bars = bars[-int(self.config["recent_bar_limit"]):]
        atomic_json(self.bars_dir / "recent-bars.json", bars)
        atomic_json(self.bars_dir / "latest-bar.json", record)
        if self.state().get("active"):
            (self.briefs_dir / "latest.md").write_text(self.render_brief(record["bar"]), encoding="utf-8")
        return record

    @staticmethod
    def render_brief(bar: dict[str, Any]) -> str:
        body = abs(bar["close"] - bar["open"])
        span = bar["high"] - bar["low"]
        body_pct = body / span if span > 0 else 0.0
        direction = "bull" if bar["close"] > bar["open"] else "bear" if bar["close"] < bar["open"] else "doji"
        return (
            "# Latest confirmed bar\n\n"
            f"- Instrument: {bar.get('exchange', '')}:{bar.get('symbol', '')}\n"
            f"- Timeframe: {bar.get('timeframe', '')}\n"
            f"- Session bar count: {bar.get('session_bar_count', 'n/a')}\n"
            f"- OHLC: {bar['open']} / {bar['high']} / {bar['low']} / {bar['close']}\n"
            f"- EMA20: {bar.get('ema20', 'n/a')}\n"
            f"- Objective bar direction: {direction}\n"
            f"- Body/range: {body_pct:.1%}\n\n"
            "Contextual Al Brooks classification must be performed by the assistant.\n"
        )


def make_handler(store: BarStore, secret: str):
    class Handler(BaseHTTPRequestHandler):
        def send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urlparse(self.path).path.rstrip("/")
            if path == "/health":
                self.send_json(200, {"ok": True, "service": "price-action-webhook", **store.state()})
            elif path == "/status":
                self.send_json(200, {"ok": True, **store.state()})
            elif path == "/bars":
                self.send_json(200, store.recent())
            elif path == "/latest-brief":
                brief = store.briefs_dir / "latest.md"
                if not brief.exists():
                    self.send_json(404, {"ok": False, "error": "no active-session brief yet"})
                else:
                    body = brief.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/markdown; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
            else:
                self.send_json(404, {"ok": False, "error": "not found"})

        def do_POST(self) -> None:
            path = urlparse(self.path).path.rstrip("/")
            if path in {"/start", "/stop"}:
                state = store.set_active(path == "/start")
                self.send_json(200, {"ok": True, **state})
                return
            if path not in {"", "/webhook", "/tv"}:
                self.send_json(404, {"ok": False, "error": "not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                if secret and payload.get("secret") != secret:
                    self.send_json(403, {"ok": False, "error": "invalid secret"})
                    return
                record = store.save(payload)
                self.send_json(200, {"ok": True, "received_at": record["received_at"]})
            except (ValueError, json.JSONDecodeError) as exc:
                self.send_json(400, {"ok": False, "error": str(exc)})

        def log_message(self, fmt: str, *args: Any) -> None:
            print(f"{self.client_address[0]} - {fmt % args}")

    return Handler


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    store = BarStore(config)
    server = ThreadingHTTPServer((config["host"], int(config["port"])), make_handler(store, config["webhook_secret"]))
    print(f"Listening on http://{config['host']}:{config['port']}")
    print(f"Data directory: {store.root}")
    server.serve_forever()


if __name__ == "__main__":
    main()
