import json
import math
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .config import (
    BACKTEST_GATE_CONFIG,
    BASE_DIR,
    DOCS_DIR,
    STATE_FILE,
    TICKERS,
    get_label_config,
    get_model_runtime_config,
)
from .data_loader import load_data
from .model import add_features
from . import db, model_store, performance
from .db_records import summarize_performance
from .execution import EXECUTION_CONTRACT_VERSION, execution_contract_metadata
from .timeutil import JST

MAX_HISTORY_DAYS = 30
MAX_DASHBOARD_ROWS = 500
RUN_DATE_ENV = "RUN_DATE_JST"

# Signal fields dropped from state.json / dashboard_index.json / tickers/*.json.
#
# `threshold_optimization` is ~3.3KB of gate-tuning diagnostics per signal, and
# the dashboard keeps 30 days x ~50 tickers of it — 33% of docs/tickers, which
# is what pushed the total past the watchdog's 10MB guard on 2026-08-17. No
# dashboard consumer reads it: the frontend declares it as an unused optional
# type, and db_records maps a fixed field list that excludes it. The durable
# audit trail stays in docs/backtest_report.json (today) and the immutable
# data/models/<version>/<ticker>/ticker_metadata.json evidence addressed by each
# signal's gate_evidence_sha256 (history).
DASHBOARD_SIGNAL_DROP_FIELDS = ("threshold_optimization",)

DASHBOARD_INDEX_FILE = DOCS_DIR / "dashboard_index.json"
TICKER_EXPORT_DIR = DOCS_DIR / "tickers"
LEGACY_HISTORY_FILE = DOCS_DIR / "history_data.json"
PERFORMANCE_FILE = DOCS_DIR / "performance_summary.json"
PERFORMANCE_DETAIL_FILE = DOCS_DIR / "performance_detail.json"
SIGNAL_OUTCOMES_RECENT_FILE = DOCS_DIR / "signal_outcomes_recent.json"
RAW_SIGNAL_TRACK_RECORD_FILE = DOCS_DIR / "raw_signal_track_record.json"
MODEL_QUALITY_FILE = DOCS_DIR / "model_quality.json"
DRIFT_REPORT_FILE = DOCS_DIR / "drift_report.json"
PORTFOLIO_LATEST_FILE = DOCS_DIR / "portfolio_latest.json"
PORTFOLIO_BACKTEST_FILE = DOCS_DIR / "portfolio_backtest.json"
EXPORT_COLUMNS = [
    "date",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "ma_5",
    "ma_20",
    "ma_60",
    "rsi",
]


def _summary_accounting_method() -> dict:
    """Describe the one-session, non-overlapping curve in the compact summary."""
    return {
        "name": performance.ACCOUNTING_METHOD,
        "selection": "daily_horizon_1_cohorts",
        "horizon_days": 1,
        "overlapping_horizon_returns_compounded": False,
        **performance.equity_cost_metadata(
            BACKTEST_GATE_CONFIG.get("cost_bps", 10.0),
            BACKTEST_GATE_CONFIG.get("slippage_bps", 5.0),
        ),
    }


def _performance_execution_contract() -> dict:
    metadata = execution_contract_metadata(
        cost_bps=BACKTEST_GATE_CONFIG.get("cost_bps", 10.0),
        slippage_bps=BACKTEST_GATE_CONFIG.get("slippage_bps", 5.0),
    )
    metadata["return_basis"] = "net_after_entry_exit_costs"
    metadata["cost_treatment"] = "deducted_from_performance_equity"
    return metadata


def _detail_unavailable_metadata(horizon: int = 5) -> dict:
    """Keep unavailable detail artifacts on the same auditable v2 schema."""
    accounting = {
        "name": performance.ACCOUNTING_METHOD,
        "selection": "eval_date_non_overlap",
        "fallback_reason": None,
        "horizon_days": int(horizon),
        "eligible_cohorts": 0,
        "selected_cohorts": 0,
        "overlapping_horizon_returns_compounded": False,
        "capital_per_cohort": 1.0,
        **performance.equity_cost_metadata(
            BACKTEST_GATE_CONFIG.get("cost_bps", 10.0),
            BACKTEST_GATE_CONFIG.get("slippage_bps", 5.0),
        ),
    }
    return {
        "execution_contract": _performance_execution_contract(),
        "contract_coverage": _outcome_contract_coverage([]),
        "accounting_method": accounting,
        "benchmark_coverage": {
            "basis": "same_execution_window_only",
            "selected_cohorts": 0,
            "available_cohorts": 0,
            "coverage_ratio": None,
            "reason": "no_selected_cohorts",
        },
        "benchmark_unavailable_reason": "no_selected_cohorts",
    }


def _outcome_contract_coverage(rows: list[dict]) -> dict:
    """Return the same execution-contract coverage shape as performance detail."""
    counts: dict[str, int] = {}
    has_explicit_version = False
    for row in rows:
        version = row.get("contract_version")
        if version:
            has_explicit_version = True
            key = str(version)
        else:
            key = "unversioned"
        counts[key] = counts.get(key, 0) + 1

    if has_explicit_version:
        included = sum(
            count
            for version, count in counts.items()
            if version == EXECUTION_CONTRACT_VERSION
        )
        fallback = None
    else:
        included = len(rows)
        fallback = "unversioned_input_assumed_compatible" if rows else None

    return {
        "required_contract_version": EXECUTION_CONTRACT_VERSION,
        "source_counts": dict(sorted(counts.items())),
        "included_rows": included,
        "excluded_rows": len(rows) - included,
        "fallback_assumption": fallback,
    }


def _atomic_write_json(path: Path, payload: Any, indent: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f".{path.name}.tmp")
    with temp_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=indent)
    temp_path.replace(path)


def _slim_signal(signal: dict[str, Any]) -> dict[str, Any]:
    """Copy a signal without the fields the dashboard does not publish.

    Copies rather than mutates: ``main.py`` hands the same dicts to the
    notifier, the daily digest and ``db.record_run`` before ``update_dashboard``.

    Top-level keys only. A nested drop path would have to rebuild the inner
    dicts too, and the unchanged-object fast path below would hand back a
    caller-owned object that still carries the nested field.
    """
    if not any(field in signal for field in DASHBOARD_SIGNAL_DROP_FIELDS):
        return signal
    return {k: v for k, v in signal.items() if k not in DASHBOARD_SIGNAL_DROP_FIELDS}


def _normalize_signals(signals: Any, allowed_tickers: set[str] | None = None):
    """
    Keep signal list stable, remove duplicate tickers in a day,
    optionally filter by allowed tickers, and drop unpublished fields.
    """
    if not isinstance(signals, list):
        return []

    normalized = []
    seen_tickers = set()

    for signal in signals:
        if not isinstance(signal, dict):
            continue

        ticker = signal.get("ticker")
        if not isinstance(ticker, str) or not ticker:
            continue

        if allowed_tickers is not None and ticker not in allowed_tickers:
            continue

        if ticker in seen_tickers:
            continue
        seen_tickers.add(ticker)

        normalized.append(_slim_signal(signal))

    return normalized


def _normalize_history(history: Any, allowed_tickers: set[str] | None = None):
    """
    Ensure history has at most one entry per date and valid structure.
    """
    if not isinstance(history, list):
        return []

    normalized = []
    seen_dates = set()

    for entry in history:
        if not isinstance(entry, dict):
            continue

        date = entry.get("date")
        if not isinstance(date, str) or not date or date in seen_dates:
            continue

        seen_dates.add(date)
        normalized.append(
            {
                "date": date,
                "signals": _normalize_signals(
                    entry.get("signals", []),
                    allowed_tickers=allowed_tickers,
                ),
            }
        )

        if len(normalized) >= MAX_HISTORY_DAYS:
            break

    return normalized


def _ticker_signal_history(
    normalized_history: list[dict[str, Any]],
    ticker_code: str,
) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for day_entry in normalized_history:
        signals = day_entry.get("signals", [])
        if not isinstance(signals, list):
            continue
        for signal in signals:
            if isinstance(signal, dict) and signal.get("ticker") == ticker_code:
                entries.append({"date": day_entry["date"], "signal": signal})
                break
    return entries


def _to_dashboard_records(df: pd.DataFrame) -> list[dict[str, Any]]:
    export_cols = [col for col in EXPORT_COLUMNS if col in df.columns]
    if not export_cols:
        return []

    trimmed = df[export_cols].tail(MAX_DASHBOARD_ROWS).copy()
    trimmed["date"] = pd.to_datetime(trimmed["date"]).dt.strftime("%Y-%m-%d")
    trimmed = trimmed.replace({np.nan: None})
    return trimmed.to_dict(orient="records")


def _calc_avg_volume(records: list[dict[str, Any]], window: int = 20) -> float | None:
    recent = records[-window:]
    volumes: list[float] = []
    for row in recent:
        volume = row.get("volume")
        if isinstance(volume, (int, float)) and not isinstance(volume, bool):
            volumes.append(float(volume))

    if not volumes:
        return None
    return float(sum(volumes) / len(volumes))


def _latest_change(records: list[dict[str, Any]]) -> tuple[float | None, float | None]:
    """Return (prev_close, change_pct) from the last two records, or (None, None)."""
    if len(records) < 2:
        return None, None
    prev = records[-2].get("close")
    last = records[-1].get("close")
    for value in (prev, last):
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
        ):
            return None, None
    prev_f = float(prev)
    last_f = float(last)
    if prev_f == 0:
        return None, None
    return prev_f, (last_f - prev_f) / prev_f


def _sync_dev_public_assets() -> None:
    # Also copy to web/public/ for local development (npm run dev).
    dev_public_dir = BASE_DIR / "web" / "public"
    if not dev_public_dir.exists():
        return

    if DASHBOARD_INDEX_FILE.exists():
        shutil.copy2(DASHBOARD_INDEX_FILE, dev_public_dir / "dashboard_index.json")

    dev_ticker_dir = dev_public_dir / "tickers"
    if dev_ticker_dir.exists():
        shutil.rmtree(dev_ticker_dir)
    if TICKER_EXPORT_DIR.exists():
        shutil.copytree(TICKER_EXPORT_DIR, dev_ticker_dir)

    legacy_file = dev_public_dir / "history_data.json"
    if legacy_file.exists():
        legacy_file.unlink(missing_ok=True)


def _resolve_run_date_jst(now_jst: datetime) -> str:
    override = os.getenv(RUN_DATE_ENV, "").strip()
    if not override:
        return now_jst.strftime("%Y-%m-%d")
    try:
        datetime.strptime(override, "%Y-%m-%d")
    except ValueError:
        print(f"Invalid {RUN_DATE_ENV}={override!r}; falling back to current JST date.")
        return now_jst.strftime("%Y-%m-%d")
    return override


def update_dashboard(signals):
    """
    Update state.json and export lightweight dashboard JSON assets.
    """
    # 1. Update state.json (history of signals).
    update_state(signals)

    # 2. Export dashboard_index.json + tickers/{code}.json.
    export_dashboard_data()

    # 3. Phase 0: export realized-performance summary from the DB (best-effort).
    export_performance_summary()

    # 4. Phase 1: export model-quality summary from the active model artifact.
    export_model_quality()


def update_state(signals):
    """
    Update state.json with new signals.
    """
    allowed_tickers = {t["code"] for t in TICKERS}

    if STATE_FILE.exists():
        with STATE_FILE.open("r", encoding="utf-8") as f:
            state = json.load(f)
        if not isinstance(state, dict):
            state = {"history": [], "last_update": ""}
    else:
        state = {"history": [], "last_update": ""}

    history = _normalize_history(
        state.get("history", []), allowed_tickers=allowed_tickers
    )

    # Use JST so retry guard (which also uses JST) can detect same-day updates correctly.
    now_jst = datetime.now(JST)
    today_str = now_jst.strftime("%Y-%m-%d %H:%M:%S")
    today_date = _resolve_run_date_jst(now_jst)

    day_entry = {
        "date": today_date,
        "signals": _normalize_signals(signals, allowed_tickers=allowed_tickers),
    }

    # Replace today's entry when re-running in the same day.
    history = [entry for entry in history if entry["date"] != today_date]
    history.insert(0, day_entry)

    state["last_update"] = today_str
    state["history"] = history[:MAX_HISTORY_DAYS]
    _atomic_write_json(STATE_FILE, state, indent=2)


def export_dashboard_data():
    """
    Export dashboard index and per-ticker detail files.
    """
    allowed_tickers = {t["code"] for t in TICKERS}

    state: dict[str, Any] = {}
    if STATE_FILE.exists():
        with STATE_FILE.open("r", encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            state = loaded

    normalized_history = _normalize_history(
        state.get("history", []), allowed_tickers=allowed_tickers
    )
    if state.get("history") != normalized_history:
        state["history"] = normalized_history
        _atomic_write_json(STATE_FILE, state, indent=2)

    if TICKER_EXPORT_DIR.exists():
        shutil.rmtree(TICKER_EXPORT_DIR)
    TICKER_EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    last_update = state.get("last_update", "")
    dashboard_index = {
        "last_update": last_update,
        "tickers": {},
    }

    for ticker_info in TICKERS:
        code = ticker_info["code"]
        name = ticker_info["name"]
        signal_history = _ticker_signal_history(normalized_history, code)
        latest_signal = signal_history[0]["signal"] if signal_history else None

        records: list[dict[str, Any]] = []
        try:
            df = load_data(code)
            if df is not None and not df.empty:
                # Add features without dropping NaNs to preserve chart continuity.
                featured = add_features(df, dropna=False)
                records = _to_dashboard_records(featured)
        except Exception as e:  # noqa: BLE001
            # One unreadable parquet must not abort the whole export: the
            # daily job runs this after the digest and DB write, so a crash
            # here skips the commit and makes the retry re-send the digest.
            # The ticker keeps its signals and simply has no chart rows.
            print(
                f"Dashboard export: price data for {code} unavailable "
                f"({type(e).__name__}: {e}); exporting without chart rows"
            )
            records = []

        latest_data = records[-1] if records else None
        avg_volume_20 = _calc_avg_volume(records, window=20)
        prev_close, change_pct = _latest_change(records)

        ticker_payload = {
            "last_update": last_update,
            "ticker": code,
            "name": name,
            "latest_signal": latest_signal,
            "signals": signal_history,
            "data": records,
        }
        _atomic_write_json(TICKER_EXPORT_DIR / f"{code}.json", ticker_payload)

        dashboard_index["tickers"][code] = {
            "ticker": code,
            "name": name,
            "latest_data": latest_data,
            "avg_volume_20": avg_volume_20,
            "prev_close": prev_close,
            "change_pct": change_pct,
            "latest_signal": latest_signal,
            "data_file": f"tickers/{code}.json",
            "rows": len(records),
        }

    _atomic_write_json(DASHBOARD_INDEX_FILE, dashboard_index)

    if LEGACY_HISTORY_FILE.exists():
        LEGACY_HISTORY_FILE.unlink(missing_ok=True)

    print(f"Dashboard index exported to {DASHBOARD_INDEX_FILE}")
    print(f"Ticker detail files exported to {TICKER_EXPORT_DIR}")
    _sync_dev_public_assets()


def export_history_data():
    """
    Backward-compatible wrapper.
    """
    export_dashboard_data()


def export_performance_summary():
    """
    Write docs/performance_summary.json from the measurement DB. Best-effort:
    if the DB is disabled or unreachable, write an "unavailable" marker and
    keep the previous summary untouched on disk if present.
    """
    now_str = datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S")

    if not db.db_enabled():
        if not PERFORMANCE_FILE.exists():
            _atomic_write_json(
                PERFORMANCE_FILE,
                {
                    "available": False,
                    "reason": "db_disabled",
                    "generated_at": now_str,
                    "execution_contract": _performance_execution_contract(),
                    "accounting_method": _summary_accounting_method(),
                },
                indent=2,
            )
        return

    try:
        conn = db.connect()
    except Exception as exc:  # noqa: BLE001
        print(
            f"performance_summary: DB unreachable ({type(exc).__name__}); leaving file as-is."
        )
        if not PERFORMANCE_FILE.exists():
            _atomic_write_json(
                PERFORMANCE_FILE,
                {
                    "available": False,
                    "reason": "db_unreachable",
                    "generated_at": now_str,
                    "execution_contract": _performance_execution_contract(),
                    "accounting_method": _summary_accounting_method(),
                },
                indent=2,
            )
        return

    try:
        rows = db.fetch_outcome_rows(conn)
        summary = summarize_performance(
            rows,
            curve_horizon=1,
            cost_bps=BACKTEST_GATE_CONFIG.get("cost_bps", 10.0),
            slippage_bps=BACKTEST_GATE_CONFIG.get("slippage_bps", 5.0),
        )
        size_mb = db.db_size_mb(conn)
        warn_mb = float(os.getenv("TRADER_DB_STORAGE_WARN_MB", "400"))
        payload = {
            "available": True,
            "generated_at": now_str,
            "as_of": _resolve_run_date_jst(datetime.now(JST)),
            "execution_contract": _performance_execution_contract(),
            "accounting_method": _summary_accounting_method(),
            "n_long_signals": summary["n_long_signals"],
            "horizons": summary["horizons"],
            "equity_curve": summary["equity_curve"],
            "db_size_mb": size_mb,
            "storage_warning": size_mb >= warn_mb,
        }
        if payload["storage_warning"]:
            print(f"WARNING: DB size {size_mb}MB >= {warn_mb}MB threshold.")
        _atomic_write_json(PERFORMANCE_FILE, payload, indent=2)
        print(f"Performance summary exported to {PERFORMANCE_FILE}")
    except Exception as exc:  # noqa: BLE001
        print(
            f"performance_summary: export failed (ignored): {type(exc).__name__}: {exc}"
        )
    finally:
        conn.close()


def export_performance_detail():
    """
    Write docs/performance_detail.json (Phase 3). Best-effort: on DB disabled or
    unreachable, only write an unavailable marker if the file does not already
    exist (preserve last-good).
    """
    now_str = datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S")

    if not db.db_enabled():
        if not PERFORMANCE_DETAIL_FILE.exists():
            _atomic_write_json(
                PERFORMANCE_DETAIL_FILE,
                {
                    "available": False,
                    "reason": "db_disabled",
                    "generated_at": now_str,
                    **_detail_unavailable_metadata(),
                },
                indent=2,
            )
        return

    try:
        conn = db.connect()
    except Exception as exc:  # noqa: BLE001
        print(
            f"performance_detail: DB unreachable ({type(exc).__name__}); leaving file as-is."
        )
        if not PERFORMANCE_DETAIL_FILE.exists():
            _atomic_write_json(
                PERFORMANCE_DETAIL_FILE,
                {
                    "available": False,
                    "reason": "db_unreachable",
                    "generated_at": now_str,
                    **_detail_unavailable_metadata(),
                },
                indent=2,
            )
        return

    try:
        horizon = 5
        history_days = int(os.getenv("TRADER_PERF_HISTORY_DAYS", "180") or 180)
        n_bins = int(os.getenv("TRADER_PERF_RELIABILITY_BINS", "10") or 10)

        rows = db.fetch_outcome_detail_rows(
            conn, horizon_days=horizon, history_days=history_days
        )
        reliability_data = db.fetch_signal_reliability_rows(
            conn, horizon_days=horizon, history_days=history_days
        )
        pred_rows = reliability_data["rows"]

        if not rows:
            _atomic_write_json(
                PERFORMANCE_DETAIL_FILE,
                {
                    "available": False,
                    "reason": "insufficient_data",
                    "generated_at": now_str,
                    **_detail_unavailable_metadata(horizon),
                },
                indent=2,
            )
        else:
            detail = performance.build_performance_detail(
                rows,
                pred_rows,
                horizon,
                history_days,
                n_bins,
                cost_bps=BACKTEST_GATE_CONFIG.get("cost_bps", 10.0),
                slippage_bps=BACKTEST_GATE_CONFIG.get("slippage_bps", 5.0),
            )
            detail["reliability"]["provenance"] = reliability_data["provenance"]
            detail["benchmark_unavailable_reason"] = (
                detail.get("benchmark_coverage") or {}
            ).get("reason")
            payload = {
                "available": True,
                "generated_at": now_str,
                "as_of": _resolve_run_date_jst(datetime.now(JST)),
                **detail,
            }
            _atomic_write_json(PERFORMANCE_DETAIL_FILE, payload, indent=2)
            print(f"Performance detail exported to {PERFORMANCE_DETAIL_FILE}")
    except Exception as exc:  # noqa: BLE001
        print(
            f"performance_detail: export failed (ignored): {type(exc).__name__}: {exc}"
        )
    finally:
        conn.close()


def export_signal_outcomes_recent():
    """
    Write docs/signal_outcomes_recent.json (Phase 3). Best-effort: on DB disabled or
    unreachable, only write an unavailable marker if the file does not already
    exist (preserve last-good).
    """
    now_str = datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S")

    if not db.db_enabled():
        if not SIGNAL_OUTCOMES_RECENT_FILE.exists():
            _atomic_write_json(
                SIGNAL_OUTCOMES_RECENT_FILE,
                {
                    "available": False,
                    "reason": "db_disabled",
                    "generated_at": now_str,
                    "execution_contract": execution_contract_metadata(),
                    "contract_coverage": _outcome_contract_coverage([]),
                },
                indent=2,
            )
        return

    try:
        conn = db.connect()
    except Exception as exc:  # noqa: BLE001
        print(
            f"signal_outcomes_recent: DB unreachable ({type(exc).__name__}); leaving file as-is."
        )
        if not SIGNAL_OUTCOMES_RECENT_FILE.exists():
            _atomic_write_json(
                SIGNAL_OUTCOMES_RECENT_FILE,
                {
                    "available": False,
                    "reason": "db_unreachable",
                    "generated_at": now_str,
                    "execution_contract": execution_contract_metadata(),
                    "contract_coverage": _outcome_contract_coverage([]),
                },
                indent=2,
            )
        return

    try:
        history_days = int(os.getenv("TRADER_PERF_HISTORY_DAYS", "180") or 180)
        rows = db.fetch_outcome_detail_rows(
            conn, horizon_days=5, history_days=history_days
        )
        recent = performance.build_recent_outcomes(rows, limit=200)

        if not recent:
            _atomic_write_json(
                SIGNAL_OUTCOMES_RECENT_FILE,
                {
                    "available": False,
                    "reason": "insufficient_data",
                    "generated_at": now_str,
                    "execution_contract": execution_contract_metadata(),
                    "contract_coverage": _outcome_contract_coverage(rows),
                },
                indent=2,
            )
        else:
            payload = {
                "available": True,
                "generated_at": now_str,
                "execution_contract": performance.recent_outcomes_execution_contract(
                    recent
                ),
                "contract_coverage": _outcome_contract_coverage(rows),
                "rows": recent,
            }
            _atomic_write_json(SIGNAL_OUTCOMES_RECENT_FILE, payload, indent=2)
            print(f"Signal outcomes recent exported to {SIGNAL_OUTCOMES_RECENT_FILE}")
    except Exception as exc:  # noqa: BLE001
        print(
            f"signal_outcomes_recent: export failed (ignored): {type(exc).__name__}: {exc}"
        )
    finally:
        conn.close()


RAW_TRACK_RECORD_ACTIONS = ("BUY", "MILD_BUY", "HOLD", "MILD_SELL", "SELL")
RAW_TRACK_RECORD_HORIZON = 5
RAW_TRACK_RECORD_HISTORY_DAYS = 180
# A group needs this many distinct market dates before any number is shown.
RAW_TRACK_RECORD_MIN_DATES = 20
# |realized_ret| at or above this is treated as a corporate-action artefact
# (e.g. a split settled across the adjustment) and excluded from every group.
RAW_TRACK_RECORD_OUTLIER_ABS_RET = 0.5
RAW_TRACK_RECORD_CONFIDENCE = 0.90
RAW_TRACK_RECORD_BOOTSTRAP_SAMPLES = 2000


def _round_or_none(value, digits: int = 6):
    if value is None:
        return None
    value = float(value)
    if not math.isfinite(value):
        return None
    return round(value, digits)


def _raw_track_record_group(rows: list[dict], horizon_days: int) -> dict:
    """Summary + chance verdict for one (action) or (ticker, action) group.

    The verdict works on the date-averaged excess series (names on the same
    date share market moves, so rows are not independent) with the same
    circular block bootstrap the KPI gate uses, applied to both tails.
    """
    from .backtest import _block_bootstrap_mean_lower_bound

    n = len(rows)
    by_date: dict[str, list[float]] = {}
    for row in rows:
        by_date.setdefault(row["as_of_date"], []).append(row["excess_ret"])
    n_dates = len(by_date)
    group = {"n": n, "n_dates": n_dates}
    if n_dates < RAW_TRACK_RECORD_MIN_DATES:
        group.update(
            {
                "win_rate": None,
                "avg_ret": None,
                "avg_excess": None,
                "excess_win_rate": None,
                "excess_lower": None,
                "excess_upper": None,
                "verdict": "insufficient",
            }
        )
        return group

    realized = [row["realized_ret"] for row in rows]
    excess = [row["excess_ret"] for row in rows]
    daily = [float(np.mean(by_date[d])) for d in sorted(by_date)]
    block = max(1, int(horizon_days))
    lower = _block_bootstrap_mean_lower_bound(
        daily,
        block_days=block,
        n_samples=RAW_TRACK_RECORD_BOOTSTRAP_SAMPLES,
        confidence=RAW_TRACK_RECORD_CONFIDENCE,
    )
    neg_lower = _block_bootstrap_mean_lower_bound(
        [-v for v in daily],
        block_days=block,
        n_samples=RAW_TRACK_RECORD_BOOTSTRAP_SAMPLES,
        confidence=RAW_TRACK_RECORD_CONFIDENCE,
    )
    upper = None if neg_lower is None else -neg_lower
    if lower is None or upper is None:
        verdict = "insufficient"
    elif lower > 0:
        verdict = "positive"
    elif upper < 0:
        verdict = "negative"
    else:
        verdict = "inconclusive"
    group.update(
        {
            "win_rate": _round_or_none(np.mean([r > 0 for r in realized]), 4),
            "avg_ret": _round_or_none(np.mean(realized)),
            "avg_excess": _round_or_none(np.mean(excess)),
            "excess_win_rate": _round_or_none(np.mean([e > 0 for e in excess]), 4),
            "excess_lower": _round_or_none(lower),
            "excess_upper": _round_or_none(upper),
            "verdict": verdict,
        }
    )
    return group


def build_raw_signal_track_record(
    rows: list[dict], horizon_days: int = RAW_TRACK_RECORD_HORIZON
) -> dict:
    """Aggregate pre-gate judgments into the dashboard track-record payload.

    Pure function (no I/O). ``rows`` come from
    ``db.fetch_raw_signal_outcome_rows``. Unknown actions, non-finite values
    and corporate-action outliers are dropped; the outlier count is reported.
    """
    clean: list[dict] = []
    excluded_outliers = 0
    for row in rows:
        action = row.get("raw_action")
        ticker = row.get("ticker")
        as_of = row.get("as_of_date")
        if action not in RAW_TRACK_RECORD_ACTIONS or not ticker or not as_of:
            continue
        try:
            realized = float(row.get("realized_ret"))
            excess = float(row.get("excess_ret"))
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(realized) and math.isfinite(excess)):
            continue
        if abs(realized) >= RAW_TRACK_RECORD_OUTLIER_ABS_RET:
            excluded_outliers += 1
            continue
        clean.append(
            {
                "ticker": ticker,
                "as_of_date": str(as_of),
                "raw_action": action,
                "realized_ret": realized,
                "excess_ret": excess,
                "benchmark_basis": row.get("benchmark_basis"),
            }
        )

    if not clean:
        return {"available": False, "reason": "insufficient_data"}

    by_action: dict[str, dict] = {}
    for action in RAW_TRACK_RECORD_ACTIONS:
        group_rows = [r for r in clean if r["raw_action"] == action]
        if group_rows:
            by_action[action] = _raw_track_record_group(group_rows, horizon_days)

    by_ticker: dict[str, dict[str, dict]] = {}
    for ticker in sorted({r["ticker"] for r in clean}):
        ticker_rows = [r for r in clean if r["ticker"] == ticker]
        groups = {}
        for action in RAW_TRACK_RECORD_ACTIONS:
            group_rows = [r for r in ticker_rows if r["raw_action"] == action]
            if group_rows:
                groups[action] = _raw_track_record_group(group_rows, horizon_days)
        by_ticker[ticker] = groups

    dates = sorted({r["as_of_date"] for r in clean})
    bases = sorted({r["benchmark_basis"] for r in clean if r["benchmark_basis"]})
    return {
        "available": True,
        "horizon_days": int(horizon_days),
        "contract_version": EXECUTION_CONTRACT_VERSION,
        "benchmark_basis": bases[0] if len(bases) == 1 else bases,
        "window_start": dates[0],
        "window_end": dates[-1],
        "min_dates": RAW_TRACK_RECORD_MIN_DATES,
        "confidence": RAW_TRACK_RECORD_CONFIDENCE,
        "excluded_outliers": excluded_outliers,
        "by_action": by_action,
        "by_ticker": by_ticker,
    }


def export_raw_signal_track_record(conn=None) -> None:
    """Write docs/raw_signal_track_record.json (display only).

    Best-effort and never raises: with the DB disabled or unreachable, or on
    any query error, the last-good file is kept (an ``available: false``
    marker is written only when no file exists yet). Signals, the KPI gate,
    notifications and Phase 2 never read this file.
    """
    now_str = datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S")

    def _mark_unavailable(reason: str) -> None:
        if not RAW_SIGNAL_TRACK_RECORD_FILE.exists():
            _atomic_write_json(
                RAW_SIGNAL_TRACK_RECORD_FILE,
                {"available": False, "reason": reason, "generated_at": now_str},
                indent=2,
            )

    try:
        own_conn = conn is None
        if own_conn:
            if not db.db_enabled():
                _mark_unavailable("db_disabled")
                return
            try:
                conn = db.connect()
            except Exception as exc:  # noqa: BLE001
                print(
                    "raw_signal_track_record: DB unreachable "
                    f"({type(exc).__name__}); leaving file as-is."
                )
                _mark_unavailable("db_unreachable")
                return
        try:
            rows = db.fetch_raw_signal_outcome_rows(
                conn,
                horizon_days=RAW_TRACK_RECORD_HORIZON,
                history_days=RAW_TRACK_RECORD_HISTORY_DAYS,
            )
        finally:
            if own_conn:
                conn.close()
        payload = build_raw_signal_track_record(rows)
        payload["generated_at"] = now_str
        if not payload.get("available") and RAW_SIGNAL_TRACK_RECORD_FILE.exists():
            print("raw_signal_track_record: no usable rows; leaving file as-is.")
            return
        _atomic_write_json(RAW_SIGNAL_TRACK_RECORD_FILE, payload, indent=2)
        print(f"Raw signal track record exported to {RAW_SIGNAL_TRACK_RECORD_FILE}")
    except Exception as exc:  # noqa: BLE001 — display only; never fail the caller
        print(
            "raw_signal_track_record export failed (ignored): "
            f"{type(exc).__name__}: {exc}"
        )


def _median(values):
    nums = [
        v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)
    ]
    if not nums:
        return None
    nums = sorted(nums)
    mid = len(nums) // 2
    if len(nums) % 2:
        return float(nums[mid])
    return float((nums[mid - 1] + nums[mid]) / 2.0)


def _load_drift_overlay() -> dict:
    if not DRIFT_REPORT_FILE.exists():
        return {}
    try:
        data = json.loads(DRIFT_REPORT_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def export_model_quality():
    """
    Write docs/model_quality.json (Phase 1). Sourced from the committed active
    model artifact's metadata (so it works without a DB), enriched with the
    drift report when present. When no active model exists the file is marked
    unavailable and the dashboard card hides itself.
    """
    now_str = datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S")

    active = model_store.read_active_model()
    if not active:
        _atomic_write_json(
            MODEL_QUALITY_FILE,
            {
                "available": False,
                "reason": "no_active_model",
                "generated_at": now_str,
            },
            indent=2,
        )
        return

    compatibility = model_store.validate_runtime_active_phase1(
        active,
        model_config=get_model_runtime_config(),
        label_config=get_label_config(),
        gate_config=BACKTEST_GATE_CONFIG,
    )
    if not compatibility["compatible"]:
        _atomic_write_json(
            MODEL_QUALITY_FILE,
            {
                "available": False,
                "reason": "active_model_incompatible",
                "generated_at": now_str,
                "active_model_version": active.get("version"),
                "incompatibilities": compatibility["reasons"],
            },
            indent=2,
        )
        return

    version = active.get("version")
    meta = model_store.read_version_metadata(version) or {}
    cv_by_ticker = (meta.get("cv_metrics") or {}).get("by_ticker") or {}

    drift = _load_drift_overlay()
    drift_by = (
        drift.get("by_ticker", {}) if isinstance(drift.get("by_ticker"), dict) else {}
    )

    allowed = {t["code"] for t in TICKERS}
    by_ticker: dict[str, Any] = {}
    briers: list[float] = []
    ics: list[float] = []
    any_warning = False

    for code, metrics in cv_by_ticker.items():
        if code not in allowed or not isinstance(metrics, dict):
            continue
        cal = metrics.get("calibration") or {}
        drift_row = (
            drift_by.get(code, {}) if isinstance(drift_by.get(code), dict) else {}
        )
        warning = bool(drift_row.get("warning", False))
        any_warning = any_warning or warning

        brier = metrics.get("brier")
        ic = metrics.get("ic")
        if isinstance(brier, (int, float)):
            briers.append(brier)
        if isinstance(ic, (int, float)):
            ics.append(ic)

        by_ticker[code] = {
            "brier": brier,
            "brier_raw": metrics.get("brier_raw"),
            "ic": ic,
            "auc": metrics.get("auc"),
            "calibration_rows": cal.get("rows"),
            "psi_max": drift_row.get("psi_max"),
            "warning": warning,
        }

    drift_warning = bool(drift.get("breached")) or any_warning
    payload = {
        "available": True,
        "generated_at": now_str,
        "active_model_version": version,
        "horizon_days": active.get("horizon_days") or meta.get("horizon_days"),
        "summary": {
            "tickers": len(by_ticker),
            "median_brier": _median(briers),
            "median_ic": _median(ics),
            "drift_warning": drift_warning,
        },
        "by_ticker": by_ticker,
    }
    _atomic_write_json(MODEL_QUALITY_FILE, payload, indent=2)
    print(f"Model quality summary exported to {MODEL_QUALITY_FILE}")


# --- Phase 2: portfolio dashboard exports ----------------------------------


def export_portfolio_latest(
    snapshot, *, run_date=None, reason=None, generated_at=None, output_path=None
):
    """
    Write docs/portfolio_latest.json from a ``build_portfolio_snapshot`` result.

    Available: when ``snapshot`` is present and its status is ``"ok"`` the file
    is ``{"available": True, "generated_at": ..., **snapshot}`` (the snapshot
    already carries run_date/as_of_date/mode/status/positions/etc.).

    Unavailable: when ``snapshot is None`` OR its status is not ``"ok"`` (e.g.
    a Phase 2 fallback), the file is ``{"available": False, "reason": <reason or
    status>, "generated_at": ...}``. Pass ``reason`` to surface the fallback
    cause (e.g. ``"insufficient_universe"``).

    ``generated_at`` is only stamped when supplied — this function never calls
    ``datetime.now`` so tests stay deterministic (the caller passes a JST
    timestamp). ``run_date`` is stamped onto the unavailable payload too so the
    card can show the date. Written atomically (indent=2). Returns the path str.
    """
    path = Path(output_path) if output_path is not None else PORTFOLIO_LATEST_FILE

    if snapshot is not None and snapshot.get("status") == "ok":
        payload: dict[str, Any] = {"available": True}
        payload.update(snapshot)
    else:
        resolved_reason = reason
        if resolved_reason is None and snapshot is not None:
            resolved_reason = snapshot.get("status")
        payload = {"available": False, "reason": resolved_reason}
        if run_date is not None:
            payload["run_date"] = run_date

    if generated_at:
        payload["generated_at"] = generated_at

    _atomic_write_json(path, payload, indent=2)
    print(f"Portfolio snapshot exported to {path} (available={payload['available']})")
    return str(path)


def export_portfolio_backtest(
    result, *, model_version=None, run_date=None, generated_at=None, output_path=None
):
    """
    Write docs/portfolio_backtest.json from a ``run_portfolio_backtest`` result.

    Thin delegate to ``portfolio_backtest.write_portfolio_backtest_report`` so
    the docs export lives in the dashboard module per convention; the report
    logic (available true/false, atomic write) is owned there. Returns the path.
    """
    from .portfolio_backtest import write_portfolio_backtest_report

    out = str(output_path) if output_path is not None else str(PORTFOLIO_BACKTEST_FILE)
    return write_portfolio_backtest_report(
        result,
        output_path=out,
        model_version=model_version,
        run_date=run_date,
        generated_at=generated_at,
    )
