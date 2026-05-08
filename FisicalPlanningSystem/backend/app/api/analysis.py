from fastapi import APIRouter, HTTPException, UploadFile, File
from typing import Dict, Any, List
from urllib.parse import unquote
import pandas as pd
import io, os, tempfile

from app.ml.forecaster import load_data, run_full_analysis, DATASET_PATH
from app.ml.risk import get_allocation_strategy

router = APIRouter()
_df_cache = None

def get_df():
    global _df_cache
    if _df_cache is None or _df_cache.empty:
        _df_cache, err = load_data()
        if _df_cache is None or _df_cache.empty:
            raise HTTPException(status_code=500, detail=f"Failed to load dataset: {err}")
    return _df_cache


# ── Department List ────────────────────────────────────────────────────
@router.get("/departments")
def list_departments():
    df = get_df()
    depts = sorted(df["department"].dropna().unique().tolist())
    summaries = []
    for dept in depts:
        df_d = df[df["department"] == dept]
        result = run_full_analysis(df_d, forecast_years=5)
        strategy = get_allocation_strategy(result["risk"]["level"], result["risk"]["growth_pct"] / 100)
        summaries.append({
            "department": dept,
            "risk_score": result["risk"]["score"],
            "risk_level": result["risk"]["level"],
            "recommendation": strategy[0],
        })
    summaries.sort(key=lambda x: x["risk_score"], reverse=True)
    return {"departments": summaries}


# ── Overview: Aggregate All Depts ──────────────────────────────────────
@router.get("/overview")
def get_overview():
    """Returns aggregate (summed) spending + forecast across all departments for the main chart."""
    df = get_df()
    # Sum actual spending by year across all departments
    agg = df.groupby("year", as_index=False)["actual_spending"].sum()
    agg = agg.sort_values("year")
    # Also get total budget if available
    if "total_budget" in df.columns:
        agg_bud = df.groupby("year", as_index=False)["total_budget"].sum()
        agg = agg.merge(agg_bud, on="year", how="left")

    # Run forecast on the aggregated series
    result = run_full_analysis(agg, forecast_years=5)

    # Compute top 5 largest departments by last year spending
    last_year = int(df["year"].max())
    top5 = (df[df["year"] == last_year]
            .nlargest(5, "actual_spending")[["department", "actual_spending"]]
            .to_dict("records"))

    return {
        "historical": result["historical"],
        "forecast": result["forecast"],
        "anomalies": result["anomalies"],
        "risk": result["risk"],
        "top5_departments": top5,
        "total_departments": df["department"].nunique(),
        "year_range": [int(df["year"].min()), int(df["year"].max())]
    }


# ── Single Department Detail ───────────────────────────────────────────
@router.get("/department/{dept_name}")
def get_department_detail(dept_name: str):
    dept_name = unquote(dept_name)
    df = get_df()
    df_d = df[df["department"] == dept_name]
    if df_d.empty:
        raise HTTPException(status_code=404, detail=f"Department '{dept_name}' not found.")
    result = run_full_analysis(df_d, forecast_years=5)
    strategy = get_allocation_strategy(result["risk"]["level"], result["risk"]["growth_pct"] / 100)
    result["allocation_strategy"] = {"recommendation": strategy[0], "rationale": strategy[1]}
    result["department"] = dept_name
    return result


# ── Upload Excel & Analyse ─────────────────────────────────────────────
@router.post("/upload")
async def upload_and_analyse(file: UploadFile = File(...)):
    """Accepts an Excel file upload, detects departments column, runs analysis."""
    if not file.filename.endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Only Excel files (.xlsx/.xls) are accepted.")

    contents = await file.read()
    try:
        df, err = load_data_from_bytes(contents)
        if df is None or df.empty:
            raise HTTPException(status_code=422, detail=f"Could not parse the uploaded file: {err}")
    except Exception as e:
        raise HTTPException(status_code=422, detail=str(e))

    departments = df["department"].dropna().unique().tolist()
    results = []
    for dept in departments:
        df_d = df[df["department"] == dept]
        res = run_full_analysis(df_d, forecast_years=5)
        strategy = get_allocation_strategy(res["risk"]["level"], res["risk"]["growth_pct"] / 100)
        results.append({
            "department": dept,
            "risk_score": res["risk"]["score"],
            "risk_level": res["risk"]["level"],
            "recommendation": strategy[0],
            "forecast": res["forecast"],
            "anomaly_count": res["risk"]["anomaly_count"],
            "mape": res["risk"]["mape"],
            "growth_pct": res["risk"]["growth_pct"],
        })
    results.sort(key=lambda x: x["risk_score"], reverse=True)
    return {"filename": file.filename, "departments_found": len(departments), "results": results}


# ── Admin: Model Performance ───────────────────────────────────────────
@router.get("/admin/performance")
def get_model_performance():
    """Returns per-department MAPE, anomaly counts, risk scores for model evaluation."""
    df = get_df()
    depts = df["department"].dropna().unique().tolist()
    perf = []
    for dept in depts:
        df_d = df[df["department"] == dept]
        result = run_full_analysis(df_d, forecast_years=5)
        r = result["risk"]
        perf.append({
            "department": dept,
            "mape": r["mape"],
            "risk_score": r["score"],
            "risk_level": r["level"],
            "anomaly_count": r["anomaly_count"],
            "growth_pct": r["growth_pct"],
            "mape_component": r["components"].get("mape_weight", 0),
            "data_points": len(result["historical"]),
        })
    perf.sort(key=lambda x: x["mape"], reverse=True)
    # Summary stats
    mapes = [p["mape"] for p in perf]
    return {
        "departments": perf,
        "summary": {
            "avg_mape": round(sum(mapes) / len(mapes), 2) if mapes else 0,
            "max_mape": round(max(mapes), 2) if mapes else 0,
            "min_mape": round(min(mapes), 2) if mapes else 0,
            "depts_above_15pct_mape": sum(1 for m in mapes if m > 15),
            "total_departments": len(perf),
        }
    }


# ── Debug ──────────────────────────────────────────────────────────────
@router.get("/debug")
def debug_columns():
    import pandas as pd
    target = DATASET_PATH
    try:
        xls = pd.ExcelFile(target)
        result = {"file_found": True, "sheets": xls.sheet_names, "columns_per_sheet": {}}
        for sheet in xls.sheet_names:
            d = pd.read_excel(xls, sheet_name=sheet, nrows=3)
            result["columns_per_sheet"][sheet] = list(d.columns)
        return result
    except Exception as e:
        return {"file_found": False, "error": str(e)}


# ── Helper for file upload ─────────────────────────────────────────────
def load_data_from_bytes(contents: bytes):
    """Same schema normalization as load_data() but operates on bytes."""
    from app.ml.forecaster import load_data as _ld  # reuse same logic via temp file
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
        tmp.write(contents)
        tmp_path = tmp.name
    try:
        df, err = _ld(tmp_path)
        return df, err
    finally:
        os.unlink(tmp_path)
