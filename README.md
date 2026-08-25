# Price Action Assistant Skill

A portable Codex skill for Al Brooks-style price-action analysis, scenario planning, trade review, concept learning, Socratic practice, local TradingView webhooks, and a strictly read-only Interactive Brokers bar bridge.

The IB bridge supports configurable futures and FX markets, completed 5-minute bar persistence, the current forming bar, exchange-local midnight bar counting, timestamp deduplication, and reconnects. It never places, modifies, or cancels orders and deliberately avoids account, position, order, and execution synchronization.

## Install

Requirements: Python 3.11+ and Codex. Interactive Brokers data requires a running TWS or IB Gateway with API access enabled.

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

Restart Codex after installation. Adjust `~/Desktop/PriceAction/config.json` for the TWS/Gateway port and desired markets.

## Natural-language use

Examples:

```text
Start monitoring MHI 5-minute bars.
Analyze the latest MHI market using Al Brooks price action.
Create bullish, bearish, and no-trade scenarios.
Review my completed trade.
Quiz me on H2 entries and failed breakouts.
```

Chinese prompts are supported and are the skill's default response language.

## IB quick test

Live TWS normally uses port 7496 and paper TWS normally uses 7497. Confirm your own API settings before running:

```powershell
python "$HOME\.codex\skills\price-action-assistant\scripts\ib_bar_bridge.py" `
  --config "$HOME\Desktop\PriceAction\config.json" `
  --once --symbols MHI
```

Continuous monitoring:

```powershell
python "$HOME\.codex\skills\price-action-assistant\scripts\ib_bar_bridge.py" `
  --config "$HOME\Desktop\PriceAction\config.json" `
  --symbols MHI
```

Data is written under `~/Desktop/PriceAction/bars/<SYMBOL>/`:

- `recent-bars.json`: recent confirmed bars.
- `bars-YYYY-MM-DD.jsonl`: deduplicated confirmed history.
- `live-bar.json`: current unfinished bar with `confirmed: false`.

Bar counts reset at 00:00 in each configured exchange timezone. Closed-market gaps do not create synthetic bars. EURUSD uses New York as its configurable operational timezone.

## Test

```powershell
python -m unittest discover -s tests -v
```

## Safety and disclaimer

This repository is educational software, not investment advice or an automated trading system. All execution is manual. Market interpretations are uncertain and are not guarantees. The project is not affiliated with Al Brooks, TradingView, or Interactive Brokers.

## Attribution and license

Adapted in part from [WilliamYi951208/trading-assistant](https://github.com/WilliamYi951208/trading-assistant), licensed under MIT. See [NOTICE](NOTICE) and [LICENSE](LICENSE).

