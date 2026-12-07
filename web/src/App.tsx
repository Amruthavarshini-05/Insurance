import { useEffect, useState } from 'react';
import { auth, type Session } from './api';
import { AdminPage } from './pages/AdminPage';
import { AuthPage } from './pages/AuthPage';
import { CustomerPage } from './pages/CustomerPage';

export default function App() {
  const [session, setSession] = useState<Session | null>(auth.get());

  useEffect(() => auth.onUnauthorized(() => setSession(null)), []);

  if (!session) return <AuthPage onSignedIn={setSession} />;

  const signOut = () => {
    auth.set(null);
    setSession(null);
  };

  return (
    <div className="shell">
      <header className="topbar">
        <span className="brand">Acme Insurance</span>
        <span className="who">
          <span>{session.email}</span>
          <span className="role-tag">{session.role.toLowerCase()}</span>
          <button className="secondary" onClick={signOut}>Sign out</button>
        </span>
      </header>
      <main>{session.role === 'CUSTOMER' ? <CustomerPage session={session} /> : <AdminPage session={session} />}</main>
    </div>
  );
}
