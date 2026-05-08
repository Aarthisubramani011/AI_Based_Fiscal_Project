import React, { useState } from 'react';

const USERS = {
  user123: { password: '123', role: 'user', name: 'Executive User' },
  admin123: { password: 'admin', role: 'admin', name: 'System Admin' },
};

export default function Login({ onLogin }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = (e) => {
    e.preventDefault();
    setLoading(true); setError('');
    const u = USERS[username];
    if (u && u.password === password) {
      setTimeout(() => onLogin({ username, ...u }), 600);
    } else {
      setTimeout(() => { setError('Invalid credentials. Try user123/123 or admin123/admin'); setLoading(false); }, 600);
    }
  };

  return (
    <div className="login-shell">
      <div className="login-card">
        <div className="login-header">
          <div className="logo-mark lg">FF</div>
          <h1 className="login-title">FinFis</h1>
          <p className="login-sub">Fiscal Intelligence Engine</p>
        </div>
        <form className="login-form" onSubmit={handleSubmit}>
          <div className="field-group">
            <label className="field-label">Username</label>
            <input
              className="field-input"
              type="text"
              value={username}
              onChange={e => setUsername(e.target.value)}
              placeholder="user123 or admin123"
              autoFocus
              required
            />
          </div>
          <div className="field-group">
            <label className="field-label">Password</label>
            <input
              className="field-input"
              type="password"
              value={password}
              onChange={e => setPassword(e.target.value)}
              placeholder="••••••"
              required
            />
          </div>
          {error && <div className="login-error">{error}</div>}
          <button className="login-btn" type="submit" disabled={loading}>
            {loading ? <span className="btn-loader" /> : 'Sign In'}
          </button>
        </form>
        <div className="login-hint">
          <span><strong>User:</strong> user123 / 123</span>
          <span><strong>Admin:</strong> admin123 / admin</span>
        </div>
      </div>
    </div>
  );
}
