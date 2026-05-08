from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, Any
import re
import difflib
import json
import os
from pathlib import Path
from collections import Counter
from dotenv import load_dotenv

# Load .env from the backend directory
env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)

from app.ml.forecaster import load_data, run_full_analysis
from app.ml.risk import get_allocation_strategy

try:
    from google import genai
    from google.genai import types
except ImportError:
    genai = None
    types = None

router = APIRouter()
_df_cache = None
_doc_index = None


@router.get("/chat/version")
def chat_version():
    p = Path(__file__)
    try:
        ts = p.stat().st_mtime
    except Exception:
        ts = None
    return {"chat_py": str(p), "mtime": ts}


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    reply: str
    matched_department: Optional[str] = None


def _get_df():
    global _df_cache
    if _df_cache is None or _df_cache.empty:
        _df_cache, err = load_data()
        if _df_cache is None or _df_cache.empty:
            raise HTTPException(status_code=500, detail=f"Failed to load dataset: {err}")
    return _df_cache


def _fmt_num(x: Any) -> str:
    try:
        if x is None:
            return "N/A"
        v = float(x)
        if abs(v) >= 1_000_000_000:
            return f"{v:,.0f}"
        if abs(v) >= 1_000_000:
            return f"{v:,.0f}"
        if abs(v) >= 1_000:
            return f"{v:,.0f}"
        return f"{v:,.2f}".rstrip("0").rstrip(".")
    except Exception:
        return str(x)


def _read_text_file(path: Path, max_chars: int = 40_000) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
        return text[:max_chars]
    except Exception:
        return ""


def _tokenize(text: str) -> list[str]:
    text = (text or "").lower()
    text = re.sub(r"[^a-z0-9\s:/._-]+", " ", text)
    parts = [p for p in text.split() if p and len(p) <= 40]
    # remove noisy tokens
    stop = {"the", "a", "an", "and", "or", "to", "of", "in", "for", "on", "at", "is", "are", "was", "were", "be", "with", "this", "that"}
    return [p for p in parts if p not in stop]


def _build_doc_index(df) -> dict:
    """
    Lightweight retrieval index (no external deps):
    - documents: [{id, text, meta}]
    - doc_terms: [Counter(tokens)]
    """
    docs = []

    # Dataset row docs
    cols = set(df.columns)
    has_budget = "total_budget" in cols
    has_gdp = "gdp_share" in cols
    has_note = "anomaly_note" in cols

    tmp = df.copy()
    tmp["department"] = tmp["department"].astype(str)
    tmp["year"] = tmp["year"].astype(int)

    for i, row in tmp.iterrows():
        dept = str(row.get("department", "")).strip()
        yr = int(row.get("year", 0))
        actual = row.get("actual_spending", None)
        budget = row.get("total_budget", None) if has_budget else None
        gdp = row.get("gdp_share", None) if has_gdp else None
        note = str(row.get("anomaly_note", "")).strip() if has_note else ""

        parts = [f"Department: {dept}", f"Year: {yr}", f"actual_spending: {_fmt_num(actual)}"]
        if has_budget:
            parts.append(f"total_budget: {_fmt_num(budget)}")
        if has_gdp:
            parts.append(f"gdp_share: {_fmt_num(gdp)}")
        if note:
            parts.append(f"anomaly_note: {note}")

        text = " | ".join(parts)
        docs.append(
            {
                "id": f"row:{i}",
                "text": text,
                "meta": {"type": "dataset_row", "department": dept, "year": yr},
            }
        )

    # Project docs (small + useful)
    repo_root = Path(__file__).resolve().parents[3]
    project_files = [
        repo_root / "Agent.md",
        repo_root / "progress.md",
        repo_root / "backend" / "main.py",
        repo_root / "backend" / "app" / "api" / "analysis.py",
    ]
    for p in project_files:
        if p.exists():
            content = _read_text_file(p, max_chars=25_000)
            if content.strip():
                docs.append(
                    {
                        "id": f"file:{p.name}",
                        "text": f"File: {p.name}\n{content}",
                        "meta": {"type": "project_file", "file": str(p)},
                    }
                )

    doc_terms = [Counter(_tokenize(d["text"])) for d in docs]
    return {"docs": docs, "doc_terms": doc_terms}


def _get_doc_index(df) -> dict:
    global _doc_index
    if _doc_index is None:
        _doc_index = _build_doc_index(df)
    return _doc_index


def _retrieve(df, query: str, *, top_k: int = 12) -> list[dict]:
    idx = _get_doc_index(df)
    docs = idx["docs"]
    doc_terms = idx["doc_terms"]

    q_terms = Counter(_tokenize(query))
    if not q_terms:
        return []

    scored = []
    for d, terms in zip(docs, doc_terms):
        # weighted token overlap
        score = 0.0
        for t, qv in q_terms.items():
            tv = terms.get(t, 0)
            if tv:
                score += (1.0 + min(tv, 3)) * (1.0 + min(qv, 2))
        if score > 0:
            scored.append((score, d))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [d for _, d in scored[: max(1, int(top_k))]]


def _is_truthy(x: Any) -> bool:
    return str(x).strip().lower() in {"1", "true", "yes", "y", "on"}


def _extract_years(text: str) -> list[int]:
    years = []
    for m in re.findall(r"\b(19\d{2}|20\d{2})\b", text):
        try:
            years.append(int(m))
        except Exception:
            pass
    return sorted(set(years))


def _department_candidates(df) -> list[str]:
    depts = df["department"].dropna().astype(str).unique().tolist()
    return sorted(depts, key=lambda s: s.lower())


def _match_department(df, text: str) -> Optional[str]:
    low = text.lower()
    depts = _department_candidates(df)

    # Exact substring first (fast + deterministic)
    for dept in depts:
        if dept.lower() in low:
            return dept

    # Fuzzy match for short/typo inputs, only if a likely "for <dept>" mention exists
    tokens = re.split(r"[^a-zA-Z0-9]+", low)
    tokens = [t for t in tokens if t]
    if not tokens:
        return None

    # Try matching the longest token segments (up to 3 words)
    joined = " ".join(tokens)
    windows: list[str] = []
    for size in (3, 2, 1):
        for i in range(0, max(len(tokens) - size + 1, 0)):
            windows.append(" ".join(tokens[i:i + size]).strip())

    dept_lows = [d.lower() for d in depts]
    for w in windows[:40]:
        matches = difflib.get_close_matches(w, dept_lows, n=1, cutoff=0.88)
        if matches:
            idx = dept_lows.index(matches[0])
            return depts[idx]

    return None


def _summarize_forecast(result: dict) -> str:
    forecast = result.get("forecast") or []
    risk = result.get("risk") or {}
    if not forecast:
        return "Insufficient data to generate a forecast."

    next_year = forecast[0]
    yr = next_year.get("year", "N/A")
    lo = next_year.get("yhat_lower", "N/A")
    hi = next_year.get("yhat_upper", "N/A")
    yhat = next_year.get("yhat", "N/A")
    level = risk.get("level", "N/A")
    score = risk.get("score", "N/A")
    mape = risk.get("mape", "N/A")
    anomalies = risk.get("anomaly_count", "N/A")

    return (
        f"Next-year forecast ({yr}): {_fmt_num(yhat)} (80% CI: {_fmt_num(lo)} - {_fmt_num(hi)}).\n"
        f"Risk: {level} (score {_fmt_num(score)}), MAPE {_fmt_num(mape)}%, anomalies {_fmt_num(anomalies)}."
    )


def _pick_forecast_row(result: dict, year: Optional[int]) -> Optional[dict]:
    forecast = result.get("forecast") or []
    if not forecast:
        return None
    if year is None:
        return forecast[0]
    for row in forecast:
        if int(row.get("year", -1)) == int(year):
            return row
    return None


def _dataset_tool_answer(
    df,
    *,
    metric: str = "actual_spending",
    year: Optional[int] = None,
    department: Optional[str] = None,
    op: str = "sum",
    top_n: Optional[int] = None,
) -> str:
    metric = str(metric or "actual_spending")
    if metric not in df.columns:
        return f"Metric '{metric}' is not available. Available columns: {', '.join(df.columns)}"

    if year is not None:
        try:
            year = int(year)
        except Exception:
            return "Invalid year."

    op = str(op or "sum").lower()
    if op not in {"sum", "mean", "min", "max", "count"}:
        return "Unsupported operation. Use sum|mean|min|max|count."

    work = df.copy()
    work["department"] = work["department"].astype(str)
    work["year"] = work["year"].astype(int)

    if op == "count" and "department" in metric.lower():
        count = work["department"].nunique()
        return f"There are {count} unique departments in the dataset."

    if year is not None:
        work = work[work["year"] == year]
    if department:
        work = work[work["department"] == str(department)]

    if work.empty:
        scope = []
        if department:
            scope.append(f"department='{department}'")
        if year is not None:
            scope.append(f"year={year}")
        return "No data found for " + (", ".join(scope) if scope else "the requested filter") + "."

    if top_n is not None:
        try:
            n = max(1, min(20, int(top_n)))
        except Exception:
            n = 5
        grouped = work.groupby("department", as_index=False)[metric].sum().sort_values(metric, ascending=False).head(n)
        header = f"| # | Department | {metric.replace('_', ' ').title()} |\n|---|---|---|\n"
        rows = [f"| {i+1} | {row['department']} | {_fmt_num(row[metric])} |" for i, row in grouped.reset_index(drop=True).iterrows()]
        yr_label = f" in {year}" if year is not None else ""
        return f"### Top {len(rows)} Departments{yr_label}\n" + header + "\n".join(rows)

    series = work[metric].dropna()
    if series.empty:
        return f"No '{metric}' values found for the requested filter."

    if op == "sum":
        val = float(series.sum())
    elif op == "mean":
        val = float(series.mean())
    elif op == "min":
        val = float(series.min())
    else:
        val = float(series.max())

    scope = []
    if department:
        scope.append(str(department))
    if year is not None:
        scope.append(str(year))
    prefix = " / ".join(scope) + " — " if scope else ""
    return f"{prefix}{op} {metric.replace('_', ' ')}: {_fmt_num(val)}"


def _forecast_tool_answer(df, *, department: Optional[str] = None, year: Optional[int] = None) -> tuple[str, Optional[str]]:
    work = df.copy()
    work["department"] = work["department"].astype(str)
    matched = None

    if department:
        matched = _match_department(work, str(department))
        if matched is None:
            # try exact
            if str(department) in set(work["department"].unique()):
                matched = str(department)
        if matched is None:
            return (f"Department '{department}' not found. Ask 'list departments' to see available values.", None)

    if year is not None:
        try:
            year = int(year)
        except Exception:
            year = None

    if matched is None:
        agg = work.groupby("year", as_index=False)["actual_spending"].sum().sort_values("year")
        result = run_full_analysis(agg, forecast_years=5)
        row = _pick_forecast_row(result, year)
        if row is None:
            return ("Insufficient data to generate a forecast.", None)
        return (
            "Overview (all departments) forecast:\n"
            f"{int(row['year'])}: {_fmt_num(row['yhat'])} (80% CI: {_fmt_num(row['yhat_lower'])} - {_fmt_num(row['yhat_upper'])})",
            None,
        )

    df_d = work[work["department"] == matched]
    result = run_full_analysis(df_d, forecast_years=5)
    strategy = get_allocation_strategy(result["risk"]["level"], result["risk"]["growth_pct"] / 100)
    row = _pick_forecast_row(result, year)
    if row is None:
        return (f"{matched}: insufficient data to generate a forecast.", matched)
    return (
        f"{matched} — allocation recommendation: {strategy[0]}.\n"
        f"Rationale: {strategy[1]}\n\n"
        f"Forecast ({int(row['year'])}): {_fmt_num(row['yhat'])} (80% CI: {_fmt_num(row['yhat_lower'])} - {_fmt_num(row['yhat_upper'])})\n"
        f"Reasoning (model-driven): trend extrapolation via Prophet+ARIMA ensemble; risk={result['risk'].get('level','N/A')} "
        f"(score {_fmt_num(result['risk'].get('score'))}), anomalies={_fmt_num(result['risk'].get('anomaly_count'))}, "
        f"MAPE={_fmt_num(result['risk'].get('mape'))}%.",
        matched,
    )


def _answer_stat_question(df, dept: Optional[str], years: list[int], msg_low: str) -> Optional[str]:
    """
    Deterministic answers (no LLM):
    - actual spending / budget / gdp share by year
    - top N departments by spending for a year
    - totals/averages for a range
    """
    metric = None
    if any(k in msg_low for k in ["actual", "spend", "spending", "expenditure"]):
        metric = "actual_spending"
    elif any(k in msg_low for k in ["budget", "allocation", "allocated"]):
        metric = "total_budget" if "total_budget" in df.columns else None
    elif any(k in msg_low for k in ["gdp", "share"]):
        metric = "gdp_share" if "gdp_share" in df.columns else None

    wants_top = any(k in msg_low for k in ["top", "highest", "largest", "biggest"])
    wants_compare = any(k in msg_low for k in ["compare", "vs", "versus", "between"])
    if wants_compare and metric is None:
        metric = "actual_spending"
    wants_anomalies = "anomal" in msg_low or "shock" in msg_low
    wants_reason = any(k in msg_low for k in ["why", "reason", "because", "explain", "dip", "drop", "fall", "spike", "jump", "increase", "decrease"])
    wants_every_year = any(k in msg_low for k in ["every year", "all years", "year wise", "year-wise", "per year", "each year", "for every year"])

    # Budget allocation for every year: year-wise total budget (and optionally latest-year top allocations).
    if wants_every_year and (("budget" in msg_low) or ("allocat" in msg_low) or ("budgeting" in msg_low)) and ("total_budget" in df.columns):
        work = df.copy()
        work["year"] = work["year"].astype(int)
        by_year = work.groupby("year", as_index=False)["total_budget"].sum().sort_values("year")
        header = "| Year | Total Budget |\n|---|---|\n"
        rows = [f"| {int(r['year'])} | {_fmt_num(r['total_budget'])} |" for _, r in by_year.iterrows()]
        table = header + "\n".join(rows)

        if any(k in msg_low for k in ["breakdown", "split", "distribution", "allocated across", "how allocated"]):
            last_year = int(work["year"].max())
            top = (
                work[work["year"] == last_year]
                .groupby("department", as_index=False)["total_budget"]
                .sum()
                .sort_values("total_budget", ascending=False)
                .head(5)
            )
            top_header = f"| # | Department | Budget ({last_year}) |\n|---|---|---|\n"
            top_rows = [f"| {i+1} | {row['department']} | {_fmt_num(row['total_budget'])} |" for i, row in top.reset_index(drop=True).iterrows()]
            return (
                "### Year-wise Total Budget\n" + table + 
                f"\n\n### Top Allocations for {last_year}\n" + top_header + "\n".join(top_rows)
            )

        return "### Year-wise Total Budget\n" + table

    # Anomalies are generated by model (Prophet bounds), not a raw column; answer via analysis.
    if wants_anomalies:
        if dept is None:
            return "Ask anomalies for a department (e.g., 'anomalies for Education')."
        df_d = df[df["department"].astype(str) == dept]
        result = run_full_analysis(df_d, forecast_years=5)
        anoms = result.get("anomalies") or []
        if not anoms:
            return f"{dept}: no significant anomalies detected by the model."
        lines = [f"{a.get('year')}: {a.get('direction')} ({_fmt_num(a.get('actual'))} vs expected {_fmt_num(a.get('expected'))}) {('- ' + a.get('cause')) if a.get('cause') else ''}".rstrip() for a in anoms[:8]]
        more = "" if len(anoms) <= 8 else f"\n(+{len(anoms) - 8} more)"
        return f"{dept} anomalies:\n- " + "\n- ".join(lines) + more

    # Reason/explanation about a year-to-year change: use dataset + (optional) anomaly_note.
    if wants_reason and dept is not None:
        df_d = df[df["department"].astype(str) == dept].copy()
        if df_d.empty:
            return None
        df_d["year"] = df_d["year"].astype(int)
        df_d = df_d.sort_values("year")

        target_year = years[-1] if years else None
        if target_year is None:
            # default to 2020 if mentioned implicitly (common), otherwise last year
            target_year = 2020 if "2020" in msg_low else int(df_d["year"].max())
        # If user asked about a future year, let forecast handler deal with it.
        if int(target_year) > int(df_d["year"].max()):
            return None

        cur = df_d[df_d["year"] == int(target_year)]
        if cur.empty:
            return f"{dept}: no data found for year {target_year}."
        cur_row = cur.iloc[-1]
        cur_actual = cur_row.get("actual_spending", None)

        prev = df_d[df_d["year"] == int(target_year) - 1]
        prev_actual = prev.iloc[-1].get("actual_spending", None) if not prev.empty else None

        note = cur_row.get("anomaly_note", None) if "anomaly_note" in df_d.columns else None
        note = str(note).strip() if note is not None and str(note).strip() and str(note).lower() != "nan" else ""

        delta_txt = ""
        if prev_actual is not None and cur_actual is not None:
            try:
                delta = float(cur_actual) - float(prev_actual)
                pct = (delta / (float(prev_actual) + 1e-9)) * 100.0
                direction = "down" if delta < 0 else "up"
                delta_txt = f"Actual spending changed {direction} by {_fmt_num(abs(delta))} ({_fmt_num(abs(pct))}%) vs {target_year-1}."
            except Exception:
                delta_txt = ""

        lines = [f"{dept} {target_year}:"]
        if cur_actual is not None:
            lines.append(f"- actual_spending: {_fmt_num(cur_actual)}")
        if prev_actual is not None:
            lines.append(f"- {target_year-1} actual_spending: {_fmt_num(prev_actual)}")
        if delta_txt:
            lines.append(f"- change: {delta_txt}")
        if note:
            lines.append(f"- anomaly_note (dataset): {note}")
        else:
            lines.append("- anomaly_note (dataset): not present for this row")
        return "\n".join(lines)

    # Aggregate across all departments for a year (dataset-only).
    if dept is None and metric is not None and years and any(k in msg_low for k in ["all departments", "across all", "total", "sum"]):
        year = years[-1]
        return _dataset_tool_answer(df, metric=metric, year=year, department=None, op="sum", top_n=None)

    # Top N
    if wants_top:
        if metric != "actual_spending":
            metric = "actual_spending"
        n = 5
        m = re.search(r"\btop\s+(\d{1,2})\b", msg_low)
        if m:
            try:
                n = max(1, min(20, int(m.group(1))))
            except Exception:
                n = 5
        year = years[-1] if years else int(df["year"].max())
        df_y = df[df["year"].astype(int) == int(year)]
        if df_y.empty:
            return f"No data found for year {year}."
        top = (
            df_y.groupby("department", as_index=False)[metric]
            .sum()
            .sort_values(metric, ascending=False)
            .head(n)
        )
        header = f"| # | Department | {metric.replace('_', ' ').title()} |\n|---|---|---|\n"
        rows = [f"| {i+1} | {row['department']} | **{_fmt_num(row[metric])}** |" for i, row in top.reset_index(drop=True).iterrows()]
        return f"### Top {len(rows)} Departments in {year}\n" + header + "\n".join(rows)

    # Single department + metric by year
    if dept is not None and metric is not None:
        df_d = df[df["department"].astype(str) == dept].copy()
        if df_d.empty:
            return None
        if years:
            df_d = df_d[df_d["year"].astype(int).isin([int(y) for y in years])]
            if df_d.empty:
                return f"{dept}: no rows found for year(s) {', '.join(map(str, years))}."
        df_d = df_d.sort_values("year")
        rows = df_d[["year", metric]].dropna()
        if rows.empty:
            return f"**{dept}**: {metric.replace('_', ' ')} is unavailable."
        header = f"| Year | {metric.replace('_', ' ').title()} |\n|---|---|\n"
        table_rows = [f"| {int(r['year'])} | **{_fmt_num(r[metric])}** |" for _, r in rows.iterrows()]
        return f"### {dept} — {metric.replace('_', ' ').title()}\n" + header + "\n".join(table_rows)

    # Count of departments
    if any(k in msg_low for k in ["count", "how many"]) and any(k in msg_low for k in ["department", "dept"]):
        count = df["department"].nunique()
        return f"There are {count} unique departments in the dataset."

    # Compare: only support basic compare of 2 depts if user names them (best-effort)
    if wants_compare and (metric is not None or "forecast" in msg_low) and years:
        year = years[-1]
        
        # Try to pick up two departments
        depts = _department_candidates(df)
        hits = [d for d in depts if d.lower() in msg_low]
        hits = list(dict.fromkeys(hits))[:2]
        
        if len(hits) < 2:
            return "For comparisons, mention two departments (e.g., 'compare Health vs Education in 2023')."
        
        a, b = hits[0], hits[1]

        # If user asked for forecast comparison
        if "forecast" in msg_low or year > df["year"].max():
            # Get forecast for department A
            df_a = df[df["department"].astype(str) == a]
            res_a = run_full_analysis(df_a, forecast_years=10)
            row_a = _pick_forecast_row(res_a, year)
            
            # Get forecast for department B
            df_b = df[df["department"].astype(str) == b]
            res_b = run_full_analysis(df_b, forecast_years=10)
            row_b = _pick_forecast_row(res_b, year)

            if row_a is None or row_b is None:
                return f"Insufficient data to compare forecasts for {a} and {b} in {year}."
            
            return (
                f"{year} Forecast Comparison:\n"
                f"- {a}: {_fmt_num(row_a['yhat'])} (80% CI: {_fmt_num(row_a['yhat_lower'])} - {_fmt_num(row_a['yhat_upper'])})\n"
                f"- {b}: {_fmt_num(row_b['yhat'])} (80% CI: {_fmt_num(row_b['yhat_lower'])} - {_fmt_num(row_b['yhat_upper'])})"
            )

        # Historical comparison
        df_y = df[df["year"].astype(int) == int(year)]
        if df_y.empty:
            return f"No data found for year {year}."
            
        a_val = df_y[df_y["department"].astype(str) == a][metric].sum()
        b_val = df_y[df_y["department"].astype(str) == b][metric].sum()
        return f"{year} comparison ({metric.replace('_', ' ')}):\n- {a}: {_fmt_num(a_val)}\n- {b}: {_fmt_num(b_val)}"

    return None


def _try_openai_json_tool_call(prompt: str, context: str) -> Optional[dict]:
    """
    Use OpenAI to route user requests to tools.
    """
    try:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            return None
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        from openai import OpenAI
        client = OpenAI(api_key=api_key)

        system = (
            "You route user requests to tools for a fiscal planning system.\n"
            "All data comes from the initial_dataset (Excel).\n"
            "You understand natural language and abbreviations (e.g., 'depts' for departments).\n"
            "Return ONLY valid JSON, no markdown, no extra text.\n"
            "Available tools:\n"
            "1) dataset_query: {metric, year?, department?, op=sum|mean|min|max, top_n?}\n"
            "2) forecast: {department?, year?}\n"
            "3) list_departments: {}\n"
            "4) compare: {dept1, dept2, year?, metric?, type='historical'|'forecast'}\n"
            "5) app_help: {}\n"
            "If the user asks for a count of departments, use dataset_query with op='count' and metric='department'.\n"
            "If the user asks something outside the scope of these tools (like general conversation or unrelated questions), return {\"tool\":\"none\"}.\n"
            "JSON schema:\n"
            "{\"tool\":\"dataset_query|forecast|list_departments|compare|app_help|none\",\"args\":{...}}"
        )
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": f"Context:\n{context}\n\nUser Request: {prompt}"}
            ],
            response_format={"type": "json_object"},
            temperature=0
        )
        text = response.choices[0].message.content.strip()
        obj = json.loads(text)
        return obj
    except Exception as e:
        print(f"OpenAI Tool Call Error: {e}")
        return None


def _try_openai_answer_from_context(prompt: str, context: str, system_prompt: Optional[str] = None) -> Optional[str]:
    """
    Given retrieved context + tool outputs, ask OpenAI to answer.
    """
    try:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            return None
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        from openai import OpenAI
        client = OpenAI(api_key=api_key)

        system = system_prompt or (
            "You are a strict assistant for a fiscal planning dashboard.\n"
            "Rules:\n"
            "- Use ONLY the provided context.\n"
            "- If the context lacks the answer, say 'Insufficient data in provided context'.\n"
            "- When you state a numeric fact about a department/year, add a citation like [department=NAME, year=YYYY].\n"
            "- Keep it concise.\n"
        )
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": f"Context:\n{context}\n\nUser Question: {prompt}"}
            ],
            temperature=0.2
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"OpenAI Answer Error: {e}")
        return None


def _try_openai_web_search_answer(prompt: str) -> Optional[str]:
    """
    Internet fallback via OpenAI Responses API + hosted web_search tool.
    Enabled only when OPENAI_ENABLE_WEB_FALLBACK is truthy.
    """
    try:
        if not _is_truthy(os.getenv("OPENAI_ENABLE_WEB_FALLBACK", "0")):
            return None
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            return None
        model = os.getenv("OPENAI_WEB_MODEL", os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
        base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")

        import httpx

        # Log that we are attempting web search
        print(f"DEBUG: Attempting web search for: {prompt}")

        payload = {
            "model": model,
            "tools": [{"type": "web_search"}],
            "tool_choice": "auto",
            "instructions": (
                "Answer using web search results. "
                "Be concise and include source URLs if available."
            ),
            "input": prompt,
            "max_output_tokens": 700,
        }

        with httpx.Client(timeout=25.0) as client:
            r = client.post(
                f"{base}/responses",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=payload,
            )
            if r.status_code != 200:
                print(f"DEBUG: Web search API failed with status {r.status_code}: {r.text}")
                return None
            data = r.json()

        text = (data.get("output_text") or "").strip()
        sources = data.get("sources") or []
        urls = []
        for s in sources:
            url = s.get("url") if isinstance(s, dict) else None
            if url:
                urls.append(url)
        urls = list(dict.fromkeys(urls))[:6]
        if urls:
            text = text + "\n\nSources:\n- " + "\n- ".join(urls)
        
        if text:
            print("DEBUG: Web search successful.")
        return text or None
    except Exception as e:
        print(f"OpenAI Web Search Error: {e}")
        return None


def _try_gemini_web_search_answer(prompt: str) -> Optional[str]:
    """
    Internet fallback via Gemini (Google Search grounding).
    """
    try:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key or genai is None:
            return None
        
        print(f"DEBUG: Attempting Gemini web search for: {prompt}")
        client = genai.Client(api_key=api_key)
        
        response = client.models.generate_content(
            model="gemini-flash-latest",
            contents=prompt,
            config=types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())]
            )
        )
        
        text = response.text.strip()
        
        # Check for grounding metadata
        if response.candidates and response.candidates[0].grounding_metadata:
            text += "\n\n(Information retrieved via Google Search)"
            
        if text:
            print("DEBUG: Gemini web search successful.")
        return text or None
    except Exception as e:
        print(f"Gemini Web Search Error: {e}")
        return None


def _try_gemini_json_tool_call(prompt: str, context: str) -> Optional[dict]:
    try:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key or genai is None:
            return None
        
        client = genai.Client(api_key=api_key)
        
        system = (
            "You route user requests to tools for a fiscal planning system.\n"
            "All data comes from the initial_dataset (Excel).\n"
            "Return ONLY valid JSON.\n"
            "Available tools:\n"
            "1) dataset_query: {metric, year?, department?, op=sum|mean|min|max, top_n?}\n"
            "2) forecast: {department?, year?}\n"
            "3) list_departments: {}\n"
            "4) compare: {dept1, dept2, year?, metric?, type='historical'|'forecast'}\n"
            "If the user asks something outside the scope of these tools (like general conversation or unrelated questions), return {\"tool\":\"none\"}.\n"
            "JSON schema: {\"tool\":\"...\",\"args\":{...}}"
        )
        
        full_prompt = f"{system}\n\nContext:\n{context}\n\nUser Request: {prompt}\n\nJSON:"
        response = client.models.generate_content(
            model="gemini-flash-latest",
            contents=full_prompt
        )
        
        text = response.text.strip()
        # Clean up possible markdown code blocks
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()
            
        return json.loads(text)
    except Exception as e:
        print(f"Gemini Tool Call Error: {e}")
        return None


def _try_gemini_answer_from_context(prompt: str, context: str, system_prompt: Optional[str] = None) -> Optional[str]:
    try:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key or genai is None:
            return None
        
        client = genai.Client(api_key=api_key)
        
        system = system_prompt or (
            "You are a helpful assistant for a fiscal planning dashboard.\n"
            "Rules:\n"
            "- Use the provided context to answer dataset-specific questions.\n"
            "- If the question is general or not covered by context, use your internal knowledge to provide a helpful response.\n"
            "- Keep answers concise and professional.\n"
        )
        
        response = client.models.generate_content(
            model="gemini-flash-latest",
            contents=f"{system}\n\nContext:\n{context}\n\nUser Question: {prompt}"
        )
        return response.text.strip()
    except Exception as e:
        print(f"Gemini Answer Error: {e}")
        return None


def _web_mode() -> str:
    """
    Controls when internet lookup is used:
    - OPENAI_WEB_MODE=fallback (default): only after dataset/project lookup fails
    - OPENAI_WEB_MODE=always: always try web search for non-dataset questions
    """
    return (os.getenv("OPENAI_WEB_MODE", "fallback") or "fallback").strip().lower()


def _append_citations(reply: str, retrieved: list[dict]) -> str:
    """
    If LLM doesn't include citations, append a compact source list.
    """
    if "[" in reply and "department=" in reply and "year=" in reply:
        return reply
    cites = []
    seen = set()
    for d in retrieved:
        meta = d.get("meta") or {}
        if meta.get("type") == "dataset_row":
            key = (meta.get("department"), meta.get("year"))
            if key in seen:
                continue
            seen.add(key)
            cites.append(f"{key[0]} {key[1]}")
        elif meta.get("type") == "project_file":
            f = meta.get("file")
            if f and f not in seen:
                seen.add(f)
                cites.append(Path(str(f)).name)
        if len(cites) >= 8:
            break
    if not cites:
        return reply
    return reply.rstrip() + "\n\nSources: " + ", ".join(cites)


def _finance_faq(msg_low: str) -> Optional[str]:
    if re.search(r"\bgdp\b", msg_low):
        return (
            "GDP = Gross Domestic Product.\n"
            "- Total value of final goods/services produced within a country over a period.\n"
            "- In this app, 'gdp_share' (if present) represents spending as a share of GDP."
        )
    if "inflation" in msg_low or re.search(r"\bcpi\b", msg_low):
        return (
            "Inflation = the rate at which prices rise over time, reducing purchasing power.\n"
            "- It’s often measured by CPI (Consumer Price Index).\n"
            "- Higher inflation means the same budget buys fewer goods/services unless allocations rise."
        )
    if "mape" in msg_low:
        return (
            "MAPE = Mean Absolute Percentage Error.\n"
            "- Average forecast error expressed as a percentage (lower is better)."
        )
    if any(k in msg_low for k in ["confidence interval", " ci", " interval", "yhat_lower", "yhat_upper"]):
        return (
            "Confidence interval (CI): a range likely to contain the true value.\n"
            "- Forecasts here show an 80% CI (lower–upper bounds)."
        )
    if "anomal" in msg_low or "shock" in msg_low:
        return (
            "Anomaly (this app): a historical point where actual spending falls outside the model’s expected range.\n"
            "- Ask: 'anomalies for <dept>' to see detected years and direction."
        )
    if "risk" in msg_low and "score" in msg_low:
        return (
            "Risk score (0–1) summarizes instability using growth, anomaly count, and MAPE.\n"
            "- Higher score ⇒ higher risk level."
        )
    return None


def _app_help_block() -> str:
    return (
        "Backend API (base: http://127.0.0.1:8000/api):\n"
        "- GET /overview\n"
        "- GET /departments\n"
        "- GET /department/{dept_name}\n"
        "- POST /upload (excel)\n"
        "- GET /admin/performance\n"
        "- POST /chat\n"
        "\nFrontend: http://127.0.0.1:5173/"
    )


@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    msg = (req.message or "").strip()
    if not msg:
        raise HTTPException(status_code=400, detail="Message is required.")

    low = msg.lower()
    low_norm = re.sub(r"\s+", " ", low).strip()

    help_text = (
        "Ask me things like:\n"
        "- 'overview forecast'\n"
        "- 'forecast for Education'\n"
        "- 'list depts'\n"
        "- 'how many depts are there?'\n"
        "- 'compare Health vs Education in 2025'\n"
        "- 'what endpoints does this project have?'\n"
        "- 'what is GDP?'\n"
        "- 'what is inflation?'\n"
        "- 'how was budget allocated for every year?'\n"
        "\n(If you're still seeing an old help message, restart the backend and check GET /api/chat/version.)\n"
    )

    if any(k in low_norm for k in ["help", "what can you do", "commands"]):
        return ChatResponse(reply=help_text)

    # If user pasted a shell command into chat, guide them.
    if low_norm.startswith("$env:") or low_norm.startswith("export ") or "setx " in low_norm:
        return ChatResponse(
            reply=(
                "That looks like a terminal command. Run it in PowerShell/terminal (not in the chat box), then restart the backend.\n\n"
                "Example (PowerShell):\n"
                "- $env:OPENAI_API_KEY = \"...\"\n"
                "- $env:OPENAI_MODEL = \"gpt-4o-mini\""
            )
        )

    faq = _finance_faq(low_norm)
    if faq:
        return ChatResponse(reply=faq)

    # App endpoints / routes
    if any(k in low_norm for k in ["endpoint", "endpoints", "route", "routes", "api"]):
        if "api" in low_norm or "endpoint" in low_norm or "route" in low_norm:
            return ChatResponse(reply=_app_help_block())

    if any(k in low_norm for k in ["how to run", "run project", "run the app", "run app", "start project", "start backend", "start frontend"]):
        return ChatResponse(
            reply=(
                "Run steps:\n"
                "1) Backend:\n"
                "- cd backend\n"
                "- python -m uvicorn main:app --reload --port 8000\n"
                "2) Frontend:\n"
                "- cd frontend\n"
                "- npm install\n"
                "- npm run dev\n"
                "Open: http://127.0.0.1:5173/"
            )
        )

    df = _get_df()

    # "last year" / "latest year" helper
    wants_last_year = any(k in low_norm for k in ["last year", "latest year", "most recent year", "recent year", "previous year"])
    wants_last_year = wants_last_year or (("last" in low_norm or "latest" in low_norm or "recent" in low_norm) and "year" in low_norm)
    if wants_last_year:
        last_year = int(df["year"].max())
        wants_budget = ("budget" in low_norm) or ("budg" in low_norm) or ("allocat" in low_norm)
        metric = "total_budget" if (wants_budget and "total_budget" in df.columns) else "actual_spending"
        if "top" in low_norm:
            return ChatResponse(
                reply=_dataset_tool_answer(df, metric=metric, year=last_year, department=None, op="sum", top_n=5)
            )
        # total across all departments
        return ChatResponse(reply=_dataset_tool_answer(df, metric=metric, year=last_year, department=None, op="sum", top_n=None))

    # Department list intent (avoid catching "all departments" aggregate queries)
    if (
        re.search(r"\b(list|show|available)\b.*\b(departments?|depts?)\b", low)
        or re.search(r"\b(departments?|depts?)\b.*\b(list|show|available)\b", low)
        or "department list" in low or "dept list" in low
    ) and "top" not in low:
        depts = sorted(df["department"].dropna().unique().tolist())
        preview = depts[:20]
        more = "" if len(depts) <= 20 else f"\n(+{len(depts) - 20} more)"
        return ChatResponse(reply="Departments:\n- " + "\n- ".join(preview) + more)

    years = _extract_years(low)
    matched = _match_department(df, low)

    # Deterministic dataset/statistics Q&A first (most accurate).
    stat_answer = _answer_stat_question(df, matched, years, low)
    if stat_answer is not None:
        return ChatResponse(reply=stat_answer, matched_department=matched)

    # Forecast intent.
    if any(k in low for k in ["forecast", "predict", "prediction", "next year", "future", "ci", "confidence"]):
        if matched is None:
            agg = df.groupby("year", as_index=False)["actual_spending"].sum().sort_values("year")
            result = run_full_analysis(agg, forecast_years=5)
            row = _pick_forecast_row(result, years[-1] if years else None)
            if row is None:
                return ChatResponse(reply="Insufficient data to generate a forecast.")
            return ChatResponse(
                reply=(
                    "Overview (all departments) forecast:\n"
                    f"{int(row['year'])}: {_fmt_num(row['yhat'])} (80% CI: {_fmt_num(row['yhat_lower'])} - {_fmt_num(row['yhat_upper'])})"
                )
            )

        df_d = df[df["department"].astype(str) == matched]
        result = run_full_analysis(df_d, forecast_years=5)
        strategy = get_allocation_strategy(result["risk"]["level"], result["risk"]["growth_pct"] / 100)
        row = _pick_forecast_row(result, years[-1] if years else None)
        if row is None:
            return ChatResponse(reply=f"{matched}: insufficient data to generate a forecast.", matched_department=matched)
        return ChatResponse(
            reply=(
                f"{matched} — allocation recommendation: {strategy[0]}.\n"
                f"Rationale: {strategy[1]}\n\n"
                f"Forecast ({int(row['year'])}): {_fmt_num(row['yhat'])} (80% CI: {_fmt_num(row['yhat_lower'])} - {_fmt_num(row['yhat_upper'])})"
            ),
            matched_department=matched,
        )

    if any(k in low for k in ["overview", "total", "all departments", "aggregate", "overall"]):
        agg = df.groupby("year", as_index=False)["actual_spending"].sum().sort_values("year")
        result = run_full_analysis(agg, forecast_years=5)
        summary = _summarize_forecast(result)
        return ChatResponse(reply="Overview (all departments)\n" + summary)

    # Optional free local LLM for "whatever asked" phrasing; provide a tight context snippet.
    context_lines = []
    context_lines.append("Project: FinFis / AntiGravity fiscal planning system.")
    context_lines.append("Dataset columns: " + ", ".join([c for c in df.columns]))
    context_lines.append(f"Year range: {int(df['year'].min())} - {int(df['year'].max())}")
    context_lines.append(f"Departments: {df['department'].nunique()} total")
    if matched is not None:
        df_d = df[df["department"].astype(str) == matched].sort_values("year")
        last = df_d.iloc[-1].to_dict() if not df_d.empty else {}
        context_lines.append(f"Matched department: {matched}")
        if last:
            context_lines.append("Last available row: " + ", ".join([f"{k}={_fmt_num(v)}" for k, v in last.items() if k in ["year", "actual_spending", "total_budget", "gdp_share"] and v is not None]))
    context = "\n".join(context_lines)

    # Tool routing
    tool_call = None
    if os.getenv("GEMINI_API_KEY"):
        tool_call = _try_gemini_json_tool_call(msg, context)
    
    if not tool_call and os.getenv("OPENAI_API_KEY"):
        tool_call = _try_openai_json_tool_call(msg, context)

    if tool_call and isinstance(tool_call.get("tool"), str):
        tool = tool_call["tool"].strip()
        args = tool_call.get("args") or {}
        if not isinstance(args, dict):
            args = {}

        if tool == "list_departments":
            depts = _department_candidates(df)
            preview = depts[:30]
            more = "" if len(depts) <= 30 else f"\n(+{len(depts) - 30} more)"
            return ChatResponse(reply="Departments:\n- " + "\n- ".join(preview) + more)

        if tool == "dataset_query":
            metric = args.get("metric") or "actual_spending"
            year = args.get("year")
            dept = args.get("department")
            op = args.get("op") or "sum"
            top_n = args.get("top_n")
            # Try to resolve dept if present
            resolved = _match_department(df, str(dept)) if dept else None
            if dept and resolved is None:
                resolved = str(dept)
            reply = _dataset_tool_answer(df, metric=str(metric), year=year, department=resolved, op=str(op), top_n=top_n)
            return ChatResponse(reply=reply, matched_department=resolved or matched)

        if tool == "forecast":
            dept = args.get("department")
            year = args.get("year")
            reply, resolved = _forecast_tool_answer(df, department=str(dept) if dept else None, year=year)
            return ChatResponse(reply=reply, matched_department=resolved or matched)

        if tool == "compare":
            d1 = args.get("dept1")
            d2 = args.get("dept2")
            yr = args.get("year") or (years[-1] if years else None)
            m = args.get("metric") or "actual_spending"
            t = args.get("type") or "historical"
            
            # Re-use the deterministic logic for comparison
            # We construct a query that the deterministic logic will catch
            compare_msg = f"compare {d1} and {d2}"
            if yr: compare_msg += f" in {yr}"
            if m: compare_msg += f" for {m}"
            if t == "forecast": compare_msg += " forecast"
            
            reply = _answer_stat_question(df, None, [int(yr)] if yr else [], compare_msg.lower())
            if reply:
                return ChatResponse(reply=reply)
            return ChatResponse(reply=f"Could not compare {d1} and {d2}.")

        if tool == "none":
            # Continue to retrieval / general fallback
            pass
        else:
            # unknown tool or app_help
            return ChatResponse(reply=help_text, matched_department=matched)

    # Explicit web search
    if low_norm.startswith("/web ") or low_norm.startswith("search web:"):
        q = low_norm.replace("/web", "", 1).replace("search web:", "", 1).strip()
        
        web_answer = None
        if os.getenv("GEMINI_API_KEY"):
            web_answer = _try_gemini_web_search_answer(q or msg)
        
        if not web_answer and _is_truthy(os.getenv("OPENAI_ENABLE_WEB_FALLBACK", "0")):
            web_answer = _try_openai_web_search_answer(q or msg)

        if web_answer:
            return ChatResponse(reply=web_answer, matched_department=matched)
        return ChatResponse(
            reply="Web search is not available (check API keys and fallback settings).",
            matched_department=matched,
        )

    # If Ollama is available but didn't produce a tool-call, do a retrieval-based answer.
    retrieved = _retrieve(df, msg, top_k=12)
    if retrieved:
        ctx_parts = []
        ctx_parts.append(context)
        ctx_parts.append("\nRetrieved facts (dataset + project docs):")
        for d in retrieved:
            meta = d.get("meta") or {}
            if meta.get("type") == "dataset_row":
                dept = meta.get("department")
                yr = meta.get("year")
                ctx_parts.append(f"- {d['text']}  [department={dept}, year={yr}]")
            else:
                ctx_parts.append(f"- {d['text'][:2000]}")

        # Add forecast tool output when the question seems predictive.
        if any(k in low for k in ["forecast", "predict", "prediction", "next", "future", "ci", "confidence", "anomal"]):
            fc_text, _ = _forecast_tool_answer(df, department=matched, year=years[-1] if years else None)
            ctx_parts.append("\nComputed forecast/anomaly tool output:")
            ctx_parts.append(fc_text)

        ctx = "\n".join(ctx_parts)
        
        llm_answer = None
        if os.getenv("GEMINI_API_KEY"):
            llm_answer = _try_gemini_answer_from_context(msg, ctx)
        
        if (not llm_answer or "insufficient data" in llm_answer.lower()) and os.getenv("OPENAI_API_KEY"):
            llm_answer = _try_openai_answer_from_context(msg, ctx)

        if llm_answer and "insufficient data" not in llm_answer.lower():
            return ChatResponse(reply=_append_citations(llm_answer, retrieved), matched_department=matched)

    # Final fallback logic:
    # 1) Try automatic web search if local data was insufficient
    web_answer = None
    if os.getenv("GEMINI_API_KEY"):
        web_answer = _try_gemini_web_search_answer(msg)
    
    if not web_answer and _is_truthy(os.getenv("OPENAI_ENABLE_WEB_FALLBACK", "0")):
        web_answer = _try_openai_web_search_answer(msg)
        
    if web_answer:
        return ChatResponse(reply=web_answer, matched_department=matched)

    # 2) Last resort: general conceptual answer
    general_ctx = context + "\n\nProject endpoints:\n" + _app_help_block()
    
    llm_general = None
    guidance = (
        "You are a versatile fiscal assistant. Follow these formatting rules:\n"
        "- Use Markdown tables for any lists of data, years, or comparison points.\n"
        "- Use bold text for key figures.\n"
        "- If the user asks a general finance question, answer using your knowledge.\n"
        "- If they ask about the dataset, use the provided context.\n"
        "- NEVER say 'insufficient data' if you can provide a general helpful answer.\n"
    )
    
    if os.getenv("GEMINI_API_KEY"):
        llm_general = _try_gemini_answer_from_context(msg, general_ctx, system_prompt=guidance)
        
    if (not llm_general or "insufficient data" in llm_general.lower()) and os.getenv("OPENAI_API_KEY"):
        llm_general = _try_openai_answer_from_context(msg, general_ctx, system_prompt=guidance)

    if llm_general and "insufficient data" not in llm_general.lower():
        return ChatResponse(reply=llm_general, matched_department=matched)

    # Final catch-all (Pure LLM - no context constraints)
    pure_llm_reply = None
    if os.getenv("GEMINI_API_KEY"):
        try:
            client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
            response = client.models.generate_content(
                model="gemini-flash-latest",
                contents=f"User is asking: {msg}\nPlease provide a helpful answer."
            )
            pure_llm_reply = response.text.strip()
        except Exception:
            pure_llm_reply = None

    if not pure_llm_reply and os.getenv("OPENAI_API_KEY"):
        try:
            from openai import OpenAI
            client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": msg}]
            )
            pure_llm_reply = response.choices[0].message.content.strip()
        except Exception:
            pure_llm_reply = None

    if pure_llm_reply:
        return ChatResponse(reply=pure_llm_reply, matched_department=matched)

    return ChatResponse(
        reply=(
            "I'm sorry, I'm having trouble connecting to my intelligence engine right now. "
            "Please check your API keys or try again in a moment.\n\n"
            + help_text
        ),
        matched_department=matched,
    )
