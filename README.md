# Price Action Assistant

[![tests](https://github.com/fatjiao/price-action-assistant-skill/actions/workflows/tests.yml/badge.svg)](https://github.com/fatjiao/price-action-assistant-skill/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A portable Codex skill for Al Brooks-style price-action analysis with authenticated TradingView history/live bars and an optional read-only Interactive Brokers fallback.

It can analyze chart structure, build conditional scenarios, review trades, explain price-action concepts, and monitor both completed and forming bars. It does **not** place, modify, or cancel orders.

> 中文简介：这是一个面向主观价格行为交易者的 Codex Skill。默认通过已登录的 TradingView 会话读取历史K线和正在形成的K线，IB Gateway/TWS 作为可选后备；交易执行始终由用户手动完成。

## What it does

- Interprets trends, trading ranges, breakouts, pullbacks, and failed breakouts
- Recognizes common structures such as H1/H2, L1/L2, wedges, double tops/bottoms, breakout pullbacks, and barbwire
- Produces bullish, bearish, and no-trade scenarios instead of a single directional prediction
- Includes the latest forming bar alongside confirmed historical bars
- Counts bars from `00:00` in each market's configured exchange timezone
- Stores deduplicated 5-minute bar history locally
- Uses the user's TradingView exchange entitlements through a local authenticated session
- Keeps TradingView cookies and short-lived quote tokens outside the repository
- Supports an optional read-only TWS or IB Gateway bridge
- Supports futures and FX symbol profiles

The example configuration includes `MNQ`, `MES`, `MHI`, `GC`, `EURUSD`, and `ZB`.

> 中文要点：当前监控品种为 MNQ、MES、MHI、GC、EURUSD、ZB。未完成K线标记为 `confirmed: false`；Bar Count 按交易所当地时间每日00:00重新计数。行情是否实时取决于你的 TradingView 交易所订阅。

## Requirements

- Python 3.11 or newer
- Codex
- A TradingView account and a locally saved authenticated session
- TradingView exchange-data entitlements for feeds that are not real-time by default
- TWS or IB Gateway with API access enabled only for the optional IB bridge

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

Restart Codex after installation. The default TradingView collector supports `MNQ`, `MES`, `MHI`, `GC`, `EURUSD`, and `ZB` without editing contract definitions.

> 中文提示：安装完成后需要重启 Codex。只有使用IB后备方案时，才需要在 `PriceAction/config.json` 中核对IB端口和合约设置。

## TradingView login and data setup

This skill reads the session file created by [mikeh-22/tradingview-mcp](https://github.com/mikeh-22/tradingview-mcp). Keep that project on the Desktop so the default session path is:

```text
~/Desktop/tradingview-mcp/.tv_session.json
```

Build it and complete one interactive login:

```powershell
cd "$HOME\Desktop"
git clone https://github.com/mikeh-22/tradingview-mcp.git
cd tradingview-mcp
npm ci
npm run build
npm run login:interactive
```

Complete TradingView sign-in and two-factor authentication only in the browser window. Never paste a password, cookie, `sessionid`, or quote token into Codex or commit `.tv_session.json` to GitHub.

Test authenticated 5-minute bars:

```powershell
python "$HOME\.codex\skills\price-action-assistant\scripts\tradingview_ws.py" `
  --once --local-symbol MES --bars 300
```

Use `--session-file <path>` when the session is stored elsewhere. Authentication failures are reported explicitly; the collector never silently falls back to delayed public data. Use `--anonymous` only when delayed/public data is intentional.

> 中文说明：首次使用需要在弹出的浏览器里完成TradingView登录和两步验证。登录文件属于敏感凭据，不要上传、截图或发送给别人。GC、ZB等品种是否延迟，以你自己的TradingView行情权限为准。

## Use it with natural language

Once installed, you can talk to the skill directly:

```text
开始监控 MHI 的5分钟K线。
分析最新的 MHI 行情，把未完成K线也算进去。
分析今天的 MES 行情，从芝加哥时间零点开始计数。
比较 MNQ、MES、MHI、GC、EURUSD 和 ZB 的当前结构。
制定多头、空头和不交易三种情景。
复盘我刚完成的交易。
用 H2 入场和失败突破考我一道题。
```

English requests work as well:

```text
Start monitoring MHI 5-minute bars.
Analyze the latest MHI market, including the current forming bar.
Analyze today's MES session with exchange-local bar counting.
Create bullish, bearish, and no-trade scenarios.
Review my completed trade.
Quiz me on H2 entries and failed breakouts.
```

The skill answers in Chinese by default unless you ask for another language.

## Optional Interactive Brokers fallback

TradingView is the default source. Use this section only when you deliberately want the read-only IB bridge.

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

> 中文提示：IB方案不是默认数据源。如果使用它，先确认TWS/Gateway已登录、API Socket已开启、端口一致，并检查行情权限。

## Local data

Market data is written to:

```text
~/Desktop/PriceAction/bars/<SYMBOL>/
```

| File | Purpose |
| --- | --- |
| `recent-bars.json` | Recent confirmed bars used for current analysis |
| `bars-YYYY-MM-DD.jsonl` | Deduplicated history produced by the IB/webhook bridge |
| `live-bar.json` | Current forming bar with `confirmed: false` |

Bar Count resets at `00:00` in the configured exchange timezone. Market closures do not create synthetic bars. Because EURUSD has no single centralized exchange, the sample configuration uses New York time as an operational convention.

## Data-source notes and troubleshooting

- `MNQ`, `MES`, `MHI`, and `EURUSD` can be real-time when the logged-in TradingView account has the corresponding feed.
- `GC` and `ZB` may remain delayed if the account does not include their exchange subscriptions.
- A forming bar is observation only. It cannot confirm a breakout, reversal, signal bar, or Always-In change before close.
- If TradingView login expires, rerun `npm run login:interactive` in `~/Desktop/tradingview-mcp`.
- If the WebSocket disconnects, retry once after a short pause. Persistent failures are stale-data conditions, not current market evidence.

> 中文排查：先看数据时间，再看价格。连接成功不代表一定实时；程序显示的延迟应与你自己的TradingView图表一致。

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
- Add persistent TradingView connections with reconnect, token refresh, and gap recovery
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
