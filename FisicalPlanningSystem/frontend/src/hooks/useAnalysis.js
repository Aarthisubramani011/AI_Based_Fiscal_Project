import { useState, useEffect, useCallback } from 'react';

const BASE = 'http://localhost:8000/api';

export function useOverview() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  useEffect(() => {
    fetch(`${BASE}/overview`).then(r => r.json())
      .then(d => { setData(d); setLoading(false); })
      .catch(e => { setError(e.message); setLoading(false); });
  }, []);
  return { data, loading, error };
}

export function useDepartmentList() {
  const [departments, setDepartments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  useEffect(() => {
    fetch(`${BASE}/departments`).then(r => r.json())
      .then(d => { setDepartments(d.departments || []); setLoading(false); })
      .catch(e => { setError(e.message); setLoading(false); });
  }, []);
  return { departments, loading, error };
}

export function useDepartmentDetail(deptName) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  useEffect(() => {
    if (!deptName) { setData(null); return; }
    setLoading(true); setData(null); setError(null);
    fetch(`${BASE}/department/${encodeURIComponent(deptName)}`).then(r => r.json())
      .then(d => { setData(d); setLoading(false); })
      .catch(e => { setError(e.message); setLoading(false); });
  }, [deptName]);
  return { data, loading, error };
}

export function useAdminPerformance() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  useEffect(() => {
    fetch(`${BASE}/admin/performance`).then(r => r.json())
      .then(d => { setData(d); setLoading(false); })
      .catch(e => { setError(e.message); setLoading(false); });
  }, []);
  return { data, loading, error };
}

export function useUpload() {
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const upload = useCallback(async (file) => {
    setLoading(true); setResult(null); setError(null);
    const form = new FormData();
    form.append('file', file);
    try {
      const res = await fetch(`${BASE}/upload`, { method: 'POST', body: form });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || 'Upload failed');
      setResult(json);
    } catch (e) { setError(e.message); }
    finally { setLoading(false); }
  }, []);
  return { result, loading, error, upload };
}
