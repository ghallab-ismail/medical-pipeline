import { useState } from "react";

const API_URL = "http://localhost:8000/api/process";
const DEFAULT_URL =
  "https://en.wikipedia.org/wiki/List_of_countries_by_cancer_rate";

// ── Small helper: convert array-of-objects to CSV string ─────────────────────
function toCSV(rows) {
  if (!rows || rows.length === 0) return "";
  const headers = Object.keys(rows[0]);
  const lines = [
    headers.join(","),
    ...rows.map((row) =>
      headers.map((h) => `"${String(row[h]).replace(/"/g, '""')}"`).join(",")
    ),
  ];
  return lines.join("\n");
}

// ── Spinner component ─────────────────────────────────────────────────────────
function Spinner() {
  return (
    <div className="flex items-center justify-center gap-3 text-indigo-400">
      <svg
        className="h-6 w-6 animate-spin"
        xmlns="http://www.w3.org/2000/svg"
        fill="none"
        viewBox="0 0 24 24"
      >
        <circle
          className="opacity-25"
          cx="12"
          cy="12"
          r="10"
          stroke="currentColor"
          strokeWidth="4"
        />
        <path
          className="opacity-75"
          fill="currentColor"
          d="M4 12a8 8 0 018-8v8H4z"
        />
      </svg>
      <span className="text-sm font-medium tracking-wide">
        Running pipeline…
      </span>
    </div>
  );
}

// ── Stage progress pill ───────────────────────────────────────────────────────
function StagePill({ label, status }) {
  const base =
    "inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold tracking-wide border";
  const styles = {
    idle: `${base} border-slate-600 bg-slate-800 text-slate-400`,
    active: `${base} border-indigo-500 bg-indigo-900/40 text-indigo-300 animate-pulse`,
    done: `${base} border-emerald-500 bg-emerald-900/40 text-emerald-300`,
    error: `${base} border-red-500 bg-red-900/40 text-red-300`,
  };
  const icons = { idle: "○", active: "⟳", done: "✓", error: "✗" };
  return (
    <span className={styles[status] ?? styles.idle}>
      {icons[status] ?? "○"} {label}
    </span>
  );
}

// ── DVC Log viewer ────────────────────────────────────────────────────────────
function DVCLog({ lines }) {
  if (!lines || lines.length === 0) return null;
  return (
    <div className="mt-6">
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-widest text-slate-500">
        DVC Command Log
      </h3>
      <div className="max-h-44 overflow-y-auto rounded-xl border border-slate-700 bg-slate-950 p-4 font-mono text-xs leading-relaxed text-emerald-400">
        {lines.map((line, i) => (
          <div key={i}>{line}</div>
        ))}
      </div>
    </div>
  );
}

// ── Data table ────────────────────────────────────────────────────────────────
function DataTable({ rows }) {
  if (!rows || rows.length === 0) return null;
  const headers = Object.keys(rows[0]);

  return (
    <div className="overflow-x-auto rounded-2xl border border-slate-700 shadow-xl">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-700 bg-slate-800/80">
            {headers.map((h) => (
              <th
                key={h}
                className="whitespace-nowrap px-6 py-3 text-left text-xs font-semibold uppercase tracking-widest text-indigo-300"
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr
              key={i}
              className={`border-b border-slate-800 transition-colors hover:bg-indigo-950/30 ${
                i % 2 === 0 ? "bg-slate-900/60" : "bg-slate-900/30"
              }`}
            >
              {headers.map((h) => (
                <td key={h} className="px-6 py-3 text-slate-300">
                  {row[h]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ── Main App ──────────────────────────────────────────────────────────────────
export default function App() {
  const [url, setUrl] = useState(DEFAULT_URL);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  // Pipeline stage display state
  const [stages, setStages] = useState({
    Scraping: "idle",
    "Clean & Anonymize": "idle",
    "DQ Verification": "idle",
    "Data Transform": "idle",
    "DVC Versioning": "idle",
  });

  const resetStages = () =>
    setStages({
      Scraping: "idle",
      "Clean & Anonymize": "idle",
      "DQ Verification": "idle",
      "Data Transform": "idle",
      "DVC Versioning": "idle",
    });

  // Animate stage transitions for UX richness
  const animateStages = async () => {
    const delay = (ms) => new Promise((r) => setTimeout(r, ms));
    setStages((s) => ({ ...s, Scraping: "active" }));
    await delay(700);
    setStages((s) => ({
      ...s,
      Scraping: "done",
      "Clean & Anonymize": "active",
    }));
    await delay(500);
    setStages((s) => ({
      ...s,
      "Clean & Anonymize": "done",
      "DQ Verification": "active",
    }));
    await delay(400);
    setStages((s) => ({
      ...s,
      "DQ Verification": "done",
      "Data Transform": "active",
    }));
    await delay(400);
    setStages((s) => ({
      ...s,
      "Data Transform": "done",
      "DVC Versioning": "active",
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setResult(null);
    setError(null);
    resetStages();

    // Start stage animation in background (non-blocking)
    animateStages();

    try {
      const response = await fetch(API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: url.trim() }),
      });

      if (!response.ok) {
        const errBody = await response.json().catch(() => ({}));
        throw new Error(
          errBody?.detail?.message ||
            errBody?.detail ||
            `Server error: ${response.status}`
        );
      }

      const data = await response.json();
      setResult(data);
      setStages({ Scraping: "done", "Clean & Anonymize": "done", "DQ Verification": "done", "Data Transform": "done", "DVC Versioning": "done" });
    } catch (err) {
      setError(err.message ?? "An unexpected error occurred.");
      setStages((s) => {
        const entry = Object.entries(s).find(([, v]) => v === "active");
        if (!entry) return s;
        return { ...s, [entry[0]]: "error" };
      });
    } finally {
      setLoading(false);
    }
  };

  // Download handler — convert preview rows to a CSV blob
  const handleDownload = () => {
    if (!result?.data) return;
    
    // Check if result.data is our new format (array of {title, rows}) or old format
    let csv = "";
    if (Array.isArray(result.data) && result.data[0]?.title) {
      csv = result.data.map(t => `${t.title}\n${toCSV(t.rows)}`).join('\n\n');
    } else {
      csv = toCSV(result.data);
    }
    
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const blobUrl = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = blobUrl;
    link.download = "clean_data_preview.csv";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(blobUrl);
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-950 via-slate-900 to-indigo-950 text-white">
      {/* ── Decorative blobs ────────────────────────────────────────────── */}
      <div className="pointer-events-none fixed inset-0 overflow-hidden">
        <div className="absolute -top-40 -left-40 h-96 w-96 rounded-full bg-indigo-700/20 blur-3xl" />
        <div className="absolute top-1/2 -right-40 h-80 w-80 rounded-full bg-violet-700/15 blur-3xl" />
        <div className="absolute bottom-0 left-1/3 h-72 w-72 rounded-full bg-cyan-700/10 blur-3xl" />
      </div>

      <div className="relative mx-auto max-w-5xl px-6 py-16">

        {/* ── Hero header ──────────────────────────────────────────────── */}
        <header className="mb-14 text-center">
          <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-indigo-500/40 bg-indigo-900/20 px-4 py-1.5 text-xs font-semibold uppercase tracking-widest text-indigo-300">
            🧬 Medical · Data · Engineering
          </div>
          <h1 className="bg-gradient-to-r from-white via-indigo-200 to-violet-300 bg-clip-text text-5xl font-extrabold leading-tight tracking-tight text-transparent sm:text-6xl">
            Data Engineering
            <br />
            Pipeline
          </h1>
          <p className="mt-4 text-base text-slate-400">
            Scrape → Clean → Anonymize → Track with DVC → Preview
          </p>
        </header>

        {/* ── Input card ───────────────────────────────────────────────── */}
        <section className="mb-10 rounded-3xl border border-slate-700/60 bg-slate-900/60 p-8 shadow-2xl backdrop-blur-md">
          <h2 className="mb-6 text-lg font-semibold text-slate-200">
            ⚙️ Pipeline Configuration
          </h2>

          <form onSubmit={handleSubmit} className="space-y-6">
            <div>
              <label
                htmlFor="data-url"
                className="mb-2 block text-sm font-medium text-slate-400"
              >
                Data Source URL
              </label>
              <input
                id="data-url"
                type="url"
                required
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://en.wikipedia.org/wiki/..."
                className="w-full rounded-xl border border-slate-600 bg-slate-800/70 px-4 py-3 text-sm text-slate-100 placeholder-slate-500 outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/30"
              />
            </div>

            <button
              id="run-pipeline-btn"
              type="submit"
              disabled={loading}
              className="w-full rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 py-3.5 text-sm font-bold tracking-wide text-white shadow-lg shadow-indigo-700/40 transition-all hover:scale-[1.01] hover:shadow-indigo-600/50 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {loading ? "⏳ Running…" : "🚀 Run Pipeline"}
            </button>
          </form>

          {/* Stage pills */}
          <div className="mt-6 flex flex-wrap gap-2">
            {Object.entries(stages).map(([label, status]) => (
              <StagePill key={label} label={label} status={status} />
            ))}
          </div>

          {/* Spinner */}
          {loading && (
            <div className="mt-5">
              <Spinner />
            </div>
          )}
        </section>

        {/* ── Error banner ─────────────────────────────────────────────── */}
        {error && (
          <div className="mb-8 rounded-2xl border border-red-500/40 bg-red-900/20 px-6 py-4 text-sm text-red-300">
            <span className="mr-2 font-bold text-red-400">❌ Error:</span>
            {error}
          </div>
        )}

        {/* ── Results ──────────────────────────────────────────────────── */}
        {result && (
          <section className="space-y-8">

            {/* Status banner */}
            <div className="flex flex-col gap-2 rounded-2xl border border-emerald-500/40 bg-emerald-900/20 px-6 py-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <p className="text-sm font-semibold text-emerald-300">
                  ✅ {result.message}
                </p>
                <p className="mt-0.5 text-xs text-slate-500">
                  Total of {result.total_records} records processed
                </p>
              </div>
              <button
                id="download-csv-btn"
                onClick={handleDownload}
                className="shrink-0 rounded-xl border border-emerald-500/50 bg-emerald-900/30 px-5 py-2 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-800/40"
              >
                ⬇️ Download CSV
              </button>
            </div>

            {/* Metrics row */}
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
              {[
                { label: "Status", value: result.status.toUpperCase() },
                { label: "Records Returned", value: result.total_records },
                {
                  label: "DVC Steps",
                  value: result.dvc_log?.length ?? 0,
                },
              ].map(({ label, value }) => (
                <div
                  key={label}
                  className="rounded-2xl border border-slate-700 bg-slate-900/70 p-5 text-center"
                >
                  <p className="text-xs font-medium uppercase tracking-widest text-slate-500">
                    {label}
                  </p>
                  <p className="mt-2 text-2xl font-extrabold text-indigo-300">
                    {value}
                  </p>
                </div>
              ))}
            </div>

            {/* Data table */}
            <div className="space-y-8">
              {Array.isArray(result.data) && result.data[0]?.title ? (
                result.data.map((table, idx) => (
                  <div key={idx}>
                    <h3 className="mb-3 text-sm font-semibold uppercase tracking-widest text-slate-500">
                      {table.title} Preview
                    </h3>
                    <DataTable rows={table.rows} />
                  </div>
                ))
              ) : (
                <div>
                  <h3 className="mb-3 text-sm font-semibold uppercase tracking-widest text-slate-500">
                    Cleaned &amp; Anonymized Data Preview
                  </h3>
                  <DataTable rows={result.data} />
                </div>
              )}
            </div>

            {/* DVC log */}
            <DVCLog lines={result.dvc_log} />
          </section>
        )}
      </div>
    </div>
  );
}
