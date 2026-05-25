"""
scraper.py — Stage A: Ingestion
Scrapes a wikitable from a given URL and saves it as a raw CSV file.
"""

import io
import os
import sys
import logging
import requests
import pandas as pd
from bs4 import BeautifulSoup

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [SCRAPER] %(levelname)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────
RAW_OUTPUT_PATH = os.path.join("data", "raw", "medical_data.csv")
DEFAULT_URL = "https://en.wikipedia.org/wiki/List_of_countries_by_cancer_rate"

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}
REQUEST_TIMEOUT = 30  # seconds


def scrape(url: str = DEFAULT_URL, output_path: str = RAW_OUTPUT_PATH) -> pd.DataFrame:
    """
    Fetch the first wikitable from *url* and persist it to *output_path*.

    Parameters
    ----------
    url : str
        Target page URL.
    output_path : str
        Destination path for the raw CSV file.

    Returns
    -------
    pd.DataFrame
        The scraped table as a DataFrame.

    Raises
    ------
    ValueError
        If no wikitable is found on the page.
    requests.HTTPError
        If the HTTP request fails.
    """
    logger.info("Fetching URL: %s", url)
    response = requests.get(url, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    logger.info("HTTP %s — page fetched successfully (%d bytes)", response.status_code, len(response.content))

    soup = BeautifulSoup(response.text, "html.parser")

    # Locate all wikitables on the page
    wikitables = soup.find_all("table", {"class": "wikitable"})
    if not wikitables:
        raise ValueError(f"No 'wikitable' found on: {url}")

    dfs = []
    # Ensure output directory exists
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    base, ext = os.path.splitext(output_path)

    for i, table in enumerate(wikitables):
        # Parse all tables within this wikitable and take the first one
        tables = pd.read_html(io.StringIO(str(table)), flavor="bs4")
        if not tables:
            continue
            
        df = tables[0]
        dfs.append(df)
        logger.info("Scraped table %d shape: %s", i + 1, df.shape)
        logger.info("Columns: %s", df.columns.tolist())

        # Save the first table to the default output_path for backward compatibility
        # and all tables to their respective indexed filenames
        if i == 0:
            out_file = output_path
        else:
            out_file = f"{base}_{i+1}{ext}"
            
        df.to_csv(out_file, index=False, encoding="utf-8")
        logger.info("Raw data saved → %s", out_file)

    if not dfs:
        raise ValueError("pd.read_html returned no tables for any wikitable.")

    return dfs


# ── CLI entry-point ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL
    scrape(url)
