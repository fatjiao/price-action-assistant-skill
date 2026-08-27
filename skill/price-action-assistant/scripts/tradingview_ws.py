#!/usr/bin/env python3
"""Read chart bars from TradingView's unofficial internal WebSocket protocol.

This client is read-only. It does not place orders, create alerts, or require a
TradingView password. The protocol is not a public API and may change.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import string
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


PUBLIC_WS_URL = "wss://data.tradingview.com/socket.io/websocket"
AUTHENTICATED_WS_URL = "wss://prodata.tradingview.com/socket.io/websocket"
DEFAULT_SESSION_FILE = Path.home() / "Desktop" / "tradingview-mcp" / ".tv_session.json"
MARKETS = {
    "MNQ": ("CME_MINI:MNQ1!", "America/Chicago"),
    "MES": ("CME_MINI:MES1!", "America/Chicago"),
    "MHI": ("HKEX:MHI1!", "Asia/Hong_Kong"),
    "GC": ("COMEX:GC1!", "America/New_York"),
    "EURUSD": ("FX:EURUSD", "America/New_York"),
    "ZB": ("CBOT:ZB1!", "America/Chicago"),
}


def load_tradingview_cookies(session_file: Path) -> dict[str, str]:
    data = json.loads(session_file.read_text(encoding="utf-8"))
    cookies = {
        str(item.get("key")): str(item.get("value"))
        for item in data.get("cookies", [])
        if item.get("key") and item.get("value")
    }
    if not cookies.get("sessionid") or not cookies.get("sessionid_sign"):
        raise ValueError(f"TradingView session is incomplete: {session_file}")
    return cookies


def exchange_quote_token(session_id: str, timeout: float = 20.0) -> str:
    request = urllib.request.Request(
        "https://www.tradingview.com/quote_token/",
        data=urllib.parse.urlencode({"grabSession": "true"}).encode("ascii"),
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Cookie": f"sessionid={session_id}",
            "Origin": "https://www.tradingview.com",
            "Referer": "https://www.tradingview.com/",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        token = json.loads(response.read().decode("utf-8"))
    if not isinstance(token, str) or not token:
        raise ValueError("TradingView returned an invalid quote token")
    return token


def frame_payload(payload: str) -> str:
    return f"~m~{len(payload.encode('utf-8'))}~m~{payload}"


def parse_frames(data: str | bytes) -> list[str]:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    messages: list[str] = []
    cursor = 0
    marker = b"~m~"
    while cursor < len(raw):
        start = raw.find(marker, cursor)
        if start < 0:
            break
        length_end = raw.find(marker, start + len(marker))
        if length_end < 0:
            break
        try:
            length = int(raw[start + len(marker) : length_end])
        except ValueError:
            cursor = length_end + len(marker)
            continue
        body_start = length_end + len(marker)
        body_end = body_start + length
        if body_end > len(raw):
            break
        messages.append(raw[body_start:body_end].decode("utf-8"))
        cursor = body_end
    return messages


def command(method: str, *params: Any) -> str:
    payload = json.dumps({"m": method, "p": list(params)}, separators=(",", ":"))
    return frame_payload(payload)


def session_id(prefix: str) -> str:
    suffix = "".join(random.choices(string.ascii_lowercase, k=12))
    return f"{prefix}_{suffix}"


def symbol_payload(symbol: str) -> str:
    details = {
        "symbol": symbol,
        "adjustment": "splits",
        "session": "regular",
    }
    return "=" + json.dumps(details, separators=(",", ":"))


def extract_bars(message: dict[str, Any], symbol: str) -> list[dict[str, Any]]:
    if message.get("m") != "timescale_update":
        return []
    params = message.get("p") or []
    if len(params) < 2 or not isinstance(params[1], dict):
        return []
    result: list[dict[str, Any]] = []
    for series in params[1].values():
        if not isinstance(series, dict):
            continue
        for point in series.get("s", []):
            values = point.get("v", []) if isinstance(point, dict) else []
            if len(values) < 6 or values[0] is None:
                continue
            try:
                result.append(
                    {
                        "timestamp": int(float(values[0])),
                        "open": float(values[1]),
                        "high": float(values[2]),
                        "low": float(values[3]),
                        "close": float(values[4]),
                        "volume": float(values[5] or 0),
                        "tradingview_symbol": symbol,
                    }
                )
            except (TypeError, ValueError):
                continue
    return result


def merge_bars(existing: dict[int, dict[str, Any]], incoming: list[dict[str, Any]]) -> None:
    for bar in incoming:
        existing[int(bar["timestamp"])] = bar


def prepare_storage(
    bars: list[dict[str, Any]], symbol: str, exchange_timezone: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not bars:
        raise ValueError("No bars received")
    tz = ZoneInfo(exchange_timezone)
    ordered = sorted(bars, key=lambda item: int(item["timestamp"]))
    counters: dict[str, int] = {}
    prepared: list[dict[str, Any]] = []
    for source in ordered:
        epoch = int(source["timestamp"])
        instant = datetime.fromtimestamp(epoch, timezone.utc)
        session_date = instant.astimezone(tz).date().isoformat()
        counters[session_date] = counters.get(session_date, 0) + 1
        item = dict(source)
        item.update(
            {
                "symbol": symbol,
                "timestamp": instant.isoformat().replace("+00:00", "Z"),
                "timestamp_epoch": epoch,
                "session_date": session_date,
                "session_bar_count": counters[session_date],
                "exchange_timezone": exchange_timezone,
                "source": "tradingview_internal_websocket",
            }
        )
        prepared.append(item)
    confirmed = prepared[:-1]
    for item in confirmed:
        item["confirmed"] = True
    live = prepared[-1]
    live["confirmed"] = False
    live["received_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    return confirmed, live


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp_path, path)


def persist_snapshot(
    data_root: Path,
    symbol: str,
    bars: list[dict[str, Any]],
    exchange_timezone: str,
    recent_limit: int = 500,
) -> dict[str, Any]:
    confirmed, live = prepare_storage(bars, symbol, exchange_timezone)
    symbol_dir = data_root / "bars" / symbol
    atomic_json(symbol_dir / "recent-bars.json", confirmed[-recent_limit:])
    atomic_json(symbol_dir / "live-bar.json", live)
    status = {
        "symbol": symbol,
        "tradingview_symbol": bars[-1].get("tradingview_symbol"),
        "confirmed_bars": len(confirmed),
        "latest_confirmed": confirmed[-1]["timestamp"] if confirmed else None,
        "live_bar": live["timestamp"],
        "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    atomic_json(data_root / "state" / "tradingview-ws.json", status)
    return status


class TradingViewChartClient:
    def __init__(self, timeout: float = 20.0, session_file: Path | None = None) -> None:
        self.timeout = timeout
        self.session_file = session_file
        self.cookies: dict[str, str] = {}
        self.auth_token = "unauthorized_user_token"
        self.ws = None

    def connect(self) -> None:
        import websocket

        ws_url = PUBLIC_WS_URL
        origin = "https://data.tradingview.com"
        host = "data.tradingview.com"
        cookie_header = ""
        if self.session_file:
            self.cookies = load_tradingview_cookies(self.session_file)
            self.auth_token = exchange_quote_token(self.cookies["sessionid"], self.timeout)
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            ws_url = (
                f"{AUTHENTICATED_WS_URL}?from=chart%2F"
                f"&date={urllib.parse.quote(now)}&type=chart"
            )
            origin = "https://www.tradingview.com"
            host = "prodata.tradingview.com"
            cookie_header = "; ".join(f"{key}={value}" for key, value in self.cookies.items())

        self.ws = websocket.create_connection(
            ws_url,
            timeout=self.timeout,
            origin=origin,
            cookie=cookie_header,
            host=host,
            header=[
                "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
            ],
            suppress_origin=False,
        )

    def send(self, method: str, *params: Any) -> None:
        if self.ws is None:
            raise RuntimeError("WebSocket is not connected")
        self.ws.send(command(method, *params))

    def wait_until_ready(self) -> None:
        if self.ws is None:
            raise RuntimeError("WebSocket is not connected")
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            raw = self.ws.recv()
            for payload in parse_frames(raw):
                if payload.startswith("~h~"):
                    self.ws.send(frame_payload(payload))
                    continue
                try:
                    message = json.loads(payload)
                except json.JSONDecodeError:
                    continue
                if isinstance(message, dict) and message.get("session_id"):
                    return
        raise TimeoutError("TradingView did not initialize the WebSocket session")

    def fetch(self, symbol: str, timeframe: str, count: int) -> list[dict[str, Any]]:
        self.connect()
        chart_session = session_id("cs")
        bars: dict[int, dict[str, Any]] = {}
        try:
            self.wait_until_ready()
            self.send("set_auth_token", self.auth_token)
            self.send("chart_create_session", chart_session, "")
            self.send("resolve_symbol", chart_session, "symbol_1", symbol_payload(symbol))
            self.send("create_series", chart_session, "s1", "s1", "symbol_1", timeframe, count, "")

            deadline = time.monotonic() + self.timeout
            completed = False
            while time.monotonic() < deadline and not completed:
                raw = self.ws.recv()
                for payload in parse_frames(raw):
                    if payload.startswith("~h~"):
                        self.ws.send(frame_payload(payload))
                        continue
                    try:
                        message = json.loads(payload)
                    except json.JSONDecodeError:
                        continue
                    if message.get("m") in {"critical_error", "protocol_error", "series_error"}:
                        raise RuntimeError(json.dumps(message, ensure_ascii=False))
                    merge_bars(bars, extract_bars(message, symbol))
                    if message.get("m") == "series_completed":
                        completed = True
            if not bars:
                raise RuntimeError(f"TradingView returned no bars for {symbol}")
            return [bars[key] for key in sorted(bars)]
        finally:
            if self.ws is not None:
                self.ws.close()
                self.ws = None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbol", help="TradingView EXCHANGE:TICKER; inferred for known markets")
    parser.add_argument("--local-symbol", default="MHI", choices=sorted(MARKETS))
    parser.add_argument("--timeframe", default="5")
    parser.add_argument("--bars", type=int, default=300)
    parser.add_argument("--timeout", type=float, default=25)
    parser.add_argument("--timezone", help="Exchange timezone; inferred for known markets")
    parser.add_argument("--session-file", type=Path, default=DEFAULT_SESSION_FILE)
    parser.add_argument("--anonymous", action="store_true", help="Use public/delayed data")
    parser.add_argument(
        "--data-root", type=Path, default=Path.home() / "Desktop" / "PriceAction"
    )
    parser.add_argument("--once", action="store_true", help="Fetch one snapshot and exit")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        default_symbol, default_timezone = MARKETS[args.local_symbol]
        tv_symbol = args.symbol or default_symbol
        exchange_timezone = args.timezone or default_timezone
        bars = TradingViewChartClient(
            timeout=args.timeout,
            session_file=None if args.anonymous else args.session_file,
        ).fetch(
            tv_symbol, args.timeframe, args.bars
        )
        status = persist_snapshot(
            args.data_root, args.local_symbol, bars, exchange_timezone, recent_limit=args.bars
        )
        print(json.dumps({"ok": True, **status}, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
