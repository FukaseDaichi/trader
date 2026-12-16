#!/usr/bin/env python3
"""
docs/raw_signal_track_record.json: the display-only track record of each
pre-gate judgment (dashboard "この判断の実績").

Covers the pure aggregation (counts, means, win rates, the four verdicts,
outlier exclusion, the minimum-date threshold) and the export's degradation
rules (DB disabled / unreachable / query error never raise and keep the
last-good file).

Runnable: uv run python tests/test_raw_signal_track_record.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import src.dashboard as dash  # noqa: E402


def _dates(n: int, start: str = "2026-07-01") -> list[str]:
    d0 = date.fromisoformat(start)
    return [(d0 + timedelta(days=i)).isoformat() for i in range(n)]


def _rows(action: str, excess_values, *, ticker="7011.JP", realized=None):
    dates = _dates(len(excess_values))
    out = []
    for i, (d, e) in enumerate(zip(dates, excess_values)):
        out.append(
            {
                "ticker": ticker,
                "as_of_date": d,
                "raw_action": action,
                "realized_ret": e if realized is None else realized[i],
                "excess_ret": e,
                "benchmark_basis": "topix_same_basis",
            }
        )
    return out


def test_positive_negative_inconclusive_insufficient():
    pos = _rows("BUY", [0.01 + 0.001 * (i % 3) for i in range(40)])
    neg = _rows(
        "MILD_BUY", [-0.01 - 0.001 * (i % 3) for i in range(40)], ticker="6501.JP"
    )
    mixed = _rows(
        "HOLD", [0.02 if i % 2 else -0.02 for i in range(40)], ticker="8035.JP"
    )
    few = _rows("SELL", [0.01] * 5, ticker="9983.JP")
    out = dash.build_raw_signal_track_record(pos + neg + mixed + few)
    assert out["available"] is True
    ba = out["by_action"]
    assert ba["BUY"]["verdict"] == "positive", ba["BUY"]
    assert ba["MILD_BUY"]["verdict"] == "negative", ba["MILD_BUY"]
    assert ba["HOLD"]["verdict"] == "inconclusive", ba["HOLD"]
    assert ba["SELL"]["verdict"] == "insufficient"
    assert ba["SELL"]["avg_excess"] is None and ba["SELL"]["n"] == 5
    assert "MILD_SELL" not in ba


def test_summary_numbers():
    excess = [0.01] * 30 + [-0.01] * 10
    realized = [0.02] * 30 + [-0.03] * 10
    out = dash.build_raw_signal_track_record(_rows("BUY", excess, realized=realized))
    g = out["by_action"]["BUY"]
    assert g["n"] == 40 and g["n_dates"] == 40
    assert abs(g["avg_excess"] - 0.005) < 1e-9
    assert abs(g["avg_ret"] - (0.02 * 30 - 0.03 * 10) / 40) < 1e-9
    assert g["win_rate"] == 0.75 and g["excess_win_rate"] == 0.75
    assert g["excess_lower"] is not None and g["excess_upper"] is not None
    assert g["excess_lower"] <= g["avg_excess"] <= g["excess_upper"]


def test_dates_not_rows_drive_threshold():
    # 50 tickers on the same 10 dates: many rows, too few independent dates.
    rows = []
    for k in range(50):
        rows += _rows("BUY", [0.01] * 10, ticker=f"{1000 + k}.JP")
    g = dash.build_raw_signal_track_record(rows)["by_action"]["BUY"]
    assert g["n"] == 500 and g["n_dates"] == 10
    assert g["verdict"] == "insufficient"


def test_outliers_and_bad_rows_excluded():
    rows = _rows("BUY", [0.01] * 25)
    rows.append(
        {
            **rows[0],
            "as_of_date": "2026-12-01",
            "realized_ret": -0.8,
            "excess_ret": -0.78,
        }
    )
    rows.append({**rows[0], "as_of_date": "2026-12-02", "raw_action": "WEIRD"})
    rows.append({**rows[0], "as_of_date": "2026-12-03", "excess_ret": None})
    out = dash.build_raw_signal_track_record(rows)
    assert out["excluded_outliers"] == 1
    assert out["by_action"]["BUY"]["n"] == 25
    assert out["window_end"] == rows[24]["as_of_date"]


def test_per_ticker_groups():
    a = _rows("MILD_BUY", [0.01] * 25, ticker="7011.JP")
    b = _rows("MILD_BUY", [0.01] * 3, ticker="6501.JP")
    out = dash.build_raw_signal_track_record(a + b)
    assert out["by_ticker"]["7011.JP"]["MILD_BUY"]["verdict"] == "positive"
    assert out["by_ticker"]["6501.JP"]["MILD_BUY"]["verdict"] == "insufficient"
    assert out["by_action"]["MILD_BUY"]["n"] == 28


def test_empty_is_unavailable():
    out = dash.build_raw_signal_track_record([])
    assert out == {"available": False, "reason": "insufficient_data"}


def _with_tmp_file(fn):
    saved = (
        dash.RAW_SIGNAL_TRACK_RECORD_FILE,
        dash.db.db_enabled,
        dash.db.connect,
        dash.db.fetch_raw_signal_outcome_rows,
    )
    with tempfile.TemporaryDirectory() as tmp:
        dash.RAW_SIGNAL_TRACK_RECORD_FILE = Path(tmp) / "raw_signal_track_record.json"
        try:
            fn(dash.RAW_SIGNAL_TRACK_RECORD_FILE)
        finally:
            (
                dash.RAW_SIGNAL_TRACK_RECORD_FILE,
                dash.db.db_enabled,
                dash.db.connect,
                dash.db.fetch_raw_signal_outcome_rows,
            ) = saved


def test_export_db_disabled_writes_marker_once():
    def body(path):
        dash.db.db_enabled = lambda: False
        dash.export_raw_signal_track_record()
        assert json.loads(path.read_text("utf-8"))["reason"] == "db_disabled"
        path.write_text(json.dumps({"available": True, "keep": 1}), "utf-8")
        dash.export_raw_signal_track_record()
        assert json.loads(path.read_text("utf-8"))["keep"] == 1

    _with_tmp_file(body)


def test_export_unreachable_and_query_error_keep_last_good():
    def body(path):
        path.write_text(json.dumps({"available": True, "keep": 1}), "utf-8")
        dash.db.db_enabled = lambda: True

        def boom():
            raise OSError("no route")

        dash.db.connect = boom
        dash.export_raw_signal_track_record()  # must not raise
        assert json.loads(path.read_text("utf-8"))["keep"] == 1

        class Conn:
            closed = False

            def close(self):
                Conn.closed = True

        dash.db.connect = lambda: Conn()

        def bad_query(conn, **kw):
            raise RuntimeError("relation does not exist")

        dash.db.fetch_raw_signal_outcome_rows = bad_query
        dash.export_raw_signal_track_record()  # must not raise
        assert Conn.closed
        assert json.loads(path.read_text("utf-8"))["keep"] == 1

        dash.db.fetch_raw_signal_outcome_rows = lambda conn, **kw: []
        dash.export_raw_signal_track_record()  # empty result keeps last good
        assert json.loads(path.read_text("utf-8"))["keep"] == 1

    _with_tmp_file(body)


def test_export_writes_payload():
    def body(path):
        dash.db.db_enabled = lambda: True

        class Conn:
            def close(self):
                pass

        dash.db.connect = lambda: Conn()
        dash.db.fetch_raw_signal_outcome_rows = lambda conn, **kw: _rows(
            "BUY", [0.01] * 25
        )
        dash.export_raw_signal_track_record()
        out = json.loads(path.read_text("utf-8"))
        assert out["available"] is True and out["by_action"]["BUY"]["n"] == 25
        assert "generated_at" in out

    _with_tmp_file(body)


ALL_TESTS = [
    test_positive_negative_inconclusive_insufficient,
    test_summary_numbers,
    test_dates_not_rows_drive_threshold,
    test_outliers_and_bad_rows_excluded,
    test_per_ticker_groups,
    test_empty_is_unavailable,
    test_export_db_disabled_writes_marker_once,
    test_export_unreachable_and_query_error_keep_last_good,
    test_export_writes_payload,
]


def main() -> int:
    failures = 0
    for t in ALL_TESTS:
        try:
            t()
            print(f"PASS {t.__name__}")
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"FAIL {t.__name__}: {type(exc).__name__}: {exc}")
    print(f"\n{len(ALL_TESTS) - failures}/{len(ALL_TESTS)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
