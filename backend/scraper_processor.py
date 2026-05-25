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
        self.raw_dfs: list[pd.DataFrame] = []
        self.clean_dfs: list[pd.DataFrame] = []
        self.dvc_log: list[str] = []

    # ── Stage 1: Scrape ───────────────────────────────────────────────────────

    def scrape(self) -> list[pd.DataFrame]:
        """Fetch all wikitables from self.url or local UrlStructure and return them."""
        local_file = REPO_ROOT / "UrlStructure"
        if local_file.exists():
            logger.info("Local UrlStructure file found. Using it instead of HTTP request.")
            with open(local_file, "r", encoding="utf-8") as f:
                html_content = f.read()
        else:
            logger.info("Scraping URL: %s", self.url)
            response = requests.get(self.url, headers=HEADERS, timeout=TIMEOUT)
            response.raise_for_status()
            html_content = response.text

        soup = BeautifulSoup(html_content, "html.parser")
        tables = soup.find_all("table", {"class": "wikitable"})
        if not tables:
            raise ValueError(f"No 'wikitable' found at: {self.url} (or local file)")

        for table in tables:
            parsed = pd.read_html(io.StringIO(str(table)), flavor="bs4")
            if parsed:
                self.raw_dfs.append(parsed[0])
                
        if not self.raw_dfs:
            raise ValueError("pd.read_html() returned no tables.")

        logger.info("Scraped %d tables", len(self.raw_dfs))
        return self.raw_dfs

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

    def clean_and_anonymize(self) -> list[pd.DataFrame]:
        """
        Flatten MultiIndex columns, keep all columns, anonymize Country, clean rate/number cols.
        Rows without valid rate data are dropped. Appends to self.clean_dfs.
        """
        if not self.raw_dfs:
            raise RuntimeError("scrape() must be called before clean_and_anonymize().")

        for df_raw in self.raw_dfs:
            df = df_raw.copy()
            
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = [" ".join(col).strip() for col in df.columns.values]

            country_col = next((c for c in df.columns if "country" in c.lower()), None)
            if not country_col:
                logger.warning(f"No 'Country' column found. Skipping table. Columns: {df.columns.tolist()}")
                continue

            df.rename(columns={country_col: "Country"}, inplace=True)

            # Create Anonymized Patient ID as a new column, keeping the original Country name
            df.insert(0, "Patient ID", df["Country"].astype(str).apply(self._anonymize_country))

            # Clean all Rate and Number columns
            rate_cols = []
            for col in df.columns:
                lower = col.lower()
                if "rate" in lower or "number" in lower:
                    df[col] = df[col].apply(self._clean_rate)
                    if "rate" in lower:
                        rate_cols.append(col)

            # Drop rows where ALL rate columns are NaN
            if rate_cols:
                dropped = df[rate_cols].isna().all(axis=1).sum()
                if dropped:
                    logger.warning("Dropping %d rows with unparseable Rate values.", dropped)
                    df = df.dropna(subset=rate_cols, how="all")

            # Make column names clearer for the user
            rename_map = {
                "Including NMSC Number": "Total Cases (Inc. Skin Cancer)",
                "Including NMSC Rate": "Rate per 100k (Inc. Skin Cancer)",
                "Excluding NMSC Number": "Total Cases (Exc. Skin Cancer)",
                "Excluding NMSC Rate": "Rate per 100k (Exc. Skin Cancer)",
            }
            df.rename(columns=rename_map, inplace=True)

            self.clean_dfs.append(df.reset_index(drop=True))
            
        logger.info("Cleaned %d DataFrames", len(self.clean_dfs))
        return self.clean_dfs

    # ── Stage 3.5: Data Quality Verification (DQV) ────────────────────────────

    def run_dqv(self) -> None:
        """
        Automated DQ Checks:
        1. Missing Value Threshold Check (<15% per feature)
        2. Duplicate Record Check
        3. Domain/Type Validity Check (values >= 0)
        """
        valid_dfs = []
        for i, df in enumerate(self.clean_dfs):
            table_name = f"Table {i+1}"
            passed = True

            # 1. Duplicate Check
            if df.duplicated(subset=["Country"]).any():
                logger.warning("[%s] DQV FAILED: Duplicate countries found.", table_name)
                passed = False

            # 2. Missing Value Threshold (< 15%)
            for col in df.columns:
                missing_pct = df[col].isna().mean()
                if missing_pct > 0.15:
                    logger.warning("[%s] DQV FAILED: Column '%s' exceeds 15%% missing values (%.1f%%).", table_name, col, missing_pct * 100)
                    passed = False

            # 3. Domain Validity (Rates must be >= 0)
            numeric_cols = df.select_dtypes(include=["number"]).columns
            for col in numeric_cols:
                if (df[col] < 0).any():
                    logger.warning("[%s] DQV FAILED: Negative values found in '%s'.", table_name, col)
                    passed = False

            if passed:
                logger.info("[%s] DQV PASSED.", table_name)
                valid_dfs.append(df)
            else:
                logger.error("[%s] Table rejected due to DQV failures.", table_name)

        if not valid_dfs:
            raise ValueError("All tables failed Data Quality Verification.")
        
        self.clean_dfs = valid_dfs

    # ── Stage 3.8: Data Transformation ────────────────────────────────────────

    def transform_data(self) -> None:
        """
        Scaling/normalization step:
        Applies Min-Max scaling to numerical rate columns.
        """
        for df in self.clean_dfs:
            numeric_cols = df.select_dtypes(include=["number"]).columns
            for col in numeric_cols:
                min_val = df[col].min()
                max_val = df[col].max()
                # Avoid division by zero
                if max_val > min_val:
                    # Create a scaled feature
                    scaled_col_name = f"{col} (Scaled)"
                    df[scaled_col_name] = (df[col] - min_val) / (max_val - min_val)
                    # Round for display
                    df[scaled_col_name] = df[scaled_col_name].round(4)
        
        logger.info("Data Transformation (Scaling) completed.")

    # ── Stage 4: Save ─────────────────────────────────────────────────────────

    def save(self, output_path: Path = OUTPUT_CSV) -> list[Path]:
        """Persist the cleaned DataFrames to CSV, creating directories as needed."""
        if not self.clean_dfs:
            raise RuntimeError("clean_and_anonymize() must be called before save().")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        saved_paths = []
        base = output_path.parent / output_path.stem
        ext = output_path.suffix
        for i, df in enumerate(self.clean_dfs):
            path = base.parent / f"{base.name}_{i+1}{ext}"
            df.to_csv(path, index=False, encoding="utf-8")
            saved_paths.append(path)
            logger.info("Saved cleaned data → %s", path)
        return saved_paths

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

    def dvc_track(self, csv_paths: list[Path]) -> list[str]:
        """
        Run DVC add + git add via subprocess.
        Paths passed to DVC/git are relative to the repo root.
        """
        for csv_path in csv_paths:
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
            "data":    list[dict],
            "dvc_log": list[str],
        }
        """
        try:
            self.scrape()
            self.clean_and_anonymize()
            self.run_dqv()
            self.transform_data()
            csv_paths = self.save()
            self.dvc_track(csv_paths)

            preview = [{"title": f"Table {i+1}", "rows": df.to_dict(orient="records")} for i, df in enumerate(self.clean_dfs)]
            total_records = sum(len(df) for df in self.clean_dfs)
            return {
                "status": "success",
                "message": (
                    f"Pipeline completed successfully. "
                    f"{total_records} records processed across {len(self.clean_dfs)} tables."
                ),
                "data": preview,
                "total_records": total_records,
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
