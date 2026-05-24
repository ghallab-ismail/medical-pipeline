# Medical Data Pipeline: URL to DVC-Tracked Dataset

## 1. Project Overview
Build a Streamlit-based automated pipeline that scrapes medical data from a URL, cleans it, anonymizes it, and tracks it using DVC.

## 2. Technical Stack
- **Frontend:** Streamlit
- **Scraping:** BeautifulSoup4, Requests
- **Data Handling:** Pandas, Numpy
- **Versioning:** DVC (Data Version Control)
- **Environment:** Python 3.9+

## 3. Pipeline Stages (Execution Flow)
The app must execute these stages sequentially when the "Run Pipeline" button is clicked:

### Stage A: Ingestion (Scraping)
- **Input:** URL (Target: https://en.wikipedia.org/wiki/List_of_countries_by_cancer_rate)
- **Task:** Scrape the 'wikitable' from the page.
- **Output:** Save as `data/raw/medical_data.csv`.

### Stage B: Cleaning & Anonymization
- **Tasks:**
    1. Remove non-numeric symbols (like brackets or plus signs) from the 'Rate' column.
    2. Convert 'Rate' to float.
    3. **Anonymization:** Replace 'Country' names with unique Hashed IDs (e.g., Hash('France') -> 'PID_8231') to simulate medical privacy.
- **Output:** Save as `data/processed/clean_data.csv`.

### Stage C: Data Quality Verification (DQV)
- **Check:** Ensure no null values in 'Rate'.
- **Check:** Ensure 'Rate' values are within a logical range (0-1000).

### Stage D: Versioning (DVC Automation)
- **Task:** Execute system commands to track the processed data.
- **Commands:** - `dvc add data/processed/clean_data.csv`
    - `git add data/processed/clean_data.csv.dvc`

## 4. UI Requirements (Streamlit)
- **Header:** Professional Title "Medical Data Engineering Pipeline".
- **Sidebar:** Show "Pipeline Status" and "DVC Versioning Info".
- **Main Page:** - Text Input for URL.
    - Button "Start Processing".
    - Progress Bar showing each stage.
    - Data Preview (Top 10 rows) of the Cleaned Data.
    - Download Button for the final CSV.

## 5. File Structure
/project_root
├── app.py (Main Streamlit Entry)
├── scripts/
│   ├── scraper.py
│   └── processor.py
├── data/
│   ├── raw/
│   └── processed/
└── requirements.txt