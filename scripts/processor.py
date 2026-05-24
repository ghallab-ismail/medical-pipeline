"""
processor.py — Stages B & C: Cleaning, Anonymization, and Data Quality Verification
Reads raw CSV, cleans/anonymizes it, validates it, and writes the processed CSV.
"""

import os
import re
import sys
import hashlib
import logging
import pandas as pd

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [PROCESSOR] %(levelname)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────
RAW_INPUT_PATH = os.path.join("data", "raw", "medical_data.csv")
PROCESSED_OUTPUT_PATH = os.path.join("data", "processed", "clean_data.csv")

# DQV bounds for the 'Rate' column (cancer rate per 100,000 population)
RATE_MIN = 0.0
RATE_MAX = 1000.0


# ── Helpers ───────────────────────────────────────────────────────────────────

def _clean_rate_value(value) -> float | None:
    """Strip non-numeric characters and return a float, or None on failure."""
    if pd.isna(value):
        return None
    cleaned = re.sub(r"[^\d.]", "", str(value))
    try:
        return float(cleaned)
    except ValueError:
        return None


def _hash_country(name: str) -> str:
    """
    Replace a country name with a reproducible anonymized identifier.
    Format: PID_<4-digit numeric hash>
    e.g.  _hash_country('France') → 'PID_8231'
    """
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()
    # Take the first 8 hex chars → integer → last 4 digits
    numeric = int(digest[:8], 16) % 10_000
    return f"PID_{numeric:04d}"


def _detect_columns(df: pd.DataFrame) -> tuple[str, str]:
    """
    Auto-detect the 'Country' and 'Rate' column names, tolerating minor
    variations in Wikipedia table headers.

    Returns
    -------
    (country_col, rate_col) — the best-matching column names.
    """
    country_col, rate_col = None, None

    for col in df.columns:
        col_lower = str(col).lower()
        if country_col is None and "country" in col_lower:
            country_col = col
        if rate_col is None and "rate" in col_lower:
            rate_col = col

    if country_col is None:
        raise KeyError(
            f"Could not find a 'Country' column. Available columns: {df.columns.tolist()}"
        )
    if rate_col is None:
        raise KeyError(
            f"Could not find a 'Rate' column. Available columns: {df.columns.tolist()}"
        )

    return country_col, rate_col


# ── Stage B: Cleaning & Anonymization ─────────────────────────────────────────

def clean_and_anonymize(
    input_path: str = RAW_INPUT_PATH,
    output_path: str = PROCESSED_OUTPUT_PATH,
) -> pd.DataFrame:
    """
    Read the raw CSV, clean the Rate column, anonymize country names,
    and persist the result.

    Parameters
    ----------
    input_path : str
        Path to the raw CSV produced by scraper.py.
    output_path : str
        Destination path for the cleaned, anonymized CSV.

    Returns
    -------
    pd.DataFrame
        The processed DataFrame (before DQV filtering).
    """
    logger.info("Loading raw data from: %s", input_path)
    df = pd.read_csv(input_path)
    logger.info("Loaded %d rows × %d columns", *df.shape)

    # ── Detect columns ────────────────────────────────────────────────────────
    country_col, rate_col = _detect_columns(df)
    logger.info("Using columns — Country: '%s', Rate: '%s'", country_col, rate_col)

    # ── Clean Rate column ─────────────────────────────────────────────────────
    logger.info("Cleaning '%s' column …", rate_col)
    df[rate_col] = df[rate_col].apply(_clean_rate_value)
    null_count = df[rate_col].isna().sum()
    if null_count:
        logger.warning("Dropping %d rows with unparseable Rate values.", null_count)
        df = df.dropna(subset=[rate_col])

    df[rate_col] = df[rate_col].astype(float)

    # ── Anonymize Country column ───────────────────────────────────────────────
    logger.info("Anonymizing '%s' column …", country_col)
    df[country_col] = df[country_col].astype(str).apply(_hash_country)

    # ── Persist ───────────────────────────────────────────────────────────────
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df.to_csv(output_path, index=False, encoding="utf-8")
    logger.info("Processed data saved → %s  (%d rows)", output_path, len(df))

    return df


# ── Stage C: Data Quality Verification ────────────────────────────────────────

def verify_data_quality(df: pd.DataFrame) -> dict:
    """
    Run DQV checks on the processed DataFrame.

    Checks
    ------
    1. No null values in the Rate column.
    2. All Rate values are within [RATE_MIN, RATE_MAX].

    Parameters
    ----------
    df : pd.DataFrame
        The cleaned/anonymized DataFrame.

    Returns
    -------
    dict with keys:
        passed (bool)         — True if all checks pass.
        null_check (bool)     — True if no nulls found.
        range_check (bool)    — True if all values are in range.
        null_count (int)      — Number of null Rate values.
        out_of_range (int)    — Number of out-of-range Rate values.
        messages (list[str])  — Human-readable result descriptions.
    """
    _, rate_col = _detect_columns(df)

    messages = []
    results = {
        "null_check": True,
        "range_check": True,
        "null_count": 0,
        "out_of_range": 0,
        "messages": messages,
    }

    # Check 1 — Null values
    null_count = int(df[rate_col].isna().sum())
    results["null_count"] = null_count
    if null_count == 0:
        messages.append(f"✅ Null check passed — no missing values in '{rate_col}'.")
    else:
        results["null_check"] = False
        messages.append(f"❌ Null check FAILED — {null_count} null value(s) found in '{rate_col}'.")

    # Check 2 — Range validation
    out_of_range = int(((df[rate_col] < RATE_MIN) | (df[rate_col] > RATE_MAX)).sum())
    results["out_of_range"] = out_of_range
    if out_of_range == 0:
        messages.append(
            f"✅ Range check passed — all '{rate_col}' values are within [{RATE_MIN}, {RATE_MAX}]."
        )
    else:
        results["range_check"] = False
        messages.append(
            f"❌ Range check FAILED — {out_of_range} value(s) outside [{RATE_MIN}, {RATE_MAX}]."
        )

    results["passed"] = results["null_check"] and results["range_check"]
    log_fn = logger.info if results["passed"] else logger.warning
    for msg in messages:
        log_fn(msg)

    return results


# ── Combined entry-point ──────────────────────────────────────────────────────

def process(
    input_path: str = RAW_INPUT_PATH,
    output_path: str = PROCESSED_OUTPUT_PATH,
) -> tuple[pd.DataFrame, dict]:
    """
    Run Stage B + Stage C end-to-end.

    Returns
    -------
    (df, dqv_results)
    """
    df = clean_and_anonymize(input_path, output_path)
    dqv = verify_data_quality(df)
    return df, dqv


# ── CLI entry-point ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    inp = sys.argv[1] if len(sys.argv) > 1 else RAW_INPUT_PATH
    out = sys.argv[2] if len(sys.argv) > 2 else PROCESSED_OUTPUT_PATH
    df, dqv = process(inp, out)
    print("\nDQV Results:")
    for msg in dqv["messages"]:
        print(" ", msg)
