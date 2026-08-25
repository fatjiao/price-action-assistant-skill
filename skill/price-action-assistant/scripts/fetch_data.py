"""Fetch one TradingView TA snapshot using explicit market parameters."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone


def interval_value(name: str, interval_class):
    mapping = {
        "1m": interval_class.INTERVAL_1_MINUTE,
        "3m": interval_class.INTERVAL_3_MINUTES,
        "5m": interval_class.INTERVAL_5_MINUTES,
        "15m": interval_class.INTERVAL_15_MINUTES,
        "30m": interval_class.INTERVAL_30_MINUTES,
        "1h": interval_class.INTERVAL_1_HOUR,
        "4h": interval_class.INTERVAL_4_HOURS,
        "1d": interval_class.INTERVAL_1_DAY,
    }
    if name not in mapping:
        raise ValueError(f"Unsupported timeframe: {name}")
    return mapping[name]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("symbol")
    parser.add_argument("exchange")
    parser.add_argument("screener")
    parser.add_argument("timeframe")
    args = parser.parse_args()
    try:
        from tradingview_ta import Interval, TA_Handler
        handler = TA_Handler(
            symbol=args.symbol,
            exchange=args.exchange,
            screener=args.screener,
            interval=interval_value(args.timeframe, Interval),
            timeout=10,
        )
        analysis = handler.get_analysis()
        values = analysis.indicators
        now = int(datetime.now(timezone.utc).timestamp() * 1000)
        result = {
            "symbol": args.symbol,
            "exchange": args.exchange,
            "timeframe": args.timeframe,
            "time": now,
            "time_close": now,
            "open": values.get("open"),
            "high": values.get("high"),
            "low": values.get("low"),
            "close": values.get("close"),
            "volume": values.get("volume"),
            "ema20": values.get("EMA20"),
            "source": "tradingview_ta_snapshot",
        }
    except Exception as exc:
        result = {"error": str(exc)}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
