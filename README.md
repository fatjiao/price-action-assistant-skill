# Price Action Assistant Skill / 价格行为分析助手

[![tests](https://github.com/fatjiao/price-action-assistant-skill/actions/workflows/tests.yml/badge.svg)](https://github.com/fatjiao/price-action-assistant-skill/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

## 项目简介 / Overview

### 中文

这是一个可移植的 Codex skill，用于 Al Brooks 风格的价格行为分析、情景计划、交易复盘、概念学习、苏格拉底式练习，以及本地 TradingView Webhook 和 Interactive Brokers 行情监控。

IB Bridge 支持期货与外汇品种配置、已完成5分钟K线存储、当前未完成K线、交易所当地午夜 Bar Counting、时间戳去重和断线重连。它不会下单、改单或撤单，并刻意避开账户、持仓、订单和成交同步。

当前示例配置包括：`MNQ`、`MES`、`MHI`、`GC`、`EURUSD` 和 `MWN`。

### English

This is a portable Codex skill for Al Brooks-style price-action analysis, scenario planning, trade review, concept learning, Socratic practice, local TradingView webhooks, and Interactive Brokers market-data monitoring.

The IB Bridge supports configurable futures and FX markets, completed 5-minute bar persistence, the current forming bar, exchange-local midnight bar counting, timestamp deduplication, and reconnects. It never places, modifies, or cancels orders and deliberately avoids account, position, order, and execution synchronization.

The example configuration currently includes `MNQ`, `MES`, `MHI`, `GC`, `EURUSD`, and `MWN`.

## 主要功能 / Features

| 中文 | English |
| --- | --- |
| 使用 Al Brooks 价格行为框架分析趋势、震荡和关键结构 | Analyze trends, trading ranges, and key structures with an Al Brooks-style framework |
| 识别 H1/H2/L1/L2、楔形、双顶/双底、突破回测和 Barbwire | Interpret H1/H2/L1/L2, wedges, double tops/bottoms, breakout pullbacks, and barbwire |
| 提供多头、空头和不交易的互斥情景计划 | Produce mutually exclusive bullish, bearish, and no-trade scenarios |
| 同时分析最近已完成K线和当前未完成K线 | Analyze both confirmed history and the current forming bar |
| 按交易所当地时间00:00重置 Bar Count | Reset Bar Count at 00:00 in each configured exchange timezone |
| 通过只读 TWS/IB Gateway API 接收行情 | Receive market data through a read-only TWS/IB Gateway API connection |
| 所有交易均由用户手动执行 | Keep all trade execution manual |

## 安装 / Installation

### 中文

需要 Python 3.11+ 和 Codex。使用 Interactive Brokers 行情时，还需要运行已启用 API 的 TWS 或 IB Gateway。

### English

Python 3.11+ and Codex are required. Interactive Brokers data also requires a running TWS or IB Gateway with API access enabled.

```powershell
git clone https://github.com/fatjiao/price-action-assistant-skill.git
cd price-action-assistant-skill
python -m pip install -r requirements.txt

$skillHome = Join-Path $HOME '.codex\skills\price-action-assistant'
New-Item -ItemType Directory -Force -Path $skillHome | Out-Null
Copy-Item -Recurse -Force '.\skill\price-action-assistant\*' $skillHome

$dataHome = Join-Path $HOME 'Desktop\PriceAction'
New-Item -ItemType Directory -Force -Path $dataHome | Out-Null
Copy-Item '.\skill\price-action-assistant\config.example.json' (Join-Path $dataHome 'config.json')
```

安装后重启 Codex，并根据本机 TWS/Gateway 端口和行情权限修改 `~/Desktop/PriceAction/config.json`。

Restart Codex after installation. Adjust `~/Desktop/PriceAction/config.json` for the local TWS/Gateway port and available market-data permissions.

## 自然语言使用 / Natural-language use

### 中文示例

```text
开始监控 MHI 的5分钟K线。
用 Al Brooks 价格行为分析最新 MHI 行情。
制定多头、空头和不交易三种情景。
复盘我刚完成的交易。
用 H2 入场和失败突破考我一道题。
```

### English examples

```text
Start monitoring MHI 5-minute bars.
Analyze the latest MHI market using Al Brooks price action.
Create bullish, bearish, and no-trade scenarios.
Review my completed trade.
Quiz me on H2 entries and failed breakouts.
```

skill 默认使用中文回答，同时支持英文请求。

The skill responds in Chinese by default and also supports English requests.

## IB 快速测试 / IB quick test

实盘 TWS 通常使用端口 `7496`，模拟盘 TWS 通常使用 `7497`。请以自己的 API 设置为准。

Live TWS normally uses port `7496`, while paper TWS normally uses `7497`. Always confirm your own API settings.

单次测试 / One-shot test:

```powershell
python "$HOME\.codex\skills\price-action-assistant\scripts\ib_bar_bridge.py" `
  --config "$HOME\Desktop\PriceAction\config.json" `
  --once --symbols MHI
```

持续监控 / Continuous monitoring:

```powershell
python "$HOME\.codex\skills\price-action-assistant\scripts\ib_bar_bridge.py" `
  --config "$HOME\Desktop\PriceAction\config.json" `
  --symbols MHI
```

## 数据文件 / Data files

数据保存在 `~/Desktop/PriceAction/bars/<SYMBOL>/`。

Data is stored under `~/Desktop/PriceAction/bars/<SYMBOL>/`.

| 文件 / File | 中文 | English |
| --- | --- | --- |
| `recent-bars.json` | 最近的已完成K线 | Recent confirmed bars |
| `bars-YYYY-MM-DD.jsonl` | 去重后的已完成历史K线 | Deduplicated confirmed history |
| `live-bar.json` | 当前未完成K线，标记为 `confirmed: false` | Current forming bar marked `confirmed: false` |

Bar Count 在配置的交易所时区每天 `00:00` 重置。休市期间不会生成虚拟K线。EURUSD 没有单一集中交易所，因此示例配置约定使用纽约时间。

Bar Count resets at `00:00` in each configured exchange timezone. Closed-market gaps do not create synthetic bars. EURUSD has no single centralized exchange, so the example configuration uses New York as an operational convention.

## 测试 / Testing

```powershell
python -m unittest discover -s tests -v
```

## 下一版规划 / Next release plan

### v0.2.0 — 多周期上下文与数据可靠性 / Multi-timeframe context and data reliability

| 状态 / Status | 中文规划 | English plan |
| --- | --- | --- |
| Planned | 同时维护5分钟、15分钟和60分钟上下文 | Maintain 5-minute, 15-minute, and 60-minute context together |
| Planned | 自动计算前一交易日高低收、当日开盘及隔夜高低点 | Add prior-day high/low/close, session open, and overnight high/low levels |
| Planned | 增加数据新鲜度、缺失K线和行情场断线检测 | Detect stale data, missing bars, and market-data farm disconnects |
| Planned | 将客观结构计算与主观价格行为解释明确分层 | Separate objective structure metrics from discretionary price-action interpretation |
| Planned | 增加跨周期情景计划，防止只依据单一5分钟信号 | Add cross-timeframe scenario plans instead of relying on a single 5-minute signal |
| Planned | 提供便携式安装、启动、停止和状态检查脚本 | Provide portable install, start, stop, and status-check scripts |
| Planned | 扩充期货、外汇交易时区和合约选择测试 | Expand timezone and contract-selection tests for futures and FX |
| Planned | 增加中英文故障排查文档 | Add bilingual troubleshooting documentation |

### 后续候选 / Later candidates

- 本地生成带 Bar Count、EMA 和关键价位的图表。/ Generate local charts with Bar Count, EMA, and key levels.
- 可选 VWAP、成交量背景和波动率统计。/ Add optional VWAP, volume context, and volatility statistics.
- 交易日志导入和结构化复盘报告。/ Import trade journals and generate structured review reports.
- 多品种监控状态面板。/ Provide a multi-market monitoring status dashboard.

自动下单、自动改单和自动撤单不在规划范围内。

Automated order placement, modification, and cancellation are explicitly out of scope.

## 安全声明 / Safety disclaimer

### 中文

本项目仅用于教育和研究，不构成投资建议，也不是自动交易系统。所有交易必须由用户手动执行。任何市场解释都存在不确定性，不能视为保证。本项目与 Al Brooks、TradingView 或 Interactive Brokers 没有关联，也未获得其官方背书。

### English

This repository is educational software, not investment advice or an automated trading system. All execution must remain manual. Market interpretations are uncertain and are not guarantees. This project is not affiliated with or endorsed by Al Brooks, TradingView, or Interactive Brokers.

## 来源与许可 / Attribution and license

部分内容改编自 MIT 许可的 [WilliamYi951208/trading-assistant](https://github.com/WilliamYi951208/trading-assistant)。详见 [NOTICE](NOTICE) 和 [LICENSE](LICENSE)。

Adapted in part from the MIT-licensed [WilliamYi951208/trading-assistant](https://github.com/WilliamYi951208/trading-assistant). See [NOTICE](NOTICE) and [LICENSE](LICENSE).
