import React, { useState } from 'react';

export default function Sidebar({ departments, loading, selected, onSelect }) {
  const [query, setQuery] = useState('');

  const filtered = departments.filter(d =>
    d.department.toLowerCase().includes(query.toLowerCase())
  );

  const dotClass = (level) => {
    if (level === 'High')   return 'sidebar-risk-dot dot-high';
    if (level === 'Medium') return 'sidebar-risk-dot dot-medium';
    return 'sidebar-risk-dot dot-low';
  };

  return (
    <aside className="sidebar">
      <div className="sidebar-search">
        <input
          className="search-input"
          type="text"
          placeholder="Search departments…"
          value={query}
          onChange={e => setQuery(e.target.value)}
        />
      </div>

      <div className="sidebar-list">
        {loading && (
          <div style={{ padding: '1.5rem', textAlign: 'center' }}>
            <div className="loader" style={{ margin: '0 auto' }} />
          </div>
        )}
        {filtered.map(d => (
          <button
            key={d.department}
            className={`sidebar-item ${selected === d.department ? 'active' : ''}`}
            onClick={() => onSelect(d.department)}
          >
            <span className="sidebar-dept-name">{d.department}</span>
            <span className={dotClass(d.risk_level)} title={`${d.risk_level} Risk`} />
          </button>
        ))}
        {!loading && filtered.length === 0 && (
          <div style={{ padding: '1rem', fontSize: '0.8rem', color: 'var(--text-muted)', textAlign: 'center' }}>
            No departments found
          </div>
        )}
      </div>
    </aside>
  );
}
