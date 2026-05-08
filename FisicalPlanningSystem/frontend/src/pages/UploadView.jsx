import React, { useRef, useState } from 'react';
import { useUpload } from '../hooks/useAnalysis';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell } from 'recharts';

const riskColor = (level) =>
  level === 'High' ? '#b91c1c' : level === 'Medium' ? '#b45309' : '#047857';

export default function UploadView() {
  const { result, loading, error, upload } = useUpload();
  const [dragging, setDragging] = useState(false);
  const fileRef = useRef(null);

  const handleFile = (f) => { if (f) upload(f); };
  const onDrop = (e) => { e.preventDefault(); setDragging(false); handleFile(e.dataTransfer.files[0]); };
  const onDragOver = (e) => { e.preventDefault(); setDragging(true); };
  const onDragLeave = () => setDragging(false);

  return (
    <div className="upload-view">
      <div className="upload-header">
        <h1>Upload Fiscal Dataset</h1>
        <p>Upload an Excel file with the same schema (year | department | actual_spending | total_budget | GDP_share) to receive AI predictions instantly.</p>
      </div>

      {/* Drop Zone */}
      <div
        className={`drop-zone ${dragging ? 'dragging' : ''} ${loading ? 'loading-state' : ''}`}
        onDrop={onDrop} onDragOver={onDragOver} onDragLeave={onDragLeave}
        onClick={() => !loading && fileRef.current?.click()}
      >
        <input ref={fileRef} type="file" accept=".xlsx,.xls" style={{ display: 'none' }}
          onChange={e => handleFile(e.target.files[0])} />
        {loading
          ? <><div className="loader" /><p>Running AI forecasting pipeline…</p></>
          : <>
              <div className="dz-icon">📂</div>
              <p><strong>Drop your Excel file here</strong> or click to browse</p>
              <p className="muted-text">.xlsx or .xls — same column schema as initial_dataset</p>
            </>
        }
      </div>

      {error && <div className="warning-bar">Upload error: {error}</div>}

      {/* Results */}
      {result && (
        <div className="fadein upload-results">
          <div className="upload-results-header">
            <h2>Analysis Complete: <span>{result.filename}</span></h2>
            <p>{result.departments_found} departments analysed</p>
          </div>

          {/* Summary Chart */}
          <div className="section-card">
            <div className="section-title">Risk Score by Department</div>
            <div style={{ height: 280 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={result.results} margin={{ top: 5, right: 20, left: 0, bottom: 80 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e4e7ec" />
                  <XAxis dataKey="department" tick={{ fontSize: 9, fill: '#98a2b3' }} angle={-45} textAnchor="end" interval={0} />
                  <YAxis tick={{ fontSize: 10, fill: '#98a2b3' }} domain={[0, 1]} tickFormatter={v => `${(v*100).toFixed(0)}`} />
                  <Tooltip formatter={(v) => `${(v*100).toFixed(1)}`} labelStyle={{ fontWeight: 600 }} />
                  <Bar dataKey="risk_score" name="Risk Score" radius={[3, 3, 0, 0]}>
                    {result.results.map((d, i) => <Cell key={i} fill={riskColor(d.risk_level)} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Table */}
          <div className="section-card">
            <div className="section-title">Department Forecast Summary</div>
            <table className="anom-table">
              <thead>
                <tr>
                  <th>Department</th>
                  <th>Risk Level</th>
                  <th>Risk Score</th>
                  <th>MAPE</th>
                  <th>Growth</th>
                  <th>Anomalies</th>
                  <th>FY Forecast (last yr)</th>
                  <th>Directive</th>
                </tr>
              </thead>
              <tbody>
                {result.results.map((d, i) => (
                  <tr key={i}>
                    <td><strong>{d.department}</strong></td>
                    <td><span className={`badge badge-${d.risk_level.toLowerCase()}`}>{d.risk_level}</span></td>
                    <td>{(d.risk_score * 100).toFixed(1)}</td>
                    <td>{d.mape > 999 ? '>999%' : `${d.mape.toFixed(1)}%`}</td>
                    <td>{d.growth_pct > 0 ? '+' : ''}{d.growth_pct}%</td>
                    <td>{d.anomaly_count}</td>
                    <td>₹{d.forecast.length ? d.forecast[d.forecast.length-1].yhat.toFixed(1) : '—'}</td>
                    <td><span className="strategy-rec" style={{ marginBottom: 0 }}>{d.recommendation}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
