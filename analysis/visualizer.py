import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.gridspec as gridspec
from matplotlib.ticker import MaxNLocator

from core.orderbook import Candle, OrderBook
from actors.base_actor import BaseActor


# ── colour palette ──────────────────────────────────────────────────────────
UP_COLOR   = "#26a69a"   # teal  — bullish candle
DOWN_COLOR = "#ef5350"   # red   — bearish candle
BG_COLOR   = "#131722"   # dark background
GRID_COLOR = "#2a2e39"   # subtle grid
TEXT_COLOR = "#d1d4dc"   # off-white text


def _apply_dark_theme():
    plt.rcParams.update({
        "figure.facecolor":  BG_COLOR,
        "axes.facecolor":    BG_COLOR,
        "axes.edgecolor":    GRID_COLOR,
        "axes.labelcolor":   TEXT_COLOR,
        "xtick.color":       TEXT_COLOR,
        "ytick.color":       TEXT_COLOR,
        "text.color":        TEXT_COLOR,
        "grid.color":        GRID_COLOR,
        "grid.linestyle":    "--",
        "grid.alpha":        0.5,
    })


# ── main dashboard ───────────────────────────────────────────────────────────

def plot_dashboard(
    book: OrderBook,
    actors: list[BaseActor],
    save_path: str = None,
    show: bool = True,
):
    """
    Full simulation dashboard — 4 panels:
      1. OHLC candlestick chart
      2. Volume bars per candle
      3. Cumulative trade count over time
      4. Actor final inventory bar chart
    """
    _apply_dark_theme()

    candles = book.ohlc.candles
    trades  = book.trade_log

    if not candles:
        print("No candles to plot yet — run more ticks.")
        return

    fig = plt.figure(figsize=(16, 10))
    fig.suptitle("Trading Simulation Dashboard", fontsize=16,
                 fontweight="bold", color=TEXT_COLOR, y=0.98)

    gs = gridspec.GridSpec(
        3, 2,
        figure=fig,
        hspace=0.45,
        wspace=0.35,
        height_ratios=[2.5, 1, 1],
    )

    ax_candle  = fig.add_subplot(gs[0, :])   # full width — candles
    ax_volume  = fig.add_subplot(gs[1, 0])   # volume
    ax_trades  = fig.add_subplot(gs[1, 1])   # cumulative trades
    ax_actors  = fig.add_subplot(gs[2, :])   # actor inventories

    _plot_candles(ax_candle, candles)
    _plot_volume(ax_volume, candles)
    _plot_cumulative_trades(ax_trades, trades, book.current_tick)
    _plot_actor_inventory(ax_actors, actors)

    if save_path:
        plt.savefig(save_path, dpi=150, bbox_inches="tight",
                    facecolor=BG_COLOR)
        print(f"Chart saved to: {save_path}")

    if show:
        plt.show()

    return fig


# ── panel 1 — candlestick ────────────────────────────────────────────────────

def _plot_candles(ax, candles: list[Candle]):
    ax.set_title("OHLC Price Chart", color=TEXT_COLOR, fontsize=12, pad=8)
    ax.set_ylabel("Price", color=TEXT_COLOR)
    ax.set_xlabel("Candle #", color=TEXT_COLOR)
    ax.grid(True)

    for i, c in enumerate(candles):
        bullish = c.close >= c.open
        color   = UP_COLOR if bullish else DOWN_COLOR

        # body — open to close
        body_bottom = min(c.open, c.close)
        body_height = abs(c.close - c.open) or 0.001   # tiny floor so flat candles show

        ax.add_patch(mpatches.FancyBboxPatch(
            (i - 0.35, body_bottom), 0.70, body_height,
            boxstyle="square,pad=0",
            linewidth=0,
            facecolor=color,
            alpha=0.9,
        ))

        # wick — low to high
        ax.plot([i, i], [c.low, c.high], color=color, linewidth=1.0, alpha=0.8)

    # overlay a line showing close prices
    closes = [c.close for c in candles]
    ax.plot(range(len(candles)), closes, color="#facc15",
            linewidth=0.8, alpha=0.5, linestyle="--", label="Close")

    ax.set_xlim(-0.8, len(candles) - 0.2)
    all_prices = [p for c in candles for p in (c.high, c.low)]
    margin = (max(all_prices) - min(all_prices)) * 0.1 or 0.1
    ax.set_ylim(min(all_prices) - margin, max(all_prices) + margin)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=15))
    ax.legend(fontsize=8, facecolor=BG_COLOR, edgecolor=GRID_COLOR)


# ── panel 2 — volume ─────────────────────────────────────────────────────────

def _plot_volume(ax, candles: list[Candle]):
    ax.set_title("Volume per Candle", color=TEXT_COLOR, fontsize=11, pad=6)
    ax.set_ylabel("Volume", color=TEXT_COLOR)
    ax.set_xlabel("Candle #", color=TEXT_COLOR)
    ax.grid(True, axis="y")

    volumes = [c.volume for c in candles]
    colors  = [UP_COLOR if c.close >= c.open else DOWN_COLOR for c in candles]

    ax.bar(range(len(candles)), volumes, color=colors, alpha=0.8, width=0.7)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=10))


# ── panel 3 — cumulative trades ──────────────────────────────────────────────

def _plot_cumulative_trades(ax, trades, total_ticks: int):
    ax.set_title("Cumulative Trades", color=TEXT_COLOR, fontsize=11, pad=6)
    ax.set_ylabel("# Trades", color=TEXT_COLOR)
    ax.set_xlabel("Tick", color=TEXT_COLOR)
    ax.grid(True)

    if not trades:
        return

    ticks = [t.timestamp for t in trades]
    cumulative = list(range(1, len(trades) + 1))

    ax.plot(ticks, cumulative, color="#818cf8", linewidth=1.5)
    ax.fill_between(ticks, cumulative, alpha=0.15, color="#818cf8")
    ax.set_xlim(0, total_ticks)


# ── panel 4 — actor inventory ────────────────────────────────────────────────

def _plot_actor_inventory(ax, actors: list[BaseActor]):
    ax.set_title("Final Actor Inventory (shares held)", color=TEXT_COLOR,
                 fontsize=11, pad=6)
    ax.set_ylabel("Inventory", color=TEXT_COLOR)
    ax.grid(True, axis="y")

    # colour by actor type
    type_colors = {
        "MarketMaker":    "#facc15",
        "RetailTrader":   "#60a5fa",
        "InformedTrader": "#f472b6",
        "TrendFollower":  "#a78bfa",
        "WhaleTrader":    "#fb923c",
        "PlayerActor":    "#ffffff",
    }

    labels = []
    values = []
    colors = []

    # sort: market makers first, then informed, then retail
    order = {"MarketMaker": 0, "InformedTrader": 1, "RetailTrader": 2}
    sorted_actors = sorted(actors, key=lambda a: (order.get(type(a).__name__, 9), a.actor_id))

    for a in sorted_actors:
        labels.append(a.actor_id)
        values.append(a.inventory)
        colors.append(type_colors.get(type(a).__name__, "#aaa"))

    bars = ax.bar(range(len(labels)), values, color=colors, alpha=0.85, width=0.65)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=7)
    ax.axhline(0, color=TEXT_COLOR, linewidth=0.5, alpha=0.5)

    # legend
    legend_patches = [
        mpatches.Patch(color=c, label=k)
        for k, c in type_colors.items()
    ]
    ax.legend(handles=legend_patches, fontsize=8,
              facecolor=BG_COLOR, edgecolor=GRID_COLOR)