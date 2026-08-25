# Price Action Assistant

[![tests](https://github.com/fatjiao/price-action-assistant-skill/actions/workflows/tests.yml/badge.svg)](https://github.com/fatjiao/price-action-assistant-skill/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A portable Codex skill for Al Brooks-style price-action analysis and read-only market monitoring through Interactive Brokers.

It can analyze chart structure, build conditional scenarios, review trades, explain price-action concepts, and monitor both completed and forming bars. It does **not** place, modify, or cancel orders.

> 中文简介：这是一个面向主观价格行为交易者的 Codex Skill。它通过 IB Gateway/TWS 接收行情，结合 Al Brooks 风格的框架进行分析；交易执行始终由用户手动完成。

## What it does

- Interprets trends, trading ranges, breakouts, pullbacks, and failed breakouts
- Recognizes common structures such as H1/H2, L1/L2, wedges, double tops/bottoms, breakout pullbacks, and barbwire
- Produces bullish, bearish, and no-trade scenarios instead of a single directional prediction
- Includes the latest forming bar alongside confirmed historical bars
- Counts bars from `00:00` in each market's configured exchange timezone
- Stores deduplicated 5-minute bar history locally
- Reconnects to TWS or IB Gateway when the market-data connection is interrupted
- Supports futures and FX symbol profiles

The example configuration includes `MNQ`, `MES`, `MHI`, `GC`, `EURUSD`, and `MWN`.

> 中文要点：未完成K线会标记为 `confirmed: false`；Bar Count 按各品种配置的交易所时区在每日零点重新计数，不按电脑本地时间计算。

## Requirements

- Python 3.11 or newer
- Codex
- TWS or IB Gateway with API access enabled (only required for IB market data)
- The appropriate Interactive Brokers market-data permissions for the symbols you monitor

## Installation

Clone the repository and install its Python dependencies:

```powershell
git clone https://github.com/fatjiao/price-action-assistant-skill.git
cd price-action-assistant-skill
python -m pip install -r requirements.txt
```

Copy the skill into your Codex skills directory:

```powershell
$skillHome = Join-Path $HOME '.codex\skills\price-action-assistant'
New-Item -ItemType Directory -Force -Path $skillHome | Out-Null
Copy-Item -Recurse -Force '.\skill\price-action-assistant\*' $skillHome
```

Create a local data directory and configuration file:

```powershell
$dataHome = Join-Path $HOME 'Desktop\PriceAction'
New-Item -ItemType Directory -Force -Path $dataHome | Out-Null
Copy-Item '.\skill\price-action-assistant\config.example.json' `
  (Join-Path $dataHome 'config.json')
```

Restart Codex after installation. Then edit `~/Desktop/PriceAction/config.json` to match your TWS/Gateway port, contract definitions, exchange timezones, and available data permissions.

> 中文提示：安装完成后需要重启 Codex。配置文件位于桌面的 `PriceAction/config.json`，请先核对 IB 端口、合约月份、交易所和行情权限。

## Use it with natural language

Once installed, you can talk to the skill directly:

```text
开始监控 MHI 的5分钟K线。
分析最新的 MHI 行情，把未完成K线也算进去。
制定多头、空头和不交易三种情景。
复盘我刚完成的交易。
用 H2 入场和失败突破考我一道题。
```

English requests work as well:

```text
Start monitoring MHI 5-minute bars.
Analyze the latest MHI market, including the current forming bar.
Create bullish, bearish, and no-trade scenarios.
Review my completed trade.
Quiz me on H2 entries and failed breakouts.
```

The skill answers in Chinese by default unless you ask for another language.

## Test the IB connection

Common default ports are:

| Application | Live | Paper |
| --- | ---: | ---: |
| TWS | `7496` | `7497` |
| IB Gateway | `4001` | `4002` |

These are defaults, not guarantees. Always use the port shown in your own API settings.

Run a one-shot MHI data test:

```powershell
python "$HOME\.codex\skills\price-action-assistant\scripts\ib_bar_bridge.py" `
  --config "$HOME\Desktop\PriceAction\config.json" `
  --once --symbols MHI
```

Start continuous monitoring:

```powershell
python "$HOME\.codex\skills\price-action-assistant\scripts\ib_bar_bridge.py" `
  --config "$HOME\Desktop\PriceAction\config.json" `
  --symbols MHI
```

> 中文提示：如果连接失败，先确认 TWS/Gateway 已登录、API Socket 已开启、端口配置一致，并检查该品种是否具备行情权限。

## Local data

Market data is written to:

```text
~/Desktop/PriceAction/bars/<SYMBOL>/
```

| File | Purpose |
| --- | --- |
| `recent-bars.json` | Recent confirmed bars used for current analysis |
| `bars-YYYY-MM-DD.jsonl` | Deduplicated confirmed bar history |
| `live-bar.json` | Current forming bar with `confirmed: false` |

Bar Count resets at `00:00` in the configured exchange timezone. Market closures do not create synthetic bars. Because EURUSD has no single centralized exchange, the sample configuration uses New York time as an operational convention.

## Analysis boundaries

The assistant separates observable market structure from interpretation:

- Confirmed bars are treated as historical evidence.
- The forming bar is included but explicitly identified as incomplete.
- Scenarios are conditional and mutually exclusive where possible.
- No-trade is a valid outcome when the structure is unclear or the risk/reward is poor.
- The output is analysis, not an order instruction or performance guarantee.

> 中文说明：分析会区分“已确认事实”和“主观判断”。未完成K线可能在收盘前发生明显变化，因此相关结论应视为暂时状态。

## Run the tests

```powershell
python -m unittest discover -s tests -v
```

## Roadmap

Planned for the next release:

- Maintain 5-minute, 15-minute, and 60-minute context together
- Add prior-day high/low/close, session open, and overnight high/low
- Detect stale data, missing bars, and market-data farm disconnects
- Separate objective structure metrics from discretionary interpretation more clearly
- Build cross-timeframe scenarios instead of relying on one 5-minute signal
- Add portable install, start, stop, and status-check scripts
- Expand contract-selection and timezone tests for futures and FX
- Improve Chinese troubleshooting documentation

Later candidates include local chart rendering, optional VWAP and volatility context, structured trade-journal reviews, and a multi-market monitoring dashboard.

> 下一版重点：多周期背景、关键价位、数据完整性检查，以及更方便的安装和运行脚本。自动下单、改单和撤单不在开发计划内。

## Safety and disclaimer

This project is educational and research software. It is not investment advice and is not an automated trading system. All trades must be reviewed and executed manually. Market interpretations are uncertain and cannot guarantee future results.

The project is not affiliated with or endorsed by Al Brooks, TradingView, or Interactive Brokers.

> 风险提示：本项目不构成投资建议。任何交易决策和损失均由使用者自行承担，实盘前应先验证行情、合约、时区与配置是否正确。

## Attribution and license

Adapted in part from the MIT-licensed [WilliamYi951208/trading-assistant](https://github.com/WilliamYi951208/trading-assistant). See [NOTICE](NOTICE) and [LICENSE](LICENSE).
