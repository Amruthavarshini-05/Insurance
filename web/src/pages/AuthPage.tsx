import { useState, type FormEvent } from 'react';
import { api, auth, type Session } from '../api';
import { ErrorText } from '../components/Panel';
import { useAction } from '../hooks';

interface TokenResponse {
  access_token: string;
  role: Session['role'];
  user_id: string;
}

export function AuthPage({ onSignedIn }: { onSignedIn: (s: Session) => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const { error, busy, run } = useAction();

  async function submit(e: FormEvent) {
    e.preventDefault();
    await run(async () => {
      if (mode === 'register') {
        await api.post('/auth/register', { email, password, full_name: fullName });
      }
      const t = await api.post<TokenResponse>('/auth/login', { email, password });
      const session: Session = { token: t.access_token, role: t.role, userId: t.user_id, email };
      auth.set(session);
      onSignedIn(session);
    });
  }

  return (
    <div className="auth">
      <div className="auth-card">
        <p className="brand">Acme Insurance</p>
        <h1>{mode === 'login' ? 'Sign in' : 'Create your account'}</h1>
        <form onSubmit={submit} className="stack">
          {mode === 'register' && (
            <label>
              Full name
              <input value={fullName} onChange={(e) => setFullName(e.target.value)} required minLength={2} />
            </label>
          )}
          <label>
            Email
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="username" />
          </label>
          <label>
            Password
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={mode === 'register' ? 10 : 1}
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            />
          </label>
          {mode === 'register' && <p className="hint">At least 10 characters with a letter and a digit.</p>}
          <ErrorText error={error} />
          <button disabled={busy}>{mode === 'login' ? 'Sign in' : 'Register'}</button>
        </form>
        <button className="link" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>
          {mode === 'login' ? 'New customer? Create an account' : 'Already registered? Sign in'}
        </button>
      </div>
    </div>
  );
}
