def format_response(dept_name: str, forecast: dict, anomalies: list, risk_score: float, risk_level: str, alloc_strategy: tuple, mape: float):
    """
    Formats the strict JSON schema required by Agent.md
    """
    
    # Exec Summary formatting
    exec_summary = f"{dept_name} fiscal health is {risk_level.lower()} risk. Expected trajectory indicates a {alloc_strategy[0].lower()} strategy."
    
    # 2025 CI string — values are in ₹000 Cr (INR Thousand Crore)
    if forecast['yhat'] == 0:
        forecast_str = "Insufficient Data"
    else:
        forecast_str = f"₹{forecast['yhat_lower']:.1f} – ₹{forecast['yhat_upper']:.1f} (₹000 Cr)"
    
    # Data Quality Warning
    warning = None
    if mape > 15.0:
        warning = f"Data_Quality_Warning: High error margin detected (MAPE: {mape:.1f}%)."
    elif not forecast['yhat']:
         warning = "Insufficient Data to generate complete forecast."

    return {
        "exec_summary": exec_summary,
        "department_metrics": {
            "risk_score": risk_score,
            "risk_level": risk_level,
            "forecast_2025": forecast_str
        },
        "anomalies": anomalies if anomalies else ["No significant shocks detected."],
        "allocation_strategy": {
            "recommendation": alloc_strategy[0],
            "rationale": alloc_strategy[1]
        },
        "data_quality_warning": warning
    }
