"""
app.py — Main Streamlit Entry Point
Medical Data Engineering Pipeline
Orchestrates: Scraping → Cleaning/Anonymization → DQV → DVC versioning
"""

import os
import sys
import subprocess
import time
import logging
import streamlit as st
import pandas as pd

# ── Path setup so we can import from scripts/ ─────────────────────────────────
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "scripts"))
from scraper import scrape, DEFAULT_URL, RAW_OUTPUT_PATH
from processor import process, PROCESSED_OUTPUT_PATH

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Medical Data Engineering Pipeline",
    page_icon="🧬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }

    /* Dark gradient background */
    .stApp {
        background: linear-gradient(135deg, #0f0c29, #302b63, #24243e);
        min-height: 100vh;
    }

    /* Glassmorphism card */
    .glass-card {
        background: rgba(255, 255, 255, 0.07);
        border: 1px solid rgba(255, 255, 255, 0.15);
        border-radius: 16px;
        padding: 24px;
        backdrop-filter: blur(12px);
        -webkit-backdrop-filter: blur(12px);
        margin-bottom: 20px;
        box-shadow: 0 8px 32px rgba(0, 0, 0, 0.3);
    }

    /* Stage badges */
    .stage-badge {
        display: inline-block;
        padding: 4px 14px;
        border-radius: 20px;
        font-size: 0.75rem;
        font-weight: 600;
        letter-spacing: 0.05em;
        text-transform: uppercase;
        margin-bottom: 8px;
    }
    .badge-pending  { background: rgba(148,163,184,0.2); color: #94a3b8; border: 1px solid #94a3b8; }
    .badge-running  { background: rgba(251,191,36,0.2);  color: #fbbf24; border: 1px solid #fbbf24; animation: pulse 1.5s infinite; }
    .badge-done     { background: rgba(52,211,153,0.2);  color: #34d399; border: 1px solid #34d399; }
    .badge-error    { background: rgba(248,113,113,0.2); color: #f87171; border: 1px solid #f87171; }

    @keyframes pulse {
        0%, 100% { opacity: 1; }
        50%       { opacity: 0.5; }
    }

    /* Sidebar */
    section[data-testid="stSidebar"] {
        background: rgba(15, 12, 41, 0.95) !important;
        border-right: 1px solid rgba(255,255,255,0.08);
    }

    /* Metrics */
    [data-testid="stMetricValue"] {
        color: #a78bfa !important;
        font-weight: 700 !important;
    }

    /* Buttons */
    .stButton > button {
        background: linear-gradient(90deg, #7c3aed, #4f46e5);
        color: white;
        border: none;
        border-radius: 10px;
        font-weight: 600;
        font-size: 1rem;
        padding: 0.6rem 2rem;
        transition: all 0.25s ease;
        box-shadow: 0 4px 15px rgba(124, 58, 237, 0.4);
        width: 100%;
    }
    .stButton > button:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 20px rgba(124, 58, 237, 0.6);
    }

    /* Text input */
    .stTextInput > div > div > input {
        background: rgba(255,255,255,0.08) !important;
        border: 1px solid rgba(255,255,255,0.15) !important;
        border-radius: 10px !important;
        color: white !important;
    }

    /* Header gradient text */
    .gradient-title {
        background: linear-gradient(90deg, #a78bfa, #60a5fa, #34d399);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-size: 2.4rem;
        font-weight: 700;
        line-height: 1.2;
    }

    /* DQV result cards */
    .dqv-pass { color: #34d399; font-weight: 600; }
    .dqv-fail { color: #f87171; font-weight: 600; }

    /* Code / log box */
    .log-box {
        background: rgba(0,0,0,0.4);
        border: 1px solid rgba(255,255,255,0.1);
        border-radius: 10px;
        padding: 16px;
        font-family: 'Courier New', monospace;
        font-size: 0.82rem;
        color: #a3e635;
        max-height: 220px;
        overflow-y: auto;
        white-space: pre-wrap;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ── Session state initialisation ───────────────────────────────────────────────
def _init_state():
    defaults = {
        "pipeline_run": False,
        "stage_status": {
            "A: Ingestion":         "pending",
            "B: Cleaning & Anon":   "pending",
            "C: DQV":               "pending",
            "D: DVC Versioning":    "pending",
        },
        "dvc_output": "",
        "dqv_results": None,
        "processed_df": None,
        "last_run_time": None,
        "error_msg": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


_init_state()


# ── DVC helpers ───────────────────────────────────────────────────────────────

def _run_dvc_command(cmd: list[str]) -> tuple[str, str, int]:
    """
    Run a DVC / git command via subprocess and return (stdout, stderr, returncode).
    Uses Python subprocess so the process is fully captured and non-blocking.
    """
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        cwd=os.path.dirname(os.path.abspath(__file__)),  # project root
    )
    return result.stdout, result.stderr, result.returncode


def run_dvc_versioning(processed_csv: str = PROCESSED_OUTPUT_PATH) -> tuple[bool, str]:
    """
    Stage D — Track the processed CSV with DVC and stage the .dvc file with git.

    Executes (via subprocess):
        dvc add data/processed/clean_data.csv
        git add data/processed/clean_data.csv.dvc

    Returns
    -------
    (success: bool, combined_log: str)
    """
    logs = []
    overall_success = True

    commands = [
        (["dvc", "add", processed_csv],                      "dvc add"),
        (["git", "add", processed_csv + ".dvc"],             "git add .dvc"),
        (["git", "add", os.path.join("data", "processed", ".gitignore")], "git add .gitignore"),
    ]

    for cmd, label in commands:
        logs.append(f"$ {' '.join(cmd)}")
        stdout, stderr, rc = _run_dvc_command(cmd)
        if stdout.strip():
            logs.append(stdout.strip())
        if stderr.strip():
            logs.append(f"[stderr] {stderr.strip()}")
        if rc != 0:
            logs.append(f"⚠️  '{label}' exited with code {rc}")
            overall_success = False
        else:
            logs.append(f"✅ '{label}' completed successfully.")
        logs.append("")

    return overall_success, "\n".join(logs)


# ── Pipeline orchestrator ─────────────────────────────────────────────────────

def run_pipeline(url: str, progress_bar, status_placeholder):
    """Execute all four pipeline stages sequentially and update Streamlit state."""

    stages = list(st.session_state["stage_status"].keys())
    n = len(stages)

    def set_stage(stage: str, status: str):
        st.session_state["stage_status"][stage] = status
        # Refresh the sidebar status display
        status_placeholder.empty()

    try:
        # ── Stage A: Ingestion ────────────────────────────────────────────────
        set_stage(stages[0], "running")
        progress_bar.progress(5, text="Stage A — Scraping data …")
        scrape(url=url, output_path=RAW_OUTPUT_PATH)
        set_stage(stages[0], "done")
        progress_bar.progress(30, text="Stage A complete ✓")
        time.sleep(0.3)

        # ── Stage B + C: Cleaning, Anonymization, DQV ─────────────────────────
        set_stage(stages[1], "running")
        progress_bar.progress(35, text="Stage B — Cleaning & anonymizing …")
        df, dqv = process(input_path=RAW_OUTPUT_PATH, output_path=PROCESSED_OUTPUT_PATH)
        set_stage(stages[1], "done")
        progress_bar.progress(65, text="Stage B complete ✓")
        time.sleep(0.3)

        set_stage(stages[2], "running")
        progress_bar.progress(70, text="Stage C — Data quality verification …")
        st.session_state["dqv_results"] = dqv
        st.session_state["processed_df"] = df
        set_stage(stages[2], "done" if dqv["passed"] else "error")
        progress_bar.progress(80, text="Stage C complete ✓")
        time.sleep(0.3)

        # ── Stage D: DVC versioning ───────────────────────────────────────────
        set_stage(stages[3], "running")
        progress_bar.progress(85, text="Stage D — DVC versioning …")
        success, dvc_log = run_dvc_versioning(PROCESSED_OUTPUT_PATH)
        st.session_state["dvc_output"] = dvc_log
        set_stage(stages[3], "done" if success else "error")
        progress_bar.progress(100, text="Pipeline complete 🎉")
        time.sleep(0.3)

        st.session_state["pipeline_run"] = True
        st.session_state["last_run_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
        st.session_state["error_msg"] = None

    except Exception as exc:  # noqa: BLE001
        running_stage = next(
            (s for s, v in st.session_state["stage_status"].items() if v == "running"), None
        )
        if running_stage:
            set_stage(running_stage, "error")
        st.session_state["error_msg"] = str(exc)
        logger.exception("Pipeline error: %s", exc)
        progress_bar.progress(100, text="❌ Pipeline failed — see error below.")


# ── Sidebar ───────────────────────────────────────────────────────────────────

def render_sidebar():
    with st.sidebar:
        st.markdown("## 🧬 Pipeline Status")
        st.divider()

        badge_map = {
            "pending": ("badge-pending", "⏳ Pending"),
            "running": ("badge-running", "⚙️ Running"),
            "done":    ("badge-done",    "✅ Done"),
            "error":   ("badge-error",   "❌ Error"),
        }

        for stage, status in st.session_state["stage_status"].items():
            cls, label = badge_map.get(status, ("badge-pending", "⏳ Pending"))
            st.markdown(
                f'<div style="margin-bottom:12px;">'
                f'  <div style="color:#e2e8f0; font-size:0.85rem; margin-bottom:4px;">{stage}</div>'
                f'  <span class="stage-badge {cls}">{label}</span>'
                f"</div>",
                unsafe_allow_html=True,
            )

        st.divider()
        st.markdown("## 🗂️ DVC Versioning Info")

        dvc_file = PROCESSED_OUTPUT_PATH + ".dvc"
        if os.path.exists(dvc_file):
            st.success("✅ DVC tracking active")
            st.code(dvc_file, language=None)
            try:
                with open(dvc_file, encoding="utf-8") as f:
                    st.code(f.read(), language="yaml")
            except OSError:
                pass
        else:
            st.info("Run the pipeline to enable DVC tracking.")

        if st.session_state["last_run_time"]:
            st.divider()
            st.caption(f"Last run: {st.session_state['last_run_time']}")


# ── Main UI ───────────────────────────────────────────────────────────────────

def main():
    status_placeholder = st.empty()  # used to trigger sidebar re-render

    # ── Header ────────────────────────────────────────────────────────────────
    st.markdown(
        '<h1 class="gradient-title">🧬 Medical Data Engineering Pipeline</h1>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<p style="color:#94a3b8; font-size:1.05rem; margin-bottom:28px;">'
        "Scrape → Clean → Anonymize → Validate → Version with DVC"
        "</p>",
        unsafe_allow_html=True,
    )

    render_sidebar()

    # ── Input card ────────────────────────────────────────────────────────────
    st.markdown('<div class="glass-card">', unsafe_allow_html=True)
    st.markdown("### ⚙️ Configuration")

    url = st.text_input(
        "🔗 Data Source URL",
        value=DEFAULT_URL,
        help="URL of a Wikipedia page containing a 'wikitable'.",
        key="url_input",
    )

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        run_btn = st.button("🚀 Start Processing", key="run_btn", use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)

    # ── Progress bar ──────────────────────────────────────────────────────────
    progress_placeholder = st.empty()

    if run_btn:
        # Reset state for new run
        for stage in st.session_state["stage_status"]:
            st.session_state["stage_status"][stage] = "pending"
        st.session_state["pipeline_run"] = False
        st.session_state["dqv_results"] = None
        st.session_state["processed_df"] = None
        st.session_state["dvc_output"] = ""

        with progress_placeholder.container():
            pbar = st.progress(0, text="Initialising pipeline …")
            run_pipeline(url.strip(), pbar, status_placeholder)
        
        st.rerun()

    # ── Results section (shown after a successful run) ─────────────────────────
    if st.session_state["pipeline_run"] and st.session_state["processed_df"] is not None:

        df: pd.DataFrame = st.session_state["processed_df"]
        dqv: dict = st.session_state["dqv_results"]

        # ── Metrics row ────────────────────────────────────────────────────────
        st.markdown("### 📊 Pipeline Summary")
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.metric("Total Records", f"{len(df):,}")
        with m2:
            st.metric("Columns", len(df.columns))
        with m3:
            st.metric("DQV Status", "✅ PASSED" if dqv["passed"] else "❌ FAILED")
        with m4:
            dvc_file = PROCESSED_OUTPUT_PATH + ".dvc"
            st.metric("DVC Tracked", "Yes" if os.path.exists(dvc_file) else "No")

        st.divider()

        # ── DQV results ────────────────────────────────────────────────────────
        st.markdown("### 🔍 Data Quality Verification")
        st.markdown('<div class="glass-card">', unsafe_allow_html=True)
        for msg in dqv["messages"]:
            css_class = "dqv-pass" if msg.startswith("✅") else "dqv-fail"
            st.markdown(f'<p class="{css_class}">{msg}</p>', unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

        # ── Data preview ───────────────────────────────────────────────────────
        st.markdown("### 🗃️ Cleaned & Anonymized Data Preview (Top 10 Rows)")
        st.markdown('<div class="glass-card">', unsafe_allow_html=True)
        st.dataframe(
            df.head(10),
            use_container_width=True,
            hide_index=True,
        )
        st.markdown("</div>", unsafe_allow_html=True)

        # ── Download button ────────────────────────────────────────────────────
        csv_bytes = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="⬇️ Download Full Cleaned CSV",
            data=csv_bytes,
            file_name="clean_data.csv",
            mime="text/csv",
            key="download_btn",
        )

        st.divider()

        # ── DVC log ───────────────────────────────────────────────────────────
        st.markdown("### 🖥️ DVC Command Output")
        dvc_log = st.session_state.get("dvc_output", "")
        if dvc_log:
            st.markdown(
                f'<div class="log-box">{dvc_log}</div>',
                unsafe_allow_html=True,
            )

    # ── Error display ──────────────────────────────────────────────────────────
    if st.session_state.get("error_msg"):
        st.error(f"❌ Pipeline Error: {st.session_state['error_msg']}")


if __name__ == "__main__":
    main()
