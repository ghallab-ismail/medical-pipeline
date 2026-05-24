# 🏗️ MASTER ARCHITECTURE: Full-Stack Medical Data Pipeline

## 1. Project Objective
Build a complete decoupled Full-Stack application (FastAPI + React/Vite/Tailwind) that automates a medical data processing pipeline. The system takes a URL, scrapes a table, cleans/anonymizes the data, tracks it via DVC, and returns the result to a modern React dashboard.

## 2. Directory Structure to Create
/medical-pipeline-fullstack
├── backend/
│   ├── main.py (FastAPI application)
│   ├── scraper_processor.py (Scraping, Cleaning, and DVC logic)
│   └── requirements.txt
└── frontend/ (To be initialized with Vite + React + Tailwind)
    ├── src/
    │   ├── App.jsx (Main UI)
    │   └── index.css (Tailwind imports)

---

## 3. PHASE 1: Backend Development (FastAPI)
Create the `backend` folder and the following files:

### A. `backend/requirements.txt`
Include: `fastapi`, `uvicorn`, `pandas`, `beautifulsoup4`, `requests`, `dvc`.

### B. `backend/scraper_processor.py`
Write a Python script containing a class or functions that execute these exact steps sequentially:
1. **Scrape:** Fetch the 'wikitable' from `https://en.wikipedia.org/wiki/List_of_countries_by_cancer_rate`.
2. **Clean & Anonymize:** - Keep 'Country' and 'Rate' columns.
   - Strip non-numeric characters from 'Rate' and convert to float.
   - Hash the 'Country' names to simulate Medical Anonymization (e.g., Patient_ID_8472).
3. **Save:** Export the cleaned DataFrame to `backend/data/clean_data.csv` (ensure the `data/` dir is created dynamically if missing).
4. **DVC Tracking:** Use Python's `subprocess` module to run:
   - `dvc add backend/data/clean_data.csv`
   - `git add backend/data/clean_data.csv.dvc`

### C. `backend/main.py`
Create a FastAPI server with CORS enabled (allow `http://localhost:5173`).
- Create a `POST` endpoint `/api/process` that accepts `{"url": "string"}`.
- This endpoint must trigger the `scraper_processor.py` logic.
- Return a JSON response containing: Status (success), Message, and the first 10 rows of the cleaned data as a JSON array.

---

## 4. PHASE 2: Frontend Development (React + Tailwind)
Use your environment tools to execute the setup, or provide the exact bash script for me to run:
1. `npm create vite@latest frontend -- --template react`
2. Install TailwindCSS, PostCSS, and Autoprefixer, and initialize `tailwind.config.js`.

### A. `frontend/src/App.jsx`
Replace the default Vite code with a highly professional Tailwind UI.
**UI Requirements:**
- **Theme:** Clean, modern, medical/SaaS minimalist design.
- **Hero Section:** A title "Data Engineering Pipeline" with a clear input field for the URL and a prominent "Run Pipeline" button.
- **State Management:** Use `useState` to handle loading states (show a modern Tailwind loading spinner when fetching).
- **Integration:** Use `fetch` to send a POST request to `http://localhost:8000/api/process`.
- **Data Display:** Once the data is returned, display it in a sleek, responsive Tailwind table.
- **Download Action:** Include a button to download the processed CSV directly from the frontend (you can use a Blob URL approach based on the JSON data).

## 5. Execution Rules for AI
- DO NOT skip any steps.
- Provide the complete, production-ready code for `main.py`, `scraper_processor.py`, and `App.jsx`.
- Ensure proper error handling in both the Python Backend (Try/Except) and React Frontend (Catch fetch errors).