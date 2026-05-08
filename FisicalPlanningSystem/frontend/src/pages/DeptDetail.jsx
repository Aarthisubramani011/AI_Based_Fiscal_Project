import React from 'react';
import {
  ComposedChart, Area, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, Legend, ResponsiveContainer, ReferenceLine, Scatter
} from 'recharts';
import { useDepartmentDetail } from '../hooks/useAnalysis';

// ── Helpers ──────────────────────────────────────────
const riskLevelClass = (level) => {
  if (!level) return '';
  return `badge-${level.toLowerCase()}`;
};

const fmtVal = (v) => v == null ? '—' : `₹${Number(v).toFixed(1)}`;

// ── Custom Tooltip ────────────────────────────────────
function ForecastTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div style={{
      background: '#fff', border: '1px solid #e4e7ec', borderRadius: 8,
      padding: '0.625rem 0.875rem', boxShadow: '0 4px 12px rgba(0,0,0,0.1)',
      fontSize: '0.8125rem', minWidth: 180
    }}>
      <div style={{ fontWeight: 700, marginBottom: '0.4rem' }}>FY{label}</div>
      {payload.map(p => (
        <div key={p.name} style={{ color: p.color, display: 'flex', justifyContent: 'space-between', gap: '1rem' }}>
          <span>{p.name}</span>
          <span style={{ fontWeight: 600 }}>
            {p.value != null ? `₹${Number(p.value).toFixed(1)} Cr` : '—'}
          </span>
        </div>
      ))}
    </div>
  );
}

// ── KPI Card ──────────────────────────────────────────
function KpiCard({ label, value, sub, barPct, barClass }) {
  return (
    <div className="kpi-card">
      <div className="kpi-label">{label}</div>
      <div className="kpi-value">{value}</div>
      {sub && <div className="kpi-sub">{sub}</div>}
      {barPct != null && (
        <div className="risk-bar-bg">
          <div className={`risk-bar-fill ${barClass}`} style={{ width: `${Math.min(barPct, 100)}%` }} />
        </div>
      )}
    </div>
  );
}

// ── Risk Component ─────────────────────────────────────
function RiskComponent({ label, value, pct }) {
  return (
    <div className="risk-component">
      <div className="risk-comp-label">{label}</div>
      <div className="risk-comp-value">{(pct * 100).toFixed(0)}<span style={{ fontSize: '0.875rem', fontWeight: 500, color: 'var(--text-muted)' }}>/100</span></div>
      <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{value}</div>
      <div className="risk-comp-bar-bg">
        <div className="risk-comp-bar" style={{ width: `${(pct * 100).toFixed(0)}%` }} />
      </div>
    </div>
  );
}

// ── Dept Detail Page ──────────────────────────────────
export default function DeptDetail({ deptName }) {
  const { data, loading, error } = useDepartmentDetail(deptName);

  if (loading) return (
    <div className="state-center fadein">
      <div className="loader" />
      <span>Running AI forecasting pipeline…</span>
    </div>
  );

  if (error) return (
    <div className="state-center fadein">
      <span style={{ color: 'var(--risk-high)', fontSize: '0.875rem' }}>Error: {error}</span>
    </div>
  );

  if (!data) return null;

  const { historical, forecast, anomalies, risk, allocation_strategy, data_quality_warning } = data;

  // Build unified chart data: historical + forecast stitched together
  const historicalYears = new Set(historical.map(h => h.year));
  const chartData = [
    ...historical.map(h => ({
      year: h.year,
      actual: h.actual,
      budget: h.total_budget,
      expected: h.expected,
      isAnomaly: h.is_anomaly,
      // Connect actual line to forecast at boundary point
      forecast: null,
      lower: null,
      upper: null,
    })),
    ...forecast.map((f, i) => ({
      year: f.year,
      actual: null,
      budget: null,
      expected: null,
      isAnomaly: false,
      // Stitch: first forecast point should connect to last actual
      forecast: f.yhat,
      lower: f.yhat_lower,
      upper: f.yhat_upper,
    }))
  ];

  // Add bridge point: last historical point duplicated as first forecast reference
  if (historical.length && forecast.length) {
    const lastHist = historical[historical.length - 1];
    const bridgeIdx = chartData.findIndex(r => r.year === forecast[0].year);
    if (bridgeIdx > 0) {
      chartData[bridgeIdx - 1].forecast = lastHist.actual; // stitch line
    }
  }

  const anomalyYears = new Set(anomalies.map(a => a.year));
  const levelClass = (risk.level || '').toLowerCase();

  const kpiBarClass = `fill-${levelClass}`;

  return (
    <div className="fadein" style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      {/* Header */}
      <div className="dept-header">
        <h1>{deptName}</h1>
        <div className="dept-header-badges">
          <span className={`badge ${riskLevelClass(risk.level)}`}>{risk.level} Risk</span>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            {historical.length > 0 ? `${historical[0].year}–${historical[historical.length-1].year}` : ''} · Forecast to {forecast.length ? forecast[forecast.length-1].year : '—'}
          </span>
        </div>
      </div>

      {/* Warning */}
      {data_quality_warning && <div className="warning-bar">{data_quality_warning}</div>}

      {/* KPI Row */}
      <div className="kpi-row">
        <KpiCard
          label="Risk Score"
          value={(risk.score * 100).toFixed(1)}
          sub={`${risk.level} Risk`}
          barPct={risk.score * 100}
          barClass={kpiBarClass}
        />
        <KpiCard
          label="10-Year Growth"
          value={Math.abs(risk.growth_pct) > 9999
            ? 'N/A'
            : `${risk.growth_pct > 0 ? '+' : ''}${risk.growth_pct}%`}
          sub="FY2014 → FY2023"
        />
        <KpiCard
          label="Anomalies Found"
          value={risk.anomaly_count}
          sub="by Prophet CI bounds"
        />
        <KpiCard
          label="Forecast MAPE"
          value={risk.mape > 999 ? `>999%` : `${risk.mape.toFixed(1)}%`}
          sub={risk.mape > 15 ? '⚠ High uncertainty' : 'Acceptable accuracy'}
        />
        {forecast.length > 0 && (
          <KpiCard
            label={`FY${forecast[forecast.length-1].year} Projection`}
            value={`₹${forecast[forecast.length-1].yhat.toFixed(1)}`}
            sub={`₹${forecast[forecast.length-1].yhat_lower.toFixed(1)} – ₹${forecast[forecast.length-1].yhat_upper.toFixed(1)} (80% CI)`}
          />
        )}
      </div>

      {/* Forecast Chart */}
      <div className="section-card">
        <div className="section-title">📈 Historical Spending + 5-Year AI Forecast (Prophet + ARIMA Ensemble)</div>
        <div className="chart-wrap">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={chartData} margin={{ top: 10, right: 20, left: 10, bottom: 5 }}>
              <defs>
                <linearGradient id="ciGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#2563eb" stopOpacity={0.15} />
                  <stop offset="100%" stopColor="#2563eb" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#e4e7ec" />
              <XAxis dataKey="year" tick={{ fontSize: 12, fill: '#98a2b3' }} />
              <YAxis tick={{ fontSize: 12, fill: '#98a2b3' }} tickFormatter={v => `₹${v}`} width={70} domain={[0, 'auto']} />
              <Tooltip content={<ForecastTooltip />} />
              <Legend wrapperStyle={{ fontSize: '0.75rem', paddingTop: '0.75rem' }} />

              {/* CI Band */}
              <Area dataKey="upper" name="CI Upper" stroke="none" fill="url(#ciGrad)" legendType="none" connectNulls />
              <Area dataKey="lower" name="CI Lower" stroke="none" fill="#fff" legendType="none" connectNulls />

              {/* Actual spending line */}
              <Line
                dataKey="actual" name="Actual Spending (₹000 Cr)"
                stroke="#0f172a" strokeWidth={2.5} dot={{ r: 3.5, fill: '#0f172a' }}
                connectNulls activeDot={{ r: 5 }}
              />

              {/* Budget line */}
              <Line
                dataKey="budget" name="Total Budget (₹000 Cr)"
                stroke="#94a3b8" strokeWidth={1.5} strokeDasharray="4 2"
                dot={false} connectNulls
              />

              {/* Forecast line */}
              <Line
                dataKey="forecast" name="AI Forecast (₹000 Cr)"
                stroke="#2563eb" strokeWidth={2.5}
                strokeDasharray="6 3"
                dot={{ r: 3.5, fill: '#2563eb', strokeWidth: 0 }}
                connectNulls activeDot={{ r: 5 }}
              />

              {/* Anomaly markers */}
              {Array.from(anomalyYears).map(yr => (
                <ReferenceLine
                  key={yr} x={yr}
                  stroke="#9333ea" strokeWidth={1.5} strokeDasharray="4 2"
                  label={{ value: `⚠ ${yr}`, fill: '#9333ea', fontSize: 10, position: 'top' }}
                />
              ))}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Two-column lower section */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem' }}>
        {/* Anomaly Table */}
        <div className="section-card">
          <div className="section-title">⚠ Detected Anomalies</div>
          {anomalies.length === 0 ? (
            <p style={{ fontSize: '0.875rem', color: 'var(--text-muted)' }}>No significant anomalies detected.</p>
          ) : (
            <table className="anom-table">
              <thead>
                <tr>
                  <th>Year</th>
                  <th>Direction</th>
                  <th>Actual</th>
                  <th>Expected</th>
                  <th>Cause</th>
                </tr>
              </thead>
              <tbody>
                {anomalies.map((a, i) => (
                  <tr key={i}>
                    <td><strong>{a.year}</strong></td>
                    <td>
                      <span className={`anom-tag ${a.direction === 'Positive' ? 'anom-pos' : 'anom-neg'}`}>
                        {a.direction === 'Positive' ? '▲ Over' : '▼ Under'}
                      </span>
                    </td>
                    <td>₹{a.actual}</td>
                    <td>₹{a.expected}</td>
                    <td style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>{a.cause || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {/* Strategy */}
        <div className="section-card">
          <div className="section-title">🎯 Strategic Allocation Directive</div>
          {allocation_strategy && (
            <>
              <div className="strategy-rec">↗ {allocation_strategy.recommendation}</div>
              <div className="strategy-rationale">{allocation_strategy.rationale}</div>
            </>
          )}

          <div style={{ marginTop: '1.5rem' }}>
            <div className="section-title">📊 Risk Component Breakdown</div>
            <div className="risk-matrix" style={{ marginTop: '0.75rem' }}>
              <RiskComponent
                label="Growth Factor (40%)"
                value={`${(risk.components?.growth_weight * 100 || 0).toFixed(0)}% weight`}
                pct={risk.components?.growth_weight || 0}
              />
              <RiskComponent
                label="Anomaly Factor (35%)"
                value={`${risk.anomaly_count} anomalies`}
                pct={risk.components?.anomaly_weight || 0}
              />
              <RiskComponent
                label="MAPE Factor (25%)"
                value={`${risk.mape.toFixed(1)}% error`}
                pct={risk.components?.mape_weight || 0}
              />
            </div>
          </div>
        </div>
      </div>

      {/* Forecast Table */}
      <div className="section-card">
        <div className="section-title">📋 5-Year Forecast Table (Prophet + ARIMA Ensemble)</div>
        <table className="anom-table">
          <thead>
            <tr>
              <th>Fiscal Year</th>
              <th>Ensemble Forecast</th>
              <th>Lower Bound (80% CI)</th>
              <th>Upper Bound (80% CI)</th>
              <th>Range</th>
            </tr>
          </thead>
          <tbody>
            {forecast.map((f, i) => (
              <tr key={i}>
                <td><strong>FY{f.year}</strong></td>
                <td style={{ fontWeight: 600 }}>₹{f.yhat.toFixed(2)} Cr</td>
                <td>₹{f.yhat_lower.toFixed(2)} Cr</td>
                <td>₹{f.yhat_upper.toFixed(2)} Cr</td>
                <td style={{ color: 'var(--text-muted)' }}>± ₹{((f.yhat_upper - f.yhat_lower) / 2).toFixed(2)} Cr</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
