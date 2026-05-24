"""
scraper_processor.py
====================
Full pipeline logic for the Medical Data Engineering Backend.

Stages executed in order by MedicalPipeline.run():
  1. Scrape   — fetch wikitable from a URL
  2. Clean    — strip non-numeric chars from 'Rate', convert to float
  3. Anonymize — replace Country names with hashed Patient IDs
  4. Save     — persist cleaned DataFrame to backend/data/clean_data.csv
  5. DVC Track — subprocess: dvc add + git add
"""

import io
import os
import re
import hashlib
import logging
import subprocess
from pathlib import Path
from typing import Optional

import requests
import pandas as pd
from bs4 import BeautifulSoup

# ── Logging ──────────────────────────────────────────────────────────────────
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [PIPELINE] %(levelname)s — %(message)s",
    datefmt="%H:%M:%S",
)

# ── Paths ─────────────────────────────────────────────────────────────────────
# Absolute path to the backend/ directory (this file lives there)
BACKEND_DIR = Path(__file__).resolve().parent
DATA_DIR = BACKEND_DIR / "data"
OUTPUT_CSV = DATA_DIR / "clean_data.csv"

# DVC commands are run from the *repo root* (one level above backend/)
REPO_ROOT = BACKEND_DIR.parent

# ── HTTP Settings ─────────────────────────────────────────────────────────────
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}
TIMEOUT = 30  # seconds


class MedicalPipeline:
    """
    Orchestrates the full end-to-end medical data pipeline.

    Usage
    -----
    pipeline = MedicalPipeline(url="https://en.wikipedia.org/wiki/...")
    result   = pipeline.run()
    # result is a dict with keys: status, message, data (list[dict]), dvc_log
    """

    def __init__(self, url: str):
        self.url = url
        self.raw_df: Optional[pd.DataFrame] = None
        self.clean_df: Optional[pd.DataFrame] = None
        self.dvc_log: list[str] = []

    # ── Stage 1: Scrape ───────────────────────────────────────────────────────

    def scrape(self) -> pd.DataFrame:
        """Fetch the first wikitable from self.url and return it as a DataFrame."""
        logger.info("Scraping URL: %s", self.url)
        response = requests.get(self.url, headers=HEADERS, timeout=TIMEOUT)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        table = soup.find("table", {"class": "wikitable"})
        if table is None:
            raise ValueError(f"No 'wikitable' found at: {self.url}")

        tables = pd.read_html(io.StringIO(str(table)), flavor="bs4")
        if not tables:
            raise ValueError("pd.read_html() returned no tables.")

        self.raw_df = tables[0]
        logger.info("Scraped %d rows × %d cols", *self.raw_df.shape)
        return self.raw_df

    # ── Stage 2: Detect columns ───────────────────────────────────────────────

    def _detect_columns(self, df: pd.DataFrame) -> tuple[str, str]:
        """
        Auto-detect 'Country' and 'Rate' column names tolerating Wikipedia header variations.
        Returns (country_col, rate_col).
        """
        country_col = rate_col = None
        for col in df.columns:
            lower = str(col).lower()
            if country_col is None and "country" in lower:
                country_col = col
            if rate_col is None and "rate" in lower:
                rate_col = col

        if not country_col:
            raise KeyError(f"No 'Country' column found. Columns: {df.columns.tolist()}")
        if not rate_col:
            raise KeyError(f"No 'Rate' column found. Columns: {df.columns.tolist()}")

        return country_col, rate_col

    # ── Stage 3: Clean & Anonymize ────────────────────────────────────────────

    @staticmethod
    def _clean_rate(value) -> Optional[float]:
        """Strip non-numeric characters and return float; None on failure."""
        if pd.isna(value):
            return None
        cleaned = re.sub(r"[^\d.]", "", str(value))
        try:
            return float(cleaned) if cleaned else None
        except ValueError:
            return None

    @staticmethod
    def _anonymize_country(name: str) -> str:
        """
        Hash a country name into a reproducible anonymized Patient ID.
        Format: Patient_ID_XXXX  (4-digit numeric suffix from SHA-256)
        """
        digest = hashlib.sha256(name.encode("utf-8")).hexdigest()
        numeric = int(digest[:8], 16) % 10_000
        return f"Patient_ID_{numeric:04d}"

    def clean_and_anonymize(self) -> pd.DataFrame:
        """
        Keep only Country + Rate columns, clean Rate, anonymize Country.
        Rows with unparseable Rate values are dropped.
        """
        if self.raw_df is None:
            raise RuntimeError("scrape() must be called before clean_and_anonymize().")

        country_col, rate_col = self._detect_columns(self.raw_df)
        logger.info("Columns selected — Country: '%s', Rate: '%s'", country_col, rate_col)

        df = self.raw_df[[country_col, rate_col]].copy()
        df.columns = ["Country", "Rate"]  # normalise names

        # Clean Rate
        df["Rate"] = df["Rate"].apply(self._clean_rate)
        dropped = df["Rate"].isna().sum()
        if dropped:
            logger.warning("Dropping %d rows with unparseable Rate values.", dropped)
            df = df.dropna(subset=["Rate"])
        df["Rate"] = df["Rate"].astype(float)

        # Anonymize Country
        df["Country"] = df["Country"].astype(str).apply(self._anonymize_country)

        self.clean_df = df.reset_index(drop=True)
        logger.info("Cleaned DataFrame: %d rows", len(self.clean_df))
        return self.clean_df

    # ── Stage 4: Save ─────────────────────────────────────────────────────────

    def save(self, output_path: Path = OUTPUT_CSV) -> Path:
        """Persist the cleaned DataFrame to CSV, creating directories as needed."""
        if self.clean_df is None:
            raise RuntimeError("clean_and_anonymize() must be called before save().")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        self.clean_df.to_csv(output_path, index=False, encoding="utf-8")
        logger.info("Saved cleaned data → %s", output_path)
        return output_path

    # ── Stage 5: DVC Tracking ─────────────────────────────────────────────────

    def _run_cmd(self, cmd: list[str]) -> str:
        """
        Execute a shell command via subprocess from the repo root.
        Returns combined stdout + stderr as a single string.
        Logs a warning if the exit code is non-zero but does NOT raise,
        so a missing git config cannot crash the pipeline.
        """
        log_line = f"$ {' '.join(cmd)}"
        logger.info(log_line)
        self.dvc_log.append(log_line)

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=str(REPO_ROOT),
        )

        output = (result.stdout + result.stderr).strip()
        if output:
            self.dvc_log.append(output)
            logger.info(output)

        if result.returncode != 0:
            warning = f"⚠️  '{' '.join(cmd)}' exited with code {result.returncode}"
            self.dvc_log.append(warning)
            logger.warning(warning)
        else:
            ok = f"✅ '{' '.join(cmd)}' completed."
            self.dvc_log.append(ok)

        return output

    def dvc_track(self, csv_path: Path = OUTPUT_CSV) -> list[str]:
        """
        Run DVC add + git add via subprocess.
        Paths passed to DVC/git are relative to the repo root.
        """
        # Make the path relative to repo root for portability
        try:
            rel_csv = csv_path.relative_to(REPO_ROOT)
        except ValueError:
            rel_csv = csv_path  # fallback to absolute if outside tree

        rel_dvc = Path(str(rel_csv) + ".dvc")

        self._run_cmd(["dvc", "add", str(rel_csv)])
        self._run_cmd(["git", "add", str(rel_dvc)])
        # Also stage the auto-generated .gitignore inside the data dir
        gitignore = rel_csv.parent / ".gitignore"
        self._run_cmd(["git", "add", str(gitignore)])

        return self.dvc_log

    # ── Master runner ─────────────────────────────────────────────────────────

    def run(self) -> dict:
        """
        Execute all pipeline stages sequentially and return a results dict:

        {
            "status":  "success" | "error",
            "message": str,
            "data":    list[dict],   # first 10 rows as JSON-serialisable records
            "dvc_log": list[str],
        }
        """
        try:
            self.scrape()
            self.clean_and_anonymize()
            csv_path = self.save()
            self.dvc_track(csv_path)

            preview = self.clean_df.head(10).to_dict(orient="records")
            return {
                "status": "success",
                "message": (
                    f"Pipeline completed successfully. "
                    f"{len(self.clean_df)} records processed."
                ),
                "data": preview,
                "dvc_log": self.dvc_log,
            }

        except Exception as exc:  # noqa: BLE001
            logger.exception("Pipeline failed: %s", exc)
            return {
                "status": "error",
                "message": str(exc),
                "data": [],
                "dvc_log": self.dvc_log,
            }


# ── CLI helper ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    import json

    url = sys.argv[1] if len(sys.argv) > 1 else (
        "https://en.wikipedia.org/wiki/List_of_countries_by_cancer_rate"
    )
    result = MedicalPipeline(url=url).run()
    print(json.dumps(result, indent=2))
