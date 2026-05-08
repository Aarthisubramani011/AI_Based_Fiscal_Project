import pandas as pd
from prophet import Prophet
import numpy as np
import warnings
from pathlib import Path
from statsmodels.tools.sm_exceptions import ConvergenceWarning
warnings.simplefilter('ignore', ConvergenceWarning)
warnings.simplefilter('ignore', UserWarning)

_REPO_ROOT = Path(__file__).resolve().parents[3]
DATASET_PATH = str(_REPO_ROOT / "initial_dataset.xlsx")

def load_data(filepath: str = DATASET_PATH):
    try:
        xls = pd.ExcelFile(filepath)
        sheets = xls.sheet_names
        target_sheet = next((s for s in sheets if "long format" in s.lower()), sheets[0])
        df = pd.read_excel(xls, sheet_name=target_sheet)

        # Sanitize columns
        df.columns = [
            str(c).strip().lower()
              .replace("\n", "_").replace(" ", "_").replace("-", "_")
              .replace("(", "").replace(")", "")
              .replace("%", "pct").replace("₹", "").replace("/", "_")
            for c in df.columns
        ]

        # Rename to standard schema
        rename_map = {}
        for col in df.columns:
            if "actual" in col and ("spend" in col or "000" in col):
                rename_map[col] = "actual_spending"
            elif "total" in col and "budget" in col:
                rename_map[col] = "total_budget"
            elif "gdp" in col:
                rename_map[col] = "gdp_share"
            elif col == "year":
                rename_map[col] = "year"
            elif col == "department":
                rename_map[col] = "department"
            elif "anomaly" in col and "note" in col:
                rename_map[col] = "anomaly_note"
        df = df.rename(columns=rename_map)

        # Clean
        df = df.dropna(subset=["year", "department"], how="all").reset_index(drop=True)
        df["year"] = pd.to_numeric(df["year"], errors="coerce")
        df["actual_spending"] = pd.to_numeric(df["actual_spending"], errors="coerce")
        df["total_budget"] = pd.to_numeric(df.get("total_budget", pd.Series()), errors="coerce")
        df["gdp_share"] = pd.to_numeric(df.get("gdp_share", pd.Series()), errors="coerce")
        df = df.dropna(subset=["year", "actual_spending"])
        return df, None
    except Exception as e:
        print(f"Failed loading excel {filepath}: {e}")
        return pd.DataFrame(), str(e)


def run_full_analysis(df_dept: pd.DataFrame, forecast_years: int = 5):
    """
    Runs Prophet + ARIMA on one department's data.
    Returns structured historical, forecast, anomalies, and risk components.
    """
    df = df_dept.copy().sort_values("year")
    df["ds"] = pd.to_datetime(df["year"].astype(int).astype(str) + "-12-31")
    df["y"] = df["actual_spending"]

    train_df = df[["ds", "y"]].dropna()

    if len(train_df) < 2:
        return _empty_result()

    # ── Prophet ────────────────────────────────────────────────
    model = Prophet(
        interval_width=0.80,
        yearly_seasonality=False,
        weekly_seasonality=False,
        daily_seasonality=False,
        changepoint_prior_scale=0.3
    )
    model.fit(train_df)

    # Future frame: include historical range + forecast years
    last_hist_year = int(df["year"].max())
    future_years = list(range(last_hist_year + 1, last_hist_year + forecast_years + 1))
    future_dates = [f"{y}-12-31" for y in future_years]
    future_df = model.make_future_dataframe(periods=forecast_years, freq="YE")
    prophet_fc = model.predict(future_df)

    # ── ARIMA ──────────────────────────────────────────────────
    arima_yhat_list = []
    try:
        from statsmodels.tsa.arima.model import ARIMA
        arima_model = ARIMA(train_df["y"].values, order=(1, 1, 0))
        arima_fit = arima_model.fit()
        arima_fc = arima_fit.forecast(steps=forecast_years)
        arima_yhat_list = list(arima_fc)
    except Exception:
        arima_yhat_list = []

    # ── Merge historical into prophet output ───────────────────
    merged = pd.merge(train_df, prophet_fc[["ds", "yhat", "yhat_lower", "yhat_upper"]], on="ds", how="inner")
    merged["is_anomaly"] = (merged["y"] > merged["yhat_upper"]) | (merged["y"] < merged["yhat_lower"])
    merged["year"] = merged["ds"].dt.year

    # ── Historical series (for chart) ─────────────────────────
    hist_rows = []
    for _, row in df.iterrows():
        yr = int(row["year"])
        pr_row = merged[merged["year"] == yr]
        expected = float(pr_row["yhat"].iloc[0]) if not pr_row.empty else None
        is_anom = bool(pr_row["is_anomaly"].iloc[0]) if not pr_row.empty else False
        hist_rows.append({
            "year": yr,
            "actual": float(row["y"]),
            "expected": round(expected, 2) if expected is not None else None,
            "total_budget": float(df_dept[df_dept["year"] == yr]["total_budget"].iloc[0])
                            if "total_budget" in df_dept.columns and len(df_dept[df_dept["year"] == yr]) > 0
                               and not pd.isna(df_dept[df_dept["year"] == yr]["total_budget"].iloc[0])
                            else None,
            "gdp_share": float(df_dept[df_dept["year"] == yr]["gdp_share"].iloc[0])
                         if "gdp_share" in df_dept.columns and len(df_dept[df_dept["year"] == yr]) > 0
                            and not pd.isna(df_dept[df_dept["year"] == yr]["gdp_share"].iloc[0])
                         else None,
            "is_anomaly": is_anom,
            "is_forecast": False
        })

    # ── Forecast series (for chart) ────────────────────────────
    fc_rows = []
    fc_subset = prophet_fc[prophet_fc["ds"].dt.year > last_hist_year].reset_index(drop=True)
    for i, frow in fc_subset.iterrows():
        yr = int(frow["ds"].dt.year if hasattr(frow["ds"], "dt") else frow["ds"].year)
        prophet_y = float(frow["yhat"])
        arima_y = float(arima_yhat_list[i]) if i < len(arima_yhat_list) else prophet_y
        ensemble_y = (prophet_y + arima_y) / 2.0
        fc_rows.append({
            "year": yr,
            "yhat": round(ensemble_y, 2),
            "yhat_lower": round(float(frow["yhat_lower"]), 2),
            "yhat_upper": round(float(frow["yhat_upper"]), 2),
            "is_forecast": True
        })

    # ── Anomalies ──────────────────────────────────────────────
    anomalies = []
    for _, row in merged[merged["is_anomaly"]].iterrows():
        yr = int(row["year"])
        direction = "Positive" if row["y"] > row["yhat_upper"] else "Negative"
        cause = ""
        if yr == 2020:
            cause = "COVID-19 Pandemic"
        elif yr == 2016:
            cause = "Demonetisation Impact"
        elif yr == 2019:
            cause = "Election Year / Policy Shift"
        anomalies.append({
            "year": yr,
            "actual": round(float(row["y"]), 2),
            "expected": round(float(row["yhat"]), 2),
            "lower": round(float(row["yhat_lower"]), 2),
            "upper": round(float(row["yhat_upper"]), 2),
            "direction": direction,
            "cause": cause
        })

    # ── MAPE & Growth ──────────────────────────────────────────
    merged["ape"] = np.abs((merged["y"] - merged["yhat"]) / (merged["y"] + 1e-9))
    mape = float(merged["ape"].mean() * 100)

    vals = train_df["y"].dropna()
    # Guard: avoid divide-by-near-zero for tiny departments
    first_val = vals.iloc[0] if len(vals) >= 2 else 0
    if abs(first_val) < 0.1:
        growth = 0.0
    else:
        growth = float((vals.iloc[-1] - first_val) / (first_val + 1e-9))
    # Cap growth at ±100x (10000%) for display sanity
    growth = max(min(growth, 100.0), -100.0)

    # ── Risk Score ─────────────────────────────────────────────
    g_risk = min(abs(growth / 0.5), 1.0)
    a_risk = min(len(anomalies) / 3.0, 1.0)
    # Cap MAPE contribution at 50% (don't let tiny dept MAPE blow up risk)
    mape_capped = min(mape, 50.0)
    m_risk = min(mape_capped / 20.0, 1.0)
    risk_score = round(min(max((0.4 * g_risk) + (0.35 * a_risk) + (0.25 * m_risk), 0.0), 1.0), 3)
    risk_level = "High" if risk_score > 0.65 else "Medium" if risk_score > 0.35 else "Low"

    return {
        "historical": hist_rows,
        "forecast": fc_rows,
        "anomalies": anomalies,
        "risk": {
            "score": risk_score,
            "level": risk_level,
            "components": {
                "growth_weight": round(g_risk, 3),
                "anomaly_weight": round(a_risk, 3),
                "mape_weight": round(m_risk, 3),
            },
            "growth_pct": round(growth * 100, 1),
            "mape": round(min(mape, 9999.0), 2),  # cap display
            "anomaly_count": len(anomalies),
        },
        "data_quality_warning": f"MAPE: {min(mape, 9999):.1f}% exceeds 15% threshold — predictions may be less reliable." if mape > 15 else None
    }


def _empty_result():
    return {
        "historical": [], "forecast": [], "anomalies": [],
        "risk": {"score": 0, "level": "Low", "components": {}, "growth_pct": 0, "mape": 0, "anomaly_count": 0},
        "data_quality_warning": "Insufficient Data"
    }
