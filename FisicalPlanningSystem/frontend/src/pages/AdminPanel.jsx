import React, { useState } from 'react';
import { useAdminPerformance } from '../hooks/useAnalysis';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell, ScatterChart, Scatter, ZAxis, Legend
} from 'recharts';

const mapeColor = (mape) =>
  mape > 30 ? '#b91c1c' : mape > 15 ? '#b45309' : '#047857';

export default function AdminPanel() {
  const { data, loading, error } = useAdminPerformance();
  const [sortBy, setSortBy] = useState('mape');
  const [filter, setFilter] = useState('all');

  if (loading) return <div className="state-center fadein"><div className="loader" /><span>Computing model evaluations…</span></div>;
  if (error)   return <div className="state-center"><span style={{ color: 'var(--risk-high)' }}>Error: {error}</span></div>;
  if (!data)   return null;

  const { departments, summary } = data;

  const sorted = [...departments]
    .filter(d => filter === 'all' || d.risk_level === filter)
    .sort((a, b) => sortBy === 'mape' ? b.mape - a.mape
      : sortBy === 'risk' ? b.risk_score - a.risk_score
      : a.department.localeCompare(b.department));

  // Chart: Top 20 by MAPE
  const top20 = [...departments].sort((a, b) => b.mape - a.mape).slice(0, 20);

  return (
    <div className="admin-view fadein">
      <div className="admin-header">
        <h1>⚙ Model Performance & Evaluation</h1>
        <p>MAPE (Mean Absolute Percentage Error), risk score distribution, and forecast accuracy across all {summary.total_departments} departments.</p>
      </div>

      {/* Summary KPIs */}
      <div className="admin-kpi-row">
        <div className="kpi-card">
          <div className="kpi-label">Avg MAPE</div>
          <div className="kpi-value">{summary.avg_mape}%</div>
          <div className="kpi-sub">Across all departments</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Best MAPE</div>
          <div className="kpi-value" style={{ color: 'var(--risk-low)' }}>{summary.min_mape}%</div>
          <div className="kpi-sub">Highest accuracy dept</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Worst MAPE</div>
          <div className="kpi-value" style={{ color: 'var(--risk-high)' }}>{summary.max_mape > 999 ? '>999%' : `${summary.max_mape}%`}</div>
          <div className="kpi-sub">Lowest accuracy dept</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">High-Error Depts</div>
          <div className="kpi-value">{summary.depts_above_15pct_mape}</div>
          <div className="kpi-sub">MAPE &gt; 15% (Data Quality Warning)</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Model Stack</div>
          <div className="kpi-value" style={{ fontSize: '1rem' }}>Prophet</div>
          <div className="kpi-sub">+ ARIMA (1,1,0) Ensemble</div>
        </div>
      </div>

      {/* MAPE Bar Chart — Top 20 */}
      <div className="section-card">
        <div className="section-title">MAPE Distribution — Top 20 Highest Error Departments</div>
        <div style={{ height: 300 }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={top20} margin={{ top: 5, right: 20, left: 0, bottom: 80 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e4e7ec" />
              <XAxis dataKey="department" tick={{ fontSize: 9, fill: '#98a2b3' }} angle={-40} textAnchor="end" interval={0} />
              <YAxis tick={{ fontSize: 10, fill: '#98a2b3' }} tickFormatter={v => `${v}%`} />
              <Tooltip formatter={(v, n) => [`${typeof v === 'number' ? v.toFixed(2) : v}%`, 'MAPE']} />
              <Bar dataKey="mape" name="MAPE %" radius={[3, 3, 0, 0]}>
                {top20.map((d, i) => <Cell key={i} fill={mapeColor(d.mape)} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="chart-legend-note" style={{ marginTop: '0.5rem' }}>
          <span style={{ color: '#b91c1c' }}>■ MAPE &gt;30%</span>&nbsp;&nbsp;
          <span style={{ color: '#b45309' }}>■ 15–30%</span>&nbsp;&nbsp;
          <span style={{ color: '#047857' }}>■ &lt;15% (acceptable)</span>
        </div>
      </div>

      {/* Detailed table */}
      <div className="section-card">
        <div style={{ display: 'flex', gap: '1rem', alignItems: 'center', marginBottom: '1rem', flexWrap: 'wrap' }}>
          <div className="section-title" style={{ marginBottom: 0 }}>Department Model Metrics</div>
          <select className="dept-select" style={{ maxWidth: 200 }} value={sortBy} onChange={e => setSortBy(e.target.value)}>
            <option value="mape">Sort by MAPE</option>
            <option value="risk">Sort by Risk Score</option>
            <option value="name">Sort by Name</option>
          </select>
          <select className="dept-select" style={{ maxWidth: 160 }} value={filter} onChange={e => setFilter(e.target.value)}>
            <option value="all">All Risk Levels</option>
            <option value="High">High Only</option>
            <option value="Medium">Medium Only</option>
            <option value="Low">Low Only</option>
          </select>
          <span className="muted-text" style={{ fontSize: '0.8rem' }}>{sorted.length} departments</span>
        </div>

        <div style={{ overflowX: 'auto' }}>
          <table className="anom-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Department</th>
                <th>MAPE</th>
                <th>Risk Score</th>
                <th>Risk Level</th>
                <th>Anomalies</th>
                <th>10-Yr Growth</th>
                <th>Data Points</th>
                <th>MAPE Status</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((d, i) => (
                <tr key={i}>
                  <td className="muted-text">{i+1}</td>
                  <td><strong>{d.department}</strong></td>
                  <td style={{ color: mapeColor(d.mape), fontWeight: 600 }}>
                    {d.mape > 999 ? '>999%' : `${d.mape.toFixed(2)}%`}
                  </td>
                  <td>{(d.risk_score * 100).toFixed(1)}</td>
                  <td><span className={`badge badge-${(d.risk_level || '').toLowerCase()}`}>{d.risk_level}</span></td>
                  <td>{d.anomaly_count}</td>
                  <td>{Math.abs(d.growth_pct) > 9999 ? 'N/A' : `${d.growth_pct > 0 ? '+' : ''}${d.growth_pct}%`}</td>
                  <td>{d.data_points}</td>
                  <td>
                    {d.mape > 15
                      ? <span className="anom-tag anom-neg">⚠ High Error</span>
                      : <span className="anom-tag anom-pos">✓ Good</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
