import os
import warnings
import yaml
from pathlib import Path
from dotenv import load_dotenv

from .env import get_env_bool, get_env_float, get_env_int

# Base paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DOCS_DIR = BASE_DIR / "docs"
TICKERS_FILE = BASE_DIR / "tickers.yml"
STATE_FILE = DOCS_DIR / "state.json"

# Load .env file (no-op if the file doesn't exist)
load_dotenv(BASE_DIR / ".env")

# Create directories if they don't exist
DATA_DIR.mkdir(exist_ok=True)
DOCS_DIR.mkdir(exist_ok=True)


def load_tickers():
    if not TICKERS_FILE.exists():
        raise FileNotFoundError(
            f"Tickers configuration file not found at {TICKERS_FILE}"
        )

    with open(TICKERS_FILE, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f) or {}

    if not isinstance(config, dict):
        raise ValueError("tickers.yml must contain a YAML mapping")

    raw_tickers = config.get("tickers", [])
    if raw_tickers is None:
        raw_tickers = []
    if not isinstance(raw_tickers, list):
        raise ValueError("tickers.yml field 'tickers' must be a list")

    enabled_tickers = []
    seen_codes = set()
    for idx, ticker in enumerate(raw_tickers):
        label = f"tickers[{idx}]"
        if not isinstance(ticker, dict):
            raise ValueError(f"{label} must be a mapping")

        code = ticker.get("code")
        name = ticker.get("name")
        enabled = ticker.get("enabled", True)

        if not isinstance(code, str) or not code.strip():
            raise ValueError(f"{label}.code must be a non-empty string")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{label}.name must be a non-empty string")
        if not isinstance(enabled, bool):
            raise ValueError(f"{label}.enabled must be a boolean when specified")

        normalized = {
            **ticker,
            "code": code.strip(),
            "name": name.strip(),
            "enabled": enabled,
        }

        if normalized["code"] in seen_codes:
            raise ValueError(
                f"Duplicate ticker code in tickers.yml: {normalized['code']}"
            )
        seen_codes.add(normalized["code"])

        if enabled:
            enabled_tickers.append(normalized)

    settings = config.get("settings", {}) or {}
    if not isinstance(settings, dict):
        raise ValueError(
            "tickers.yml field 'settings' must be a mapping when specified"
        )

    max_tickers = settings.get("max_tickers")

    # max_tickers: null or omitted means "no upper limit".
    if max_tickers is None:
        return enabled_tickers

    try:
        max_tickers = int(max_tickers)
    except (TypeError, ValueError) as e:
        raise ValueError("settings.max_tickers must be an integer or null") from e

    if max_tickers < 1:
        raise ValueError("settings.max_tickers must be >= 1 or null")

    return enabled_tickers[:max_tickers]


def get_line_config():
    return {
        "channel_access_token": os.environ.get("LINE_CHANNEL_ACCESS_TOKEN"),
        "user_id": os.environ.get("LINE_USER_ID"),
        "dashboard_url": os.environ.get(
            "TRADER_DASHBOARD_URL", "https://fukasedaichi.github.io/trader/"
        ).strip(),
    }


def _get_env_float(name, default):
    return get_env_float(name, default, invalid="raise")


def _get_env_int(name, default):
    return get_env_int(name, default, invalid="raise")


def _get_env_bool(name, default):
    return get_env_bool(name, default, invalid="raise")


def _get_env_choice(name, default, choices):
    raw = os.environ.get(name)
    value = (raw if raw not in (None, "") else default).strip().lower()
    if value not in choices:
        allowed = ", ".join(sorted(choices))
        raise ValueError(f"{name} must be one of: {allowed}")
    return value


def _env_is_set(name):
    return os.environ.get(name) not in (None, "")


def _get_env_float_with_legacy_alias(primary, legacy, default):
    """Read a canonical float setting, falling back to a deprecated alias."""
    if _env_is_set(primary):
        return _get_env_float(primary, default)
    if _env_is_set(legacy):
        warnings.warn(
            f"{legacy} is deprecated; use {primary}",
            FutureWarning,
            stacklevel=2,
        )
        return _get_env_float(legacy, default)
    return float(default)


def _get_env_int_with_legacy_alias(primary, legacy, default):
    """Read a canonical integer setting, falling back to a deprecated alias."""
    if _env_is_set(primary):
        return _get_env_int(primary, default)
    if _env_is_set(legacy):
        warnings.warn(
            f"{legacy} is deprecated; use {primary}",
            FutureWarning,
            stacklevel=2,
        )
        return _get_env_int(legacy, default)
    return int(default)


def _get_auto_threshold_objective():
    raw = os.environ.get("TRADER_AUTO_THRESHOLD_OBJECTIVE")
    value = (raw if raw not in (None, "") else "avg_daily_net_return").strip().lower()
    if value == "expectancy":
        warnings.warn(
            "TRADER_AUTO_THRESHOLD_OBJECTIVE=expectancy is deprecated; "
            "using avg_daily_net_return",
            FutureWarning,
            stacklevel=2,
        )
        return "avg_daily_net_return"
    choices = {"avg_daily_net_return", "cagr", "sharpe", "net_return"}
    if value not in choices:
        allowed = ", ".join(sorted(choices))
        raise ValueError(f"TRADER_AUTO_THRESHOLD_OBJECTIVE must be one of: {allowed}")
    return value


def _get_phase1_label_mode():
    raw = os.environ.get("TRADER_LABEL_MODE")
    value = (raw if raw not in (None, "") else "triple_barrier").strip().lower()
    if value == "vol_norm":
        warnings.warn(
            "TRADER_LABEL_MODE=vol_norm is no longer a supported Phase 1 mode; "
            "falling back to triple_barrier",
            RuntimeWarning,
            stacklevel=2,
        )
        return "triple_barrier"
    choices = {"triple_barrier", "binary_1d"}
    if value not in choices:
        allowed = ", ".join(sorted(choices))
        raise ValueError(f"TRADER_LABEL_MODE must be one of: {allowed}")
    return value


def get_backtest_gate_config():
    """
    Runtime config for KPI gate. Defaults are conservative and can be tuned by env vars.
    """
    min_avg_daily_net_return = _get_env_float_with_legacy_alias(
        "TRADER_KPI_MIN_AVG_DAILY_NET_RETURN",
        "TRADER_KPI_MIN_EXPECTANCY",
        0.0001,
    )
    min_round_trips = _get_env_int_with_legacy_alias(
        "TRADER_KPI_MIN_ROUND_TRIPS", "TRADER_KPI_MIN_TRADES", 10
    )
    auto_threshold_min_round_trips = _get_env_int_with_legacy_alias(
        "TRADER_AUTO_THRESHOLD_MIN_ROUND_TRIPS",
        "TRADER_AUTO_THRESHOLD_MIN_TRADES",
        8,
    )
    sample_sufficiency_metric = _get_env_choice(
        "TRADER_KPI_SAMPLE_SUFFICIENCY_METRIC",
        "independent_signal_cohorts",
        {"round_trips", "independent_signal_cohorts"},
    )
    config = {
        "enabled": _get_env_bool("TRADER_KPI_GATE_ENABLED", True),
        "validation_years": _get_env_int("TRADER_BT_VALIDATION_YEARS", 4),
        "val_size": _get_env_int("TRADER_BT_VAL_SIZE", 60),
        "purge_gap": _get_env_int("TRADER_BT_PURGE_GAP", 5),
        "n_folds": _get_env_int("TRADER_BT_FOLDS", 3),
        "train_min_rows": _get_env_int("TRADER_BT_MIN_TRAIN_ROWS", 200),
        "cost_bps": _get_env_float("TRADER_BT_COST_BPS", 10.0),
        "slippage_bps": _get_env_float("TRADER_BT_SLIPPAGE_BPS", 5.0),
        "allow_short": _get_env_bool("TRADER_BT_ALLOW_SHORT", False),
        "min_cagr": _get_env_float("TRADER_KPI_MIN_CAGR", 0.03),
        "min_avg_daily_net_return": min_avg_daily_net_return,
        "max_drawdown": _get_env_float("TRADER_KPI_MAX_DRAWDOWN", 0.25),
        "min_sharpe": _get_env_float("TRADER_KPI_MIN_SHARPE", 0.20),
        # Require the holdout's mean daily net return to stay above zero even at
        # the lower end of a block-bootstrap confidence interval, so a ticker
        # cannot pass on a lucky 60-day holdout alone.
        "require_positive_lower_bound": _get_env_bool(
            "TRADER_KPI_REQUIRE_POSITIVE_LOWER_BOUND", True
        ),
        "bootstrap_confidence": _get_env_float("TRADER_KPI_BOOTSTRAP_CONFIDENCE", 0.90),
        "bootstrap_samples": _get_env_int("TRADER_KPI_BOOTSTRAP_SAMPLES", 2000),
        "min_round_trips": min_round_trips,
        "sample_sufficiency_metric": sample_sufficiency_metric,
        "min_independent_signal_cohorts": _get_env_int(
            "TRADER_KPI_MIN_INDEPENDENT_SIGNAL_COHORTS", 5
        ),
        "auto_threshold_enabled": _get_env_bool("TRADER_AUTO_THRESHOLD_ENABLED", True),
        "auto_threshold_min_round_trips": auto_threshold_min_round_trips,
        "auto_threshold_min_independent_signal_cohorts": _get_env_int(
            "TRADER_AUTO_THRESHOLD_MIN_INDEPENDENT_SIGNAL_COHORTS", 8
        ),
        "auto_threshold_objective": _get_auto_threshold_objective(),
        "auto_threshold_min_gap": _get_env_float("TRADER_AUTO_THRESHOLD_MIN_GAP", 0.05),
    }
    # Deprecated dictionary aliases remain readable by older reports/scripts.
    # Semantics are canonical: completed position episodes and all-day returns.
    config["min_expectancy"] = min_avg_daily_net_return
    config["min_trades"] = min_round_trips
    config["auto_threshold_min_trades"] = auto_threshold_min_round_trips
    return config


def _get_env_str(name, default):
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return str(default)
    return str(raw)


def get_label_config():
    """
    Phase 1 label / target configuration (roadmap §6.1).

    `binary_1d` reproduces the legacy next-day binary target for rollback and
    A/B comparison. `triple_barrier` is the default horizon-aware target.
    The removed `vol_norm` value falls back to `triple_barrier` so a stale
    deployment setting cannot break the daily run.
    """
    return {
        "label_mode": _get_phase1_label_mode(),
        "horizon_days": max(1, _get_env_int("TRADER_TARGET_HORIZON_DAYS", 5)),
        "tb_tp_atr": max(0.0, _get_env_float("TRADER_TB_TP_ATR", 1.5)),
        "tb_sl_atr": max(0.0, _get_env_float("TRADER_TB_SL_ATR", 1.0)),
        "tb_max_days": max(1, _get_env_int("TRADER_TB_MAX_DAYS", 5)),
    }


def get_model_runtime_config():
    """Phase 1 model-mode / calibration / artifact configuration."""
    default_model_dir = str(DATA_DIR / "models")
    return {
        "model_mode": _get_env_choice(
            "TRADER_MODEL_MODE", "auto", {"auto", "legacy", "phase1"}
        ),
        "calibration_mode": _get_env_choice(
            "TRADER_CALIBRATION_MODE", "none", {"isotonic", "none"}
        ),
        "macro_features_enabled": _get_env_bool("TRADER_MACRO_FEATURES_ENABLED", True),
        "model_dir": _get_env_str("TRADER_MODEL_DIR", default_model_dir),
        "active_model_file": _get_env_str(
            "TRADER_MODEL_ACTIVE_FILE", str(DATA_DIR / "models" / "active_model.json")
        ),
        "min_calibration_rows": max(
            10, _get_env_int("TRADER_MIN_CALIBRATION_ROWS", 60)
        ),
        # Wall-clock cap on per-run ephemeral training; 0 disables the cap.
        "ephemeral_budget_seconds": max(
            0, _get_env_int("TRADER_EPHEMERAL_BUDGET_SECONDS", 900)
        ),
    }


def get_cross_section_config():
    """Phase 2 cross-sectional model / universe configuration."""
    return {
        "objective": _get_env_choice(
            "TRADER_CS_OBJECTIVE", "ranker", {"ranker", "regression"}
        ),
        "active_model_file": _get_env_str(
            "TRADER_CS_MODEL_ACTIVE_FILE",
            str(DATA_DIR / "models" / "active_cs_model.json"),
        ),
        "min_universe": _get_env_int("TRADER_CS_MIN_UNIVERSE", 30),
        "top_n": _get_env_int("TRADER_CS_TOP_N", 8),
        "label_horizon_days": max(1, _get_env_int("TRADER_CS_LABEL_HORIZON_DAYS", 5)),
        "min_daily_names": _get_env_int("TRADER_CS_MIN_DAILY_NAMES", 20),
        "panel_lookback_years": max(
            1, _get_env_int("TRADER_CS_PANEL_LOOKBACK_YEARS", 5)
        ),
        "universe_target_size": _get_env_int("TRADER_UNIVERSE_TARGET_SIZE", 40),
    }


def get_portfolio_config():
    """Phase 2 long-only portfolio construction / KPI-gate configuration."""
    return {
        "enabled": _get_env_bool("TRADER_PORTFOLIO_ENABLED", False),
        "mode": _get_env_choice(
            "TRADER_PORTFOLIO_MODE", "shadow", {"shadow", "active"}
        ),
        "target_vol": _get_env_float("TRADER_PORTFOLIO_TARGET_VOL", 0.12),
        "max_name_weight": _get_env_float("TRADER_PORTFOLIO_MAX_NAME_WEIGHT", 0.20),
        "sector_cap": _get_env_float("TRADER_PORTFOLIO_SECTOR_CAP", 0.40),
        "max_gross": _get_env_float("TRADER_PORTFOLIO_MAX_GROSS", 1.00),
        "min_weight": _get_env_float("TRADER_PORTFOLIO_MIN_WEIGHT", 0.03),
        "notrade_band": _get_env_float("TRADER_PORTFOLIO_NOTRADE_BAND", 0.02),
        "min_expected_ret": _get_env_float("TRADER_PORTFOLIO_MIN_EXPECTED_RET", 0.0),
        "risk_off_gross_mult": _get_env_float(
            "TRADER_PORTFOLIO_RISK_OFF_GROSS_MULT", 0.50
        ),
        "cov_lookback_days": _get_env_int("TRADER_PORTFOLIO_COV_LOOKBACK_DAYS", 60),
        "backtest_min_sharpe": _get_env_float(
            "TRADER_PORTFOLIO_BACKTEST_MIN_SHARPE", 0.30
        ),
        "backtest_max_dd": _get_env_float("TRADER_PORTFOLIO_BACKTEST_MAX_DD", 0.25),
        "backtest_min_ir": _get_env_float("TRADER_PORTFOLIO_BACKTEST_MIN_IR", 0.00),
        "backtest_max_turnover": _get_env_float(
            "TRADER_PORTFOLIO_BACKTEST_MAX_TURNOVER", 0.40
        ),
    }


TICKERS = load_tickers()
LINE_CONFIG = get_line_config()
BACKTEST_GATE_CONFIG = get_backtest_gate_config()
LABEL_CONFIG = get_label_config()
MODEL_RUNTIME_CONFIG = get_model_runtime_config()
