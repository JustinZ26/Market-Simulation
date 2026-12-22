"""
Does the simulated market behave like a real one?

Real markets share a few habits, whatever is being traded:
  - most moves are small, but huge ones happen more often than chance alone would give
  - the next move is hard to guess from the last one
  - wild minutes come in groups, and so do calm ones
  - big moves come with a lot of trading

This measures those habits in the simulation and in real Bitcoin prices, with the same
code, and writes the result to docs/realism/, failures included.

    python main.py --realism       make the report (works offline)
    python main.py --fetch-real    download the real data again
"""

import csv
import json
import math
import statistics
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REAL_DATA = ROOT / "analysis" / "data" / "btcusdt_1m.csv"
REPORT_FOLDER = ROOT / "docs" / "realism"

# --- what is measured ---
SECONDS_PER_CANDLE = 60         # the real candles are 1 minute, so the simulated ones are joined to match
SEEDS = (1, 2, 3, 4)            # 2 modes x 4 seeds = 8 runs, one for each core of a normal computer
RUN_MINUTES = 1440              # one simulated day per run. The real week is cut into days too,
                                # because these numbers depend on how long the sample is
LAGS = range(1, 11)             # "wild minutes come in groups" is checked over the next 10 minutes

# --- what counts as a pass ---
SIZE_FACTOR = 10                # normal move: at most 10x smaller or bigger than the real one
MIN_KURTOSIS = 1.0              # pure chance (a bell curve) gives 0
MAX_NEXT_MOVE = 0.10            # 0 = impossible to guess, 1 = always the same as the last move
MIN_CLUSTERING = 0.05           # pure chance stays within about 0.02 for a day of minutes
MIN_VOLUME_LINK = 0.20          # 0 = volume has nothing to do with the size of a move

SOURCE_URL = "https://data-api.binance.vision/api/v3/klines"
SYMBOL = "BTCUSDT"
REAL_DAYS = 7


# ── statistics ───────────────────────────────────────────────────────────────
# Each returns None when there is no honest answer, for example for a flat price.

def log_returns(closes):
    """The move from each candle to the next, as a fraction (0.01 is about 1%)."""
    return [math.log(b / a) for a, b in zip(closes, closes[1:])]


def is_flat(values):
    # Rounding can leave a tiny spread in values that are really all the same.
    return not values or max(values) - min(values) < 1e-12


def spread(values):
    return statistics.pstdev(values) if len(values) >= 2 else None


def excess_kurtosis(values):
    """How common huge values are. 0 for a bell curve, higher means more rare huge moves."""
    if len(values) < 4 or is_flat(values):
        return None
    mean = statistics.fmean(values)
    squares = [(v - mean) ** 2 for v in values]
    return statistics.fmean(s * s for s in squares) / statistics.fmean(squares) ** 2 - 3


def autocorrelation(values, lag):
    """Does a value look like the one `lag` steps earlier? 1 = the same, 0 = no link, -1 = opposite."""
    if len(values) < lag + 3 or is_flat(values):
        return None
    mean = statistics.fmean(values)
    off = [v - mean for v in values]
    return sum(a * b for a, b in zip(off, off[lag:])) / sum(v * v for v in off)


def correlation(xs, ys):
    if len(xs) < 3 or is_flat(xs) or is_flat(ys):
        return None
    return statistics.correlation(xs, ys)


def measure(candles):
    """candles: [(close, volume), ...] of equal length in time, oldest first."""
    returns = log_returns([close for close, _ in candles])
    sizes = [abs(r) for r in returns]
    size_links = [autocorrelation(sizes, lag) for lag in LAGS]
    known = [link for link in size_links if link is not None]
    return {
        "std": spread(returns),
        "kurtosis": excess_kurtosis(returns),
        "next_move": autocorrelation(returns, 1),
        "clustering": statistics.fmean(known) if known else None,
        "volume_link": correlation([volume for _, volume in candles[1:]], sizes),
        "size_links": size_links,
    }


def join_candles(candles, group):
    """Turn every `group` small candles into one big one. An unfinished last group is dropped."""
    joined = []
    for end in range(group, len(candles) + 1, group):
        part = candles[end - group:end]
        joined.append((part[-1][0], sum(volume for _, volume in part)))
    return joined


# ── pass or fail ─────────────────────────────────────────────────────────────

def checks(real_std):
    """(key, name, rule in words, test)"""
    return [
        ("std", "Normal size of a 1-minute move",
         f"within {SIZE_FACTOR}x of real ({real_std / SIZE_FACTOR:.4%} to {real_std * SIZE_FACTOR:.3%})",
         lambda v: real_std / SIZE_FACTOR <= v <= real_std * SIZE_FACTOR),
        ("kurtosis", "Rare huge moves (excess kurtosis)",
         f"above {MIN_KURTOSIS:g}", lambda v: v > MIN_KURTOSIS),
        ("next_move", "Next move is hard to guess (lag-1 autocorrelation)",
         f"between -{MAX_NEXT_MOVE:g} and {MAX_NEXT_MOVE:g}", lambda v: abs(v) < MAX_NEXT_MOVE),
        ("clustering", "Wild minutes come in groups (absolute moves, lags 1-10)",
         f"above {MIN_CLUSTERING:g}", lambda v: v > MIN_CLUSTERING),
        ("volume_link", "Big moves come with volume (correlation)",
         f"above {MIN_VOLUME_LINK:g}", lambda v: v > MIN_VOLUME_LINK),
    ]


def judge(runs, key, test):
    """Median over the runs, whether it passes, and how many runs pass alone."""
    values = [run[key] for run in runs if run[key] is not None]
    # Runs without an answer count as failures, but cannot take part in the median.
    middle = statistics.median(values) if values else None
    return {
        "median": middle,
        "passed": middle is not None and test(middle),
        "runs_passed": sum(1 for v in values if test(v)),
        "runs": len(runs),
    }


# ── data ─────────────────────────────────────────────────────────────────────

def simulate(job):
    """One run, as 1-minute (close, volume) pairs. Runs in its own process."""
    mode, seed, minutes = job
    import simulation.config as cfg
    from simulation.engine import SimulationEngine

    engine = SimulationEngine(config=cfg, seed=seed, mode=mode)
    small_per_big = SECONDS_PER_CANDLE * cfg.TICKS_PER_SECOND // cfg.CANDLE_SIZE
    for _ in range(minutes * SECONDS_PER_CANDLE * cfg.TICKS_PER_SECOND):
        engine.step()
    return join_candles([(c.close, c.volume) for c in engine.book.ohlc.candles], small_per_big)


def load_real(path=REAL_DATA):
    """Returns (candles, notes). The notes are the # lines at the top of the file."""
    with open(path, newline="", encoding="utf-8") as file:
        lines = file.read().splitlines()
    notes = [line[1:].strip() for line in lines if line.startswith("#")]
    rows = csv.DictReader(line for line in lines if not line.startswith("#"))
    return [(float(row["close"]), float(row["volume"])) for row in rows], notes


def fetch_real(path=REAL_DATA):
    """Download the last full days of 1-minute Bitcoin candles. Free and public, no account needed."""
    end = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    start = end - timedelta(days=REAL_DAYS)
    minute = 60_000
    position, stop = int(start.timestamp() * 1000), int(end.timestamp() * 1000)
    rows = []
    print(f"Downloading {SYMBOL} 1-minute candles from {start:%Y-%m-%d} to {end:%Y-%m-%d} (UTC)...")
    try:
        while position < stop:
            url = (f"{SOURCE_URL}?symbol={SYMBOL}&interval=1m&limit=1000"
                   f"&startTime={position}&endTime={stop - 1}")
            request = urllib.request.Request(url, headers={"User-Agent": "python-urllib"})
            with urllib.request.urlopen(request, timeout=30) as response:
                batch = json.load(response)
            if not batch:
                break
            rows += [(int(k[0]), float(k[4]), float(k[5])) for k in batch]
            position = rows[-1][0] + minute
            time.sleep(0.2)     # be polite to a free service
    except (OSError, ValueError) as error:
        print(f"The download failed, so nothing was changed: {error}")
        return 1

    # A gap would look like one huge move, so refuse data with holes in it.
    times = [row[0] for row in rows]
    if times != list(range(int(start.timestamp() * 1000), stop, minute)):
        print("The downloaded data has missing minutes, so nothing was changed.")
        return 1

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as file:
        file.write(f"# Binance {SYMBOL} 1-minute candles, public market data\n")
        file.write(f"# Source: {SOURCE_URL}\n")
        file.write(f"# Period: {start:%Y-%m-%d} 00:00 to {end:%Y-%m-%d} 00:00 UTC, {len(rows)} candles\n")
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["time", "close", "volume"])
        for ms, close, volume in rows:
            writer.writerow([ms // 1000, f"{close:.2f}", f"{volume:.5f}"])
    print(f"Saved {len(rows)} candles to {path}")
    return 0


# ── the report ───────────────────────────────────────────────────────────────

def run_report(cfg=None, seeds=SEEDS, minutes=RUN_MINUTES, folder=REPORT_FOLDER):
    if not REAL_DATA.exists():
        print("There is no real data yet. Run this first: python main.py --fetch-real")
        return 1
    real, notes = load_real()

    modes = ("calm", "wild")
    jobs = [(mode, seed, minutes) for mode in modes for seed in seeds]
    print(f"Simulating {len(jobs)} runs of {minutes} minutes each. This takes about 10 to 15 minutes...", flush=True)
    started = time.perf_counter()
    with ProcessPoolExecutor() as pool:
        series = []
        for job, candles in zip(jobs, pool.map(simulate, jobs)):
            series.append(candles)
            print(f"  {job[0]} market, seed {job[1]}: done", flush=True)
    print(f"Done in {time.perf_counter() - started:.0f} seconds.\n")

    samples = {"real": [real[i:i + minutes] for i in range(0, len(real) - minutes + 1, minutes)]}
    for (mode, _, _), candles in zip(jobs, series):
        samples.setdefault(mode, []).append(candles)
    measured = {name: [measure(sample) for sample in group] for name, group in samples.items()}

    real_std = statistics.median(run["std"] for run in measured["real"])
    results = [
        (key, title, rule, {name: judge(runs, key, test) for name, runs in measured.items()})
        for key, title, rule, test in checks(real_std)
    ]
    print(console_table(results))

    folder.mkdir(parents=True, exist_ok=True)
    draw_chart(samples, measured, minutes, folder / "realism.png")
    text = markdown_report(results, notes, seeds, minutes)
    (folder / "README.md").write_text(text, encoding="utf-8", newline="\n")
    print(f"\nReport: {folder / 'README.md'}\nChart:  {folder / 'realism.png'}")
    return 0


def show(key, value):
    if value is None:
        return "n/a"
    if key == "std":
        return f"{value:.3%}"
    # Three decimals, or a 0.046 would show as 0.05 and look like a pass.
    return f"{value:.1f}" if key == "kurtosis" else f"{value:.3f}"


def verdict(result):
    word = "PASS" if result["passed"] else "FAIL"
    return f"{word} {result['runs_passed']}/{result['runs']}"


def console_table(results):
    lines = [f"{'':<58}{'real':<18}{'calm':<18}{'wild':<18}rule"]
    for key, title, rule, by_name in results:
        cells = "".join(
            f"{show(key, by_name[name]['median']) + '  ' + verdict(by_name[name]):<18}"
            for name in ("real", "calm", "wild"))
        lines.append(f"{title:<58}{cells}{rule}")
    lines.append("Each number is the median of the runs. 3/4 means 3 of 4 runs pass on their own.")
    return "\n".join(lines)


def markdown_report(results, notes, seeds, minutes):
    lines = [
        "# Does the market behave like a real one?", "",
        "Made by `python main.py --realism`. Every number and verdict below is calculated, not typed.", "",
        "| Habit of real markets | Real Bitcoin | Calm | Wild | Rule for a pass |",
        "|---|---|---|---|---|",
    ]
    for key, title, rule, by_name in results:
        cells = " | ".join(f"{show(key, by_name[n]['median'])} ({verdict(by_name[n])})"
                           for n in ("real", "calm", "wild"))
        lines.append(f"| {title} | {cells} | {rule} |")
    lines += [
        "", "Each number is the median of the runs. `PASS 3/4` means that the median passes, "
        "and that 3 of the 4 runs pass on their own.", "", "![Charts](realism.png)", "", "## In words", "",
    ]
    for mode in ("calm", "wild"):
        failed = [title for _, title, _, by_name in results if not by_name[mode]["passed"]]
        lines.append(f"- **{mode.capitalize()}** passes {len(results) - len(failed)} of {len(results)} checks."
                     + (f" It fails: {'; '.join(failed)}." if failed else ""))
    failed = [title for _, title, _, by_name in results if not by_name["real"]["passed"]]
    if failed:
        lines.append(f"- **Real Bitcoin itself** fails: {'; '.join(failed)}. "
                     "So that rule is stricter than this real week was.")
    volatility = results[0][3]
    if volatility["real"]["median"]:
        for mode in ("calm", "wild"):
            if volatility[mode]["median"] is not None:
                ratio = volatility[mode]["median"] / volatility["real"]["median"]
                lines.append(f"- A normal minute in the {mode} market moves {ratio:.1f}x as much as in real Bitcoin.")
    lines += [
        "", "## How it was measured", "",
        f"- Simulation: {len(seeds)} runs per mode (seeds {', '.join(map(str, seeds))}), "
        f"each {minutes} simulated minutes. The 5-second candles are joined to 1-minute candles.",
        "- Real data, cut into pieces of the same length:",
        *[f"  - {note}" for note in notes],
        "- Whales act on their own and nobody trades by hand.",
        "", "## What this does not prove", "",
        "- It compares a few habits. It does not mean that the simulation can predict real prices.",
        "- It is one market and one week. Another week would give somewhat different real numbers.",
        "- The pass rules are chosen by us. They are loose on purpose: "
        "they check that a habit is there, not that it is equally strong.",
        "",
    ]
    return "\n".join(lines)


# ── the chart ────────────────────────────────────────────────────────────────

SERIES = [("real", "Real Bitcoin", "#257de0"), ("calm", "Calm market", "#f47230"), ("wild", "Wild market", "#00b894")]
INK, SOFT_INK, GRID = "#191919", "#666666", "#e6e6e6"


def draw_chart(samples, measured, minutes, path):
    import matplotlib
    matplotlib.use("Agg")       # draw to a file, no window
    import matplotlib.pyplot as plt

    plt.rcParams.update({"axes.titlesize": 11, "axes.titleweight": "bold",
                         "axes.titlecolor": INK, "axes.titlelocation": "left"})
    figure, axes = plt.subplots(2, 2, figsize=(12, 8.5), facecolor="white")
    draw_move_sizes(axes[0][0], samples)
    draw_lags(axes[0][1], measured, minutes)
    draw_volume(axes[1][0], samples)
    draw_runs(axes[1][1], measured)

    for ax in axes.flat:
        ax.grid(True, axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(colors=SOFT_INK, labelsize=9, length=0)
        ax.xaxis.label.set_color(SOFT_INK)
        ax.yaxis.label.set_color(SOFT_INK)
        for name, line in ax.spines.items():
            line.set_visible(name == "bottom")
            line.set_color(GRID)
    figure.suptitle("Simulated market compared with real Bitcoin, 1-minute candles",
                    color=INK, fontsize=14, fontweight="bold")
    handles, labels = axes[0][0].get_legend_handles_labels()
    figure.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.955),
                  ncols=4, frameon=False, labelcolor=INK)
    figure.tight_layout(rect=(0, 0, 1, 0.92), h_pad=2.5, w_pad=2.5)
    figure.savefig(path, dpi=130)
    plt.close(figure)


def draw_move_sizes(ax, samples):
    limits = [i * 0.5 for i in range(17)]
    for name, label, color in SERIES:
        moves = []
        for candles in samples[name]:
            returns = log_returns([close for close, _ in candles])
            normal = spread(returns)
            if normal:
                moves += [abs(r) / normal for r in returns]
        if moves:
            shares = [sum(m > limit for m in moves) / len(moves) for limit in limits]
            # Zero cannot be drawn on this scale, so the line simply ends there.
            ax.plot(limits, [s or math.nan for s in shares], color=color, linewidth=2, label=label)
    bell = [math.erfc(limit / math.sqrt(2)) for limit in limits]
    ax.plot(limits, bell, color="#999999", linewidth=1.5, linestyle="--", label="Pure chance (bell curve)")
    ax.set_yscale("log")
    ax.set_ylim(1e-5, 1.2)
    ax.set_yticks([1, 0.1, 0.01, 0.001, 0.0001], ["100%", "10%", "1%", "0.1%", "0.01%"])
    ax.minorticks_off()
    ax.set_title("Huge moves: how many minutes move more than this")
    ax.set_xlabel("Size of the move (1 = a normal move)")


def draw_lags(ax, measured, minutes):
    noise = 1.96 / math.sqrt(minutes)       # 95% of pure-chance results fall inside this
    ax.axhspan(-noise, noise, color="#efefef", linewidth=0)
    ax.text(LAGS[-1], 0, "pure chance", ha="right", va="center", color=SOFT_INK, fontsize=8)
    for name, label, color in SERIES:
        points = []
        for i in range(len(LAGS)):
            values = [run["size_links"][i] for run in measured[name] if run["size_links"][i] is not None]
            points.append(statistics.median(values) if values else math.nan)
        ax.plot(list(LAGS), points, color=color, linewidth=2, marker="o", markersize=6)
    ax.set_xticks(list(LAGS))
    ax.set_title("Wild minutes come in groups: link with a later minute")
    ax.set_xlabel("Minutes later")
    ax.set_ylabel("Autocorrelation of move size")


def draw_volume(ax, samples):
    groups = 5
    width = 0.26
    for index, (name, label, color) in enumerate(SERIES):
        parts = [[] for _ in range(groups)]
        for candles in samples[name]:
            sizes = [abs(r) for r in log_returns([close for close, _ in candles])]
            volumes = [volume for _, volume in candles[1:]]
            average = statistics.fmean(volumes) if volumes else 0
            if not average:
                continue
            order = sorted(range(len(sizes)), key=sizes.__getitem__)
            for rank, i in enumerate(order):
                parts[rank * groups // len(order)].append(volumes[i] / average)
        heights = [statistics.fmean(part) if part else 0 for part in parts]
        spots = [g + (index - 1) * (width + 0.03) for g in range(groups)]
        ax.bar(spots, heights, width=width, color=color)
    ax.axhline(1, color="#999999", linewidth=1, linestyle="--")
    ax.set_xticks(range(groups), ["smallest\n20%", "", "middle\n20%", "", "biggest\n20%"])
    ax.set_title("Big moves come with volume")
    ax.set_xlabel("Minutes sorted by the size of their move")
    ax.set_ylabel("Volume (1 = average)")


def draw_runs(ax, measured):
    ax.axhspan(-MAX_NEXT_MOVE, MAX_NEXT_MOVE, color="#efefef", linewidth=0)
    ax.text(2.45, MAX_NEXT_MOVE, "pass", ha="right", va="top", color=SOFT_INK, fontsize=8)
    for index, (name, label, color) in enumerate(SERIES):
        values = [run["next_move"] for run in measured[name] if run["next_move"] is not None]
        ax.scatter([index] * len(values), values, color=color, s=60, edgecolors="white", linewidths=1.5, zorder=3)
    ax.set_xticks(range(len(SERIES)), [label for _, label, _ in SERIES])
    ax.set_xlim(-0.5, 2.5)
    low, high = ax.get_ylim()
    ax.set_ylim(min(low, -0.25), max(high, 0.25))
    ax.set_title("Next move is hard to guess: one dot per day")
    ax.set_ylabel("Link with the last move (0 = none)")
