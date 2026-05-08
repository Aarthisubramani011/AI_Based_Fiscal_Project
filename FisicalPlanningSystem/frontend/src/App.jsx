import React, { useState } from 'react';
import Login from './pages/Login';
import MainApp from './pages/MainApp';

export default function App() {
  const [user, setUser] = useState(null);
  return user
    ? <MainApp user={user} onLogout={() => setUser(null)} />
    : <Login onLogin={setUser} />;
}
