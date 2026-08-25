"""Read-only IB/TWS completed-bar bridge for the Price Action Assistant."""

from __future__ import annotations

import argparse
import json
import logging
import signal
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from zoneinfo import ZoneInfo


LOG = logging.getLogger("ib-bar-bridge")


def _as_utc(value: datetime | str) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def assign_exchange_day_counts(
    bars: list[dict[str, Any]], timezone_name: str
) -> list[dict[str, Any]]:
    zone = ZoneInfo(timezone_name)
    counters: dict[date, int] = {}
    result = []
    for original in sorted(bars, key=lambda item: _as_utc(item["timestamp"])):
        bar = dict(original)
        exchange_date = _as_utc(bar["timestamp"]).astimezone(zone).date()
        counters[exchange_date] = counters.get(exchange_date, 0) + 1
        bar["session_bar_count"] = counters[exchange_date]
        bar["session_date"] = exchange_date.isoformat()
        result.append(bar)
    return result


def completed_bars(bars: Iterable[Any], has_live_tail: bool = True) -> list[Any]:
    rows = list(bars)
    return rows[:-1] if has_live_tail and rows else rows


def _json_bar(bar: dict[str, Any]) -> dict[str, Any]:
    row = dict(bar)
    row["timestamp"] = _as_utc(row["timestamp"]).isoformat().replace("+00:00", "Z")
    return row


def persist_bars(output_dir: Path, symbol: str, bars: list[dict[str, Any]], recent_limit: int) -> int:
    symbol_dir = output_dir / "bars" / symbol
    symbol_dir.mkdir(parents=True, exist_ok=True)
    recent_path = symbol_dir / "recent-bars.json"
    by_timestamp: dict[str, dict[str, Any]] = {}
    needs_rewrite = False
    for day_path in sorted(symbol_dir.glob("bars-*.jsonl")):
        for line in day_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            needs_rewrite = needs_rewrite or row["timestamp"] in by_timestamp
            by_timestamp[row["timestamp"]] = row
    added = 0
    new_rows: list[dict[str, Any]] = []
    for raw in bars:
        row = _json_bar(raw)
        stamp = row["timestamp"]
        if stamp in by_timestamp:
            if by_timestamp[stamp] != row:
                by_timestamp[stamp] = row
                needs_rewrite = True
            continue
        by_timestamp[stamp] = row
        new_rows.append(row)
        added += 1
    if needs_rewrite:
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in sorted(by_timestamp.values(), key=lambda item: item["timestamp"]):
            grouped.setdefault(row["timestamp"][:10], []).append(row)
        for day, rows in grouped.items():
            content = "".join(
                json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
                for row in rows
            )
            (symbol_dir / f"bars-{day}.jsonl").write_text(content, encoding="utf-8")
    else:
        for row in new_rows:
            day_path = symbol_dir / f"bars-{row['timestamp'][:10]}.jsonl"
            with day_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    recent = sorted(by_timestamp.values(), key=lambda row: row["timestamp"])[-recent_limit:]
    recent_path.write_text(json.dumps(recent, ensure_ascii=False, indent=2), encoding="utf-8")
    return added


def persist_live_bar(output_dir: Path, symbol: str, bar: dict[str, Any]) -> None:
    symbol_dir = output_dir / "bars" / symbol
    symbol_dir.mkdir(parents=True, exist_ok=True)
    row = _json_bar(bar)
    row["confirmed"] = False
    row["received_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    path = symbol_dir / "live-bar.json"
    temporary = symbol_dir / "live-bar.json.tmp"
    temporary.write_text(json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def _normalize_ib_bar(
    bar: Any, symbol: str, exchange: str, timeframe: str, confirmed: bool = True
) -> dict[str, Any]:
    return {
        "timestamp": _as_utc(bar.date),
        "symbol": symbol,
        "exchange": exchange,
        "timeframe": timeframe,
        "open": float(bar.open),
        "high": float(bar.high),
        "low": float(bar.low),
        "close": float(bar.close),
        "volume": float(bar.volume),
        "source": "interactive_brokers",
        "confirmed": confirmed,
    }


def _expiry_key(contract: Any) -> str:
    raw = contract.lastTradeDateOrContractMonth or "99999999"
    return raw[:8] if len(raw) >= 8 else raw[:6] + "99"


class IBBarBridge:
    def __init__(self, config: dict[str, Any], selected_symbols: set[str] | None = None):
        self.config = config
        self.output_dir = Path(config["output_dir"]).expanduser().resolve()
        self.markets = [
            market for market in config["markets"]
            if not selected_symbols or market["symbol"] in selected_symbols
        ]
        if not self.markets:
            raise ValueError("No configured markets matched --symbols")
        self.ib = None
        self.subscriptions: list[Any] = []
        self.running = True

    def _status(self, state: str, **extra: Any) -> None:
        path = self.output_dir / "state" / "ib-bridge.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "state": state,
            "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "symbols": [market["symbol"] for market in self.markets],
            **extra,
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def connect(self) -> None:
        from ib_insync import IB

        settings = self.config["ib"]
        if settings.get("readonly") is not True:
            raise ValueError("IB bridge requires ib.readonly=true")
        client_id = int(settings.get("client_id", 92))
        if client_id == 0:
            raise ValueError("IB bridge refuses client_id=0 because it can bind manual orders")
        self.ib = IB()
        # IB.connect() automatically requests positions, account updates and
        # executions during synchronization, even in readonly mode. Connect
        # the underlying market-data client directly to avoid every account
        # and order endpoint.
        self.ib.wrapper.clientId = client_id
        self.ib.client.connect(
            settings.get("host", "127.0.0.1"),
            int(settings.get("port", 7496)),
            clientId=client_id,
            timeout=float(settings.get("connect_timeout_seconds", 15)),
        )
        wait_seconds = float(settings.get("market_data_startup_wait_seconds", 3))
        if wait_seconds:
            self.ib.sleep(wait_seconds)
        self._status("connected", port=int(settings.get("port", 7496)), readonly=True)

    def qualify(self, market: dict[str, Any]) -> Any:
        from ib_insync import Forex, Future

        if market["sec_type"] == "CASH":
            contract = Forex(market.get("pair", market["symbol"]), exchange=market["exchange"])
            qualified = self.ib.qualifyContracts(contract)
        else:
            probe = Future(
                symbol=market["ib_symbol"],
                exchange=market["exchange"],
                currency=market["currency"],
                tradingClass=market.get("trading_class", ""),
            )
            details = self.ib.reqContractDetails(probe)
            today_key = datetime.now(timezone.utc).strftime("%Y%m%d")
            contracts = [detail.contract for detail in details if _expiry_key(detail.contract) >= today_key]
            if not contracts:
                raise RuntimeError(f"No non-expired IB futures contract for {market['symbol']}")
            contracts.sort(key=_expiry_key)
            qualified = self.ib.qualifyContracts(contracts[0])
        if not qualified:
            raise RuntimeError(f"IB could not qualify {market['symbol']}")
        return qualified[0]

    def _process(self, market: dict[str, Any], bars: Iterable[Any], has_live_tail: bool) -> int:
        normalized = [
            _normalize_ib_bar(bar, market["symbol"], market["exchange"], market["timeframe"])
            for bar in completed_bars(bars, has_live_tail)
        ]
        counted = assign_exchange_day_counts(normalized, market["timezone"])
        return persist_bars(
            self.output_dir,
            market["symbol"],
            counted,
            int(self.config.get("recent_bar_limit", 100)),
        )

    def _process_live(self, market: dict[str, Any], bars: Iterable[Any]) -> None:
        retained = list(bars)
        if not retained:
            return
        normalized = [
            _normalize_ib_bar(
                bar,
                market["symbol"],
                market["exchange"],
                market["timeframe"],
                confirmed=index < len(retained) - 1,
            )
            for index, bar in enumerate(retained)
        ]
        counted = assign_exchange_day_counts(normalized, market["timezone"])
        persist_live_bar(self.output_dir, market["symbol"], counted[-1])

    def subscribe(self) -> dict[str, int]:
        totals = {}
        for market in self.markets:
            contract = self.qualify(market)
            bars = self.ib.reqHistoricalData(
                contract,
                endDateTime="",
                durationStr=market.get("duration", "2 D"),
                barSizeSetting=market.get("bar_size", "5 mins"),
                whatToShow=market.get("what_to_show", "TRADES"),
                useRTH=bool(market.get("use_rth", False)),
                formatDate=2,
                keepUpToDate=True,
                timeout=30,
            )
            totals[market["symbol"]] = self._process(market, bars, has_live_tail=True)
            self._process_live(market, bars)

            def on_update(updated_bars: Any, has_new_bar: bool, selected=market) -> None:
                if has_new_bar and len(updated_bars) >= 2:
                    # Recount the retained history so the new bar continues the
                    # session ordinal instead of restarting from one.
                    added = self._process(selected, updated_bars, has_live_tail=True)
                    if added:
                        LOG.info("%s: stored completed bar", selected["symbol"])
                self._process_live(selected, updated_bars)

            bars.updateEvent += on_update
            self.subscriptions.append(bars)
            LOG.info("%s -> %s (conId=%s)", market["symbol"], contract.localSymbol, contract.conId)
        self._status("subscribed", initial_bars_added=totals, readonly=True)
        return totals

    def stop(self, *_: Any) -> None:
        self.running = False

    def close(self) -> None:
        if self.ib and self.ib.isConnected():
            self.ib.disconnect()
        self._status("stopped", readonly=True)


def load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    for key in ("output_dir", "ib", "markets"):
        if key not in config:
            raise ValueError(f"Missing configuration key: {key}")
    return config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--symbols", nargs="*", help="Configured symbols to subscribe to")
    parser.add_argument("--once", action="store_true", help="Fetch initial completed bars and exit")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level.upper()), format="%(asctime)s %(levelname)s %(message)s")
    config = load_config(args.config)
    selected = set(args.symbols) if args.symbols else None
    active: list[IBBarBridge | None] = [None]
    stop_requested = [False]

    def request_stop(*_: Any) -> None:
        stop_requested[0] = True
        if active[0]:
            active[0].stop()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    retry_seconds = float(config["ib"].get("reconnect_seconds", 5))
    while not stop_requested[0]:
        bridge = IBBarBridge(config, selected)
        active[0] = bridge
        failed = False
        try:
            bridge.connect()
            totals = bridge.subscribe()
            LOG.info("Initial completed bars added: %s", totals)
            if args.once:
                return 0
            while bridge.running and bridge.ib.isConnected():
                bridge.ib.sleep(1)
        except Exception as exc:
            failed = True
            bridge._status("error", error=str(exc), readonly=True)
            LOG.exception("Bridge failed")
        finally:
            bridge.close()
        if args.once:
            return 1 if failed else 0
        if not stop_requested[0]:
            LOG.warning("TWS connection lost; reconnecting in %.1f seconds", retry_seconds)
            time.sleep(max(1, min(retry_seconds, 60)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
