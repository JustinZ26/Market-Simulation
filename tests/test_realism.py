import sys
sys.path.insert(0, ".")

import math
import random

import pytest

from analysis import realism
from analysis.realism import (autocorrelation, correlation, excess_kurtosis, join_candles, judge,
                              load_real, log_returns, markdown_report, measure, spread)


def test_returns_and_spread():
    assert log_returns([100, 110, 99]) == pytest.approx([math.log(1.1), math.log(0.9)])
    assert spread([1, 1, 3, 3]) == 1


def test_kurtosis_of_known_series():
    assert excess_kurtosis([-1, 1] * 50) == pytest.approx(-2)       # two equal values: the lowest possible
    rng = random.Random(1)
    assert excess_kurtosis([rng.gauss(0, 1) for _ in range(20000)]) == pytest.approx(0, abs=0.15)
    assert excess_kurtosis([0.0] * 99 + [1.0]) > 50                 # one huge value


def test_autocorrelation_of_known_series():
    assert autocorrelation([-1, 1] * 500, 1) == pytest.approx(-1, abs=0.01)
    assert autocorrelation([-1, 1] * 500, 2) == pytest.approx(1, abs=0.01)
    rng = random.Random(1)
    assert autocorrelation([rng.random() for _ in range(10000)], 1) == pytest.approx(0, abs=0.03)


def test_clustering_is_found():
    rng = random.Random(1)
    price, candles = 100.0, []
    for i in range(3000):
        wild = i // 100 % 2                     # calm and wild blocks of 100 minutes
        price *= math.exp(rng.gauss(0, 0.004 if wild else 0.0005))
        candles.append((price, 500 if wild else 50))
    result = measure(candles)
    assert result["clustering"] > 0.2 and result["volume_link"] > 0.4 and result["kurtosis"] > 1
    assert abs(result["next_move"]) < 0.1


@pytest.mark.parametrize("candles", [
    [], [(100, 1)], [(100, 1), (101, 2)], [(100, 0)] * 50, [(100, 5)] * 5, [(100 + i, 0) for i in range(50)],
])
def test_flat_and_short_series_do_not_crash(candles):
    result = measure(candles)
    for key, _, _, test in realism.checks(0.001):
        judge([result], key, test)
    assert result["volume_link"] is None


def test_correlation_without_spread_has_no_answer():
    assert correlation([1, 1, 1], [1, 2, 3]) is None
    assert correlation([1, 2, 3], [2, 4, 6]) == pytest.approx(1)


def test_join_candles():
    assert join_candles([(1, 10), (2, 20), (3, 30), (4, 40), (5, 50)], 2) == [(2, 30), (4, 70)]
    assert join_candles([(1, 10)], 2) == []


def test_judge_and_the_report_show_failures():
    test = lambda v: v > 1
    result = judge([{"k": 0.5}, {"k": 0.6}, {"k": 5}, {"k": None}], "k", test)
    assert result == {"median": 0.6, "passed": False, "runs_passed": 1, "runs": 4}
    good = {"median": 2, "passed": True, "runs_passed": 4, "runs": 4}
    text = markdown_report([("k", "Habit", "above 1", {"real": good, "calm": result, "wild": good})], [], (1,), 10)
    assert "0.600 (FAIL 1/4)" in text and "**Calm** passes 0 of 1 checks. It fails: Habit." in text


def test_saved_real_data_is_complete():
    candles, notes = load_real()
    assert len(candles) == realism.REAL_DAYS * 1440
    assert any("Source" in note for note in notes) and any("Period" in note for note in notes)
    assert all(close > 0 and volume >= 0 for close, volume in candles)
