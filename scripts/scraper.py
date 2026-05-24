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

    # Locate the first wikitable on the page
    table = soup.find("table", {"class": "wikitable"})
    if table is None:
        raise ValueError(f"No 'wikitable' found on: {url}")

    # Parse all tables and take the first one that contains our target columns
    tables = pd.read_html(io.StringIO(str(table)), flavor="bs4")
    if not tables:
        raise ValueError("pd.read_html returned no tables.")

    df = tables[0]
    logger.info("Scraped table shape: %s", df.shape)
    logger.info("Columns: %s", df.columns.tolist())

    # Ensure output directory exists
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    df.to_csv(output_path, index=False, encoding="utf-8")
    logger.info("Raw data saved → %s", output_path)

    return df


# ── CLI entry-point ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL
    scrape(url)
