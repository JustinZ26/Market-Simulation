# Market Simulator

A live market you can watch, move and trade in. About 60 simulated traders buy and sell through a real order book, and the price comes only from their trades.

![The live market, with walls drawn as bright lines behind the candles](docs/images/live-market.jpg)

## What you can do

- **See the order book.** Bars at the right edge show orders that are waiting: longer means more. Lines behind the candles show where orders were waiting in the past, so you can see walls appear, hold the price, break or vanish. The order book list shows the exact numbers: sellers on top, buyers below. In a tall window it has its own panel, otherwise it is a tab.
- **Move the market.** Play the whale: place a wall, a fake wall, an iceberg, a split order or a huge market order. Or release good or bad news.
- **Trade.** Start with $10,000 of pretend money. Buy, sell or go short with market and limit orders that go through the same order book. No trade can be more than 10% away from the price a moment before. If a position loses too much, it is closed by force (a margin call), like at a real broker. Triangles on the chart show where you traded.
- **Notice the big moments.** Big trades make a circle on the chart, with an orange edge for whales. The price lights up when it moves unusually fast. Sound is off until you turn it on at the top right: a tick for your trades, a thud for whales, a chime for news.
- **Control time.** Pause, run at 1x, 5x or 20x, and switch between 5s, 15s, 1m and 5m candles.
- **Pick a mood.** Calm or wild.

It is a simulation for learning and fun. It does not predict real prices.

## Run it

You need Python 3.10 or newer. Run everything from this folder.

```bash
python -m pip install -r requirements.txt   # only the first time
python main.py
```

The page opens at http://127.0.0.1:8000. Press Ctrl+C in the terminal to stop.

| Option | What it does |
|---|---|
| `--mode calm` or `--mode wild` | Market mood at the start |
| `--seed 42` | Same seed, same market. Without it, every start is different |
| `--port 8001` | Use another port |
| `--no-browser` | Do not open the page automatically |
| `--batch` | No live page: run once and draw the old matplotlib chart |
| `--realism` | Compare the market with real Bitcoin data (takes several minutes) |

Run the tests:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
node --test "tests/web/*.test.mjs"          # the page, needs Node.js 22.7 or newer
```

GitHub runs both for every pull request.

## Who trades

| Trader | What they do | Their effect |
|---|---|---|
| Market makers | Always offer to buy and to sell | Keep trading possible |
| Retail | Trade randomly, chase moves, like round prices | Noise, FOMO, walls at round prices |
| Trend followers | Buy what rises, sell what falls | Make moves longer |
| Informed traders | Roughly know the hidden "true value" | Pull the price toward it |
| Whales | Trade huge sizes, usually hidden. The ones behind the buttons have a limit of 200,000 shares each, and slowly trade back afterwards | Walls, spikes and traps |
| You | Whatever you like | Usually small |

## Does it behave like a real market?

The [realism report](docs/realism/README.md) compares it with a week of real Bitcoin prices, including the checks it fails.

## Learn more

- [How it works](docs/HOW_IT_WORKS.md): the ideas in plain English, and experiments to try
- [Architecture](docs/ARCHITECTURE.md): how the parts talk to each other
- [Project plan](docs/PLAN.md): status, decisions and ideas for later

```
core/         order book, orders and candles
actors/       the traders
simulation/   the engine and all settings (config.py)
server/       runs the market live and sends it to the page
web/          the page: chart, order book drawing, controls
analysis/     realism report and the old chart
tests/        automatic tests
```

The chart uses [Lightweight Charts](https://github.com/tradingview/lightweight-charts) by TradingView (Apache 2.0). The idea came from [a video by Krafer](https://www.youtube.com/watch?v=oWheof70O9g).

## License

[MIT](LICENSE)
