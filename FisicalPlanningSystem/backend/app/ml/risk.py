def calculate_risk(growth_pct: float, num_anomalies: int, mape: float) -> tuple[float, str]:
    """
    Risk Formula: Risk = (0.4 * Growth) + (0.35 * Anomalies) + (0.25 * MAPE)
    Since metrics have different scales, we normalize them heuristically for a 0-1 outcome.
    - Growth normalized against 50% max extreme.
    - Anomalies normalized against max 3.
    - MAPE normalized against 20%.
    """
    g_norm = min(max(growth_pct / 0.5, -1), 1)  # -1 to 1 based on +/- 50% growth
    # For risk, high positive growth can mean high spending risk, but let's take absolute growth as instability
    g_risk = abs(g_norm)
    
    a_risk = min(num_anomalies / 3.0, 1.0)
    m_risk = min(mape / 20.0, 1.0) # If MAPE is 20% or more, risk is 1 for this term
    
    risk_score = (0.4 * g_risk) + (0.35 * a_risk) + (0.25 * m_risk)
    
    # Cap between 0 and 1
    risk_score = min(max(risk_score, 0.0), 1.0)
    
    if risk_score > 0.65:
        level = "High"
    elif risk_score > 0.35:
        level = "Medium"
    else:
        level = "Low"
        
    return float(round(risk_score, 3)), level

def get_allocation_strategy(risk_level: str, growth: float) -> tuple[str, str]:
    if risk_level == "High":
        if growth > 0:
            return "Tighten", "High risk with positive spending trajectory; tightening required to stabilize variances."
        return "Pivot", "High risk with erratic dips; consider structural review and pivot funding."
    elif risk_level == "Medium":
        return "Maintain", "Medium risk score. Regular monitoring recommended but current trajectory is acceptable."
    else:
        return "Increase", "Low risk with predictable trajectories. Safe to increase allocation."
