import React from 'react';

export default function RiskBadge({ level }) {
  const l = level?.toLowerCase();
  const cls = l === 'high' ? 'badge-high' : l === 'low' ? 'badge-low' : 'badge-medium';
  return <span className={`badge ${cls}`}>{level} Risk</span>;
}
