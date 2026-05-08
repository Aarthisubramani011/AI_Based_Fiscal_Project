import React, { useState } from 'react';
import Dashboard from './Dashboard';
import UploadView from './UploadView';
import AdminPanel from './AdminPanel';
import ChatbotWidget from '../components/ChatbotWidget';

export default function MainApp({ user, onLogout }) {
  const [view, setView] = useState('dashboard');

  const navItems = [
    { id: 'dashboard', label: '📊 Dashboard', roles: ['user', 'admin'] },
    { id: 'upload', label: '📁 Upload Data', roles: ['user', 'admin'] },
    { id: 'admin', label: '⚙ Model Admin', roles: ['admin'] },
  ].filter(n => n.roles.includes(user.role));

  return (
    <div className="app-shell">
      {/* Top Bar */}
      <header className="topbar">
        <div className="logo">
          <div className="logo-mark">FF</div>
          <span className="logo-text">FinFis</span>
        </div>

        <nav className="topbar-nav">
          {navItems.map(n => (
            <button
              key={n.id}
              className={`topbar-nav-item ${view === n.id ? 'active' : ''}`}
              onClick={() => setView(n.id)}
            >
              {n.label}
            </button>
          ))}
        </nav>

        <div className="topbar-right">
          <span className="topbar-badge">{user.role === 'admin' ? '⚙ Admin' : '👤 User'}</span>
          <span className="topbar-user">{user.name}</span>
          <button className="logout-btn" onClick={onLogout}>Sign out</button>
        </div>
      </header>

      {/* View */}
      <div className="view-content">
        {view === 'dashboard' && <Dashboard />}
        {view === 'upload' && <UploadView />}
        {view === 'admin' && <AdminPanel />}
      </div>

      <ChatbotWidget />
    </div>
  );
}
