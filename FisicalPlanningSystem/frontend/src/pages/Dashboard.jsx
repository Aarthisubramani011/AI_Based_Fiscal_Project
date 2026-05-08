import React, { useState } from 'react';
import {
  ComposedChart, Area, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, Legend, ResponsiveContainer, ReferenceLine
} from 'recharts';
import { useOverview, useDepartmentList, useDepartmentDetail } from '../hooks/useAnalysis';

// ── Tooltip ────────────────────────────────────────────────────────────
function ForecastTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="chart-tooltip">
      <div className="ct-year">FY{label}</div>
      {payload.map(p => p.value != null && (
        <div key={p.name} className="ct-row" style={{ color: p.color }}>
          <span>{p.name}</span>
          <span>₹{Number(p.value).toFixed(1)} Cr</span>
        </div>
      ))}
    </div>
  );
}

// ── Overview Chart ─────────────────────────────────────────────────────
function OverviewChart({ data }) {
  const { historical, forecast, anomalies } = data;
  const anomYears = new Set((anomalies || []).map(a => a.year));

  const chartData = [
    ...historical.map((h, i) => ({
      year: h.year,
      actual: h.actual,
      budget: h.total_budget,
      forecast: i === historical.length - 1 ? h.actual : null,
      lower: null, upper: null,
    })),
    ...forecast.map(f => ({
      year: f.year,
      actual: null, budget: null,
      forecast: f.yhat,
      lower: f.yhat_lower,
      upper: f.yhat_upper,
    }))
  ];

  return (
    <ResponsiveContainer width="100%" height="100%">
      <ComposedChart data={chartData} margin={{ top: 10, right: 24, left: 10, bottom: 5 }}>
        <defs>
          <linearGradient id="ciGradOv" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#2563eb" stopOpacity={0.13} />
            <stop offset="100%" stopColor="#2563eb" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="#e4e7ec" />
        <XAxis dataKey="year" tick={{ fontSize: 11, fill: '#98a2b3' }} />
        <YAxis tick={{ fontSize: 11, fill: '#98a2b3' }} tickFormatter={v => `₹${v}`} width={80} domain={[0, 'auto']} />
        <Tooltip content={<ForecastTooltip />} />
        <Legend wrapperStyle={{ fontSize: '0.75rem', paddingTop: '0.5rem' }} />
        <Area dataKey="upper" name="CI Upper" stroke="none" fill="url(#ciGradOv)" legendType="none" connectNulls />
        <Area dataKey="lower" name="CI Lower" stroke="none" fill="#fff" legendType="none" connectNulls />
        <Line dataKey="actual"   name="Total Actual Spending" stroke="#0f172a" strokeWidth={2.5} dot={{ r: 3 }} connectNulls />
        <Line dataKey="budget"   name="Total Budget" stroke="#94a3b8" strokeWidth={1.5} strokeDasharray="4 2" dot={false} connectNulls />
        <Line dataKey="forecast" name="AI Forecast (Ensemble)" stroke="#2563eb" strokeWidth={2.5} strokeDasharray="6 3" dot={{ r: 3, fill: '#2563eb', strokeWidth: 0 }} connectNulls />
        {Array.from(anomYears).map(yr => (
          <ReferenceLine key={yr} x={yr} stroke="#9333ea" strokeWidth={1.5} strokeDasharray="4 2"
            label={{ value: `⚠`, fill: '#9333ea', fontSize: 11, position: 'top' }} />
        ))}
      </ComposedChart>
    </ResponsiveContainer>
  );
}

// ── Dept Chart (smaller, inside detail panel) ──────────────────────────
function DeptChart({ data }) {
  const { historical, forecast, anomalies } = data;
  const anomYears = new Set((anomalies || []).map(a => a.year));

  const chartData = [
    ...historical.map((h, i) => ({
      year: h.year,
      actual: h.actual,
      forecast: i === historical.length - 1 ? h.actual : null,
      lower: null, upper: null,
    })),
    ...forecast.map(f => ({
      year: f.year,
      actual: null,
      forecast: f.yhat,
      lower: f.yhat_lower,
      upper: f.yhat_upper,
    }))
  ];

  return (
    <ResponsiveContainer width="100%" height="100%">
      <ComposedChart data={chartData} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id="ciGradDept" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#2563eb" stopOpacity={0.13} />
            <stop offset="100%" stopColor="#2563eb" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="#e4e7ec" />
        <XAxis dataKey="year" tick={{ fontSize: 10, fill: '#98a2b3' }} />
        <YAxis tick={{ fontSize: 10, fill: '#98a2b3' }} tickFormatter={v => `₹${v}`} width={65} domain={[0, 'auto']} />
        <Tooltip content={<ForecastTooltip />} />
        <Legend wrapperStyle={{ fontSize: '0.7rem' }} />
        <Area dataKey="upper" name="CI Upper" stroke="none" fill="url(#ciGradDept)" legendType="none" connectNulls />
        <Area dataKey="lower" name="CI Lower" stroke="none" fill="#fff" legendType="none" connectNulls />
        <Line dataKey="actual"   name="Actual Spending" stroke="#0f172a" strokeWidth={2} dot={{ r: 3 }} connectNulls />
        <Line dataKey="forecast" name="AI Forecast" stroke="#2563eb" strokeWidth={2} strokeDasharray="6 3" dot={{ r: 3, fill: '#2563eb', strokeWidth: 0 }} connectNulls />
        {Array.from(anomYears).map(yr => <ReferenceLine key={yr} x={yr} stroke="#9333ea" strokeWidth={1.5} strokeDasharray="3 2" />)}
      </ComposedChart>
    </ResponsiveContainer>
  );
}

// ── KPI mini card ──────────────────────────────────────────────────────
function KpiCard({ label, value, sub, accent }) {
  return (
    <div className="kpi-card">
      <div className="kpi-label">{label}</div>
      <div className="kpi-value" style={accent ? { color: accent } : {}}>{value}</div>
      {sub && <div className="kpi-sub">{sub}</div>}
    </div>
  );
}

// ── Badge ──────────────────────────────────────────────────────────────
function Badge({ level }) {
  const c = (level || '').toLowerCase();
  return <span className={`badge badge-${c}`}>{level} Risk</span>;
}

// ── Dept Detail Panel ──────────────────────────────────────────────────
function DeptDetail({ deptName }) {
  const { data, loading, error } = useDepartmentDetail(deptName);

  if (loading) return <div className="dept-loading"><div className="loader" /> <span>Running AI pipeline…</span></div>;
  if (error)   return <div className="dept-loading" style={{ color: 'var(--risk-high)' }}>Error: {error}</div>;
  if (!data)   return null;

  const { risk, forecast, anomalies, allocation_strategy } = data;
  const levelCls = (risk.level || '').toLowerCase();

  return (
    <div className="dept-detail-panel fadein">
      <div className="ddp-header">
        <h2 className="ddp-name">{deptName}</h2>
        <Badge level={risk.level} />
      </div>

      {/* KPIs */}
      <div className="ddp-kpis">
        <KpiCard label="Risk Score" value={`${(risk.score * 100).toFixed(1)}`}
          sub={risk.level + ' Risk'} accent={levelCls === 'high' ? 'var(--risk-high)' : levelCls === 'medium' ? 'var(--risk-med)' : 'var(--risk-low)'} />
        <KpiCard label="10-Yr Growth" value={Math.abs(risk.growth_pct) > 9999 ? 'N/A' : `${risk.growth_pct > 0 ? '+' : ''}${risk.growth_pct}%`} sub="FY2014→FY2023" />
        <KpiCard label="Anomalies" value={risk.anomaly_count} sub="detected by CI" />
        <KpiCard label="MAPE" value={risk.mape > 999 ? '>999%' : `${risk.mape.toFixed(1)}%`} sub={risk.mape > 15 ? '⚠ High uncertainty' : 'Good accuracy'} />
        {forecast.length > 0 && (
          <KpiCard label={`FY${forecast[forecast.length-1].year} Forecast`}
            value={`₹${forecast[forecast.length-1].yhat.toFixed(1)}`}
            sub={`±₹${((forecast[forecast.length-1].yhat_upper - forecast[forecast.length-1].yhat_lower)/2).toFixed(1)} (80% CI)`} />
        )}
      </div>

      {/* Chart */}
      <div className="ddp-chart">
        <DeptChart data={data} />
      </div>

      {/* Info row */}
      <div className="ddp-info-row">
        {/* Anomalies */}
        <div className="ddp-info-card">
          <div className="section-title">⚠ Anomalies</div>
          {anomalies.length === 0
            ? <p className="muted-text">No anomalies detected.</p>
            : <table className="anom-table">
                <thead><tr><th>Year</th><th>Type</th><th>Actual</th><th>Expected</th><th>Cause</th></tr></thead>
                <tbody>
                  {anomalies.map((a, i) => (
                    <tr key={i}>
                      <td><strong>{a.year}</strong></td>
                      <td><span className={`anom-tag ${a.direction === 'Positive' ? 'anom-pos' : 'anom-neg'}`}>
                        {a.direction === 'Positive' ? '▲' : '▼'} {a.direction}</span></td>
                      <td>₹{a.actual}</td>
                      <td>₹{a.expected}</td>
                      <td className="muted-text">{a.cause || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
          }
        </div>

        {/* Forecast Table */}
        <div className="ddp-info-card">
          <div className="section-title">📋 5-Year Forecast</div>
          <table className="anom-table">
            <thead><tr><th>Year</th><th>Forecast</th><th>Lower</th><th>Upper</th></tr></thead>
            <tbody>
              {forecast.map((f, i) => (
                <tr key={i}>
                  <td><strong>FY{f.year}</strong></td>
                  <td style={{ fontWeight: 600 }}>₹{f.yhat.toFixed(1)}</td>
                  <td className="muted-text">₹{f.yhat_lower.toFixed(1)}</td>
                  <td className="muted-text">₹{f.yhat_upper.toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {allocation_strategy && (
            <div style={{ marginTop: '1rem' }}>
              <div className="strategy-rec">↗ {allocation_strategy.recommendation}</div>
              <div className="strategy-rationale">{allocation_strategy.rationale}</div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ── MAIN DASHBOARD ─────────────────────────────────────────────────────
export default function Dashboard() {
  const { data: overview, loading: ovLoading } = useOverview();
  const { departments, loading: deptLoading }  = useDepartmentList();
  const [selectedDept, setSelectedDept] = useState('');

  const riskColor = (level) =>
    level === 'High' ? 'var(--risk-high)' : level === 'Medium' ? 'var(--risk-med)' : 'var(--risk-low)';

  return (
    <div className="dashboard-view">
      {/* ── Left panel: stats + dept selector ── */}
      <aside className="dash-sidebar">
        <div className="dash-sidebar-header">
          <div className="section-title" style={{ marginBottom: 0 }}>Overview Stats</div>
        </div>

        {overview && (
          <div className="ov-stats">
            <div className="ov-stat-item">
              <span className="ov-stat-label">Departments</span>
              <span className="ov-stat-value">{overview.total_departments}</span>
            </div>
            <div className="ov-stat-item">
              <span className="ov-stat-label">Year Range</span>
              <span className="ov-stat-value">{overview.year_range?.[0]}–{overview.year_range?.[1]}</span>
            </div>
            <div className="ov-stat-item">
              <span className="ov-stat-label">Total Anomalies (Agg)</span>
              <span className="ov-stat-value">{overview.anomalies?.length || 0}</span>
            </div>
            <div className="ov-stat-item">
              <span className="ov-stat-label">Ensemble Model</span>
              <span className="ov-stat-value" style={{ fontSize: '0.75rem' }}>Prophet + ARIMA</span>
            </div>
          </div>
        )}

        {/* Top 5 by spending */}
        {overview?.top5_departments && (
          <div className="ov-top5">
            <div className="section-title">Top 5 by Spending (Last Year)</div>
            {overview.top5_departments.map((d, i) => (
              <div key={i} className="top5-row">
                <span className="top5-rank">{i + 1}</span>
                <span className="top5-name">{d.department}</span>
                <span className="top5-val">₹{d.actual_spending.toFixed(0)}</span>
              </div>
            ))}
          </div>
        )}

        {/* Department Selector */}
        <div className="dept-selector-block">
          <div className="section-title">Department Detail</div>
          <select
            className="dept-select"
            value={selectedDept}
            onChange={e => setSelectedDept(e.target.value)}
          >
            <option value="">— Select a department —</option>
            {departments.map(d => (
              <option key={d.department} value={d.department}>
                {d.department}
              </option>
            ))}
          </select>
        </div>

        {/* Risk Rankings */}
        <div className="risk-rank-block">
          <div className="section-title">Risk Rankings</div>
          <div className="risk-rank-list">
            {departments.slice(0, 15).map((d, i) => (
              <div
                key={i}
                className={`risk-rank-row ${selectedDept === d.department ? 'selected' : ''}`}
                onClick={() => setSelectedDept(d.department)}
              >
                <span className="rr-dot" style={{ background: riskColor(d.risk_level) }} />
                <span className="rr-name">{d.department}</span>
                <span className="rr-score">{(d.risk_score * 100).toFixed(0)}</span>
              </div>
            ))}
          </div>
        </div>
      </aside>

      {/* ── Main panel ── */}
      <div className="dash-main">
        {/* Aggregate overview chart */}
        <div className="section-card">
          <div className="section-title-row">
            <span className="section-title">
              📈 Aggregate Fiscal Spending: All {overview?.total_departments || ''} Departments + 5-Year Forecast
            </span>
            <span className="chart-legend-note">——— Historical &nbsp;&nbsp; - - - Forecast &nbsp;&nbsp; <span style={{ color: '#9333ea' }}>| Anomaly</span></span>
          </div>
          <div className="main-chart-wrap">
            {ovLoading
              ? <div className="state-center"><div className="loader" /></div>
              : overview && <OverviewChart data={overview} />
            }
          </div>
        </div>

        {/* Dept detail panel (conditional) */}
        {selectedDept
          ? <DeptDetail deptName={selectedDept} />
          : (
            <div className="empty-dept-hint">
              <div style={{ fontSize: '2rem' }}>⬆</div>
              <p>Select a department from the sidebar dropdown or the risk rankings list to see its individual forecast, anomalies, and risk breakdown.</p>
            </div>
          )
        }
      </div>
    </div>
  );
}
