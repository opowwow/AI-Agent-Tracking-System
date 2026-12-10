import React, { useState } from 'react';
import { Shield, Lock, UserPlus, LogIn } from 'lucide-react';
import { api, ApiClientError } from '../api/client';
import { AuthUser } from '../types';
import { ThemeToggle } from './ThemeToggle';

interface AuthGateProps {
  onAuthenticated: (user: AuthUser) => void;
}

export const AuthGate: React.FC<AuthGateProps> = ({ onAuthenticated }) => {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isLogin = mode === 'login';

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    setSubmitting(true);

    try {
      const result = isLogin
        ? await api.login(username.trim(), password)
        : await api.register(username.trim(), password);
      setPassword('');
      onAuthenticated(result.user);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message);
      } else {
        setError('Authentication failed. Please try again.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-cyber-950 text-slate-100">
      <header className="bg-cyber-900/90 backdrop-blur-md border-b border-cyber-700 px-4 sm:px-6 py-3">
        <div className="max-w-7xl mx-auto flex items-center justify-between gap-3">
          <div className="flex items-center space-x-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-500 to-indigo-600 flex items-center justify-center shadow-lg shadow-cyan-500/20">
              <Shield className="w-5 h-5 text-cyber-950" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <span className="font-extrabold tracking-tight text-white text-xl">
                  AI Insight
                </span>
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-cyan-950 text-cyan-400 border border-cyan-800">
                  FINAL PROTOTYPE
                </span>
              </div>
              <p className="text-[11px] text-slate-400 font-mono">
                Understand your AI
              </p>
            </div>
          </div>

          <ThemeToggle />
        </div>
      </header>

      <main className="flex-1 flex items-center justify-center p-4 sm:p-6">
        <div className="w-full max-w-md cyber-card rounded-2xl p-6 sm:p-8">
          <div className="flex items-center gap-2 text-cyan-400 text-xs font-mono uppercase mb-2">
            <Lock className="w-4 h-4" />
            <span>Authenticated Access</span>
          </div>

          <h1 className="text-2xl font-extrabold text-white tracking-tight">
            {isLogin ? 'Sign in to Activity Dashboard' : 'Create an AI Insight account'}
          </h1>
          <p className="text-sm text-slate-400 mt-1 mb-6">
            {isLogin
              ? 'Sign in to inspect recorded AI sessions, timelines, and integrity checks.'
              : 'Register a local account stored in the AI Insight SQLite database.'}
          </p>

          <div
            className="grid grid-cols-2 gap-2 p-1 rounded-xl bg-cyber-850 border border-cyber-700 mb-6"
            role="tablist"
            aria-label="Authentication mode"
          >
            <button
              type="button"
              role="tab"
              aria-selected={isLogin}
              onClick={() => {
                setMode('login');
                setError(null);
              }}
              className={`py-2 px-3 rounded-lg text-sm font-semibold transition-colors flex items-center justify-center gap-1.5 ${
                isLogin
                  ? 'bg-cyan-700 text-white shadow'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <LogIn className="w-4 h-4" />
              <span>Sign In</span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={!isLogin}
              onClick={() => {
                setMode('register');
                setError(null);
              }}
              className={`py-2 px-3 rounded-lg text-sm font-semibold transition-colors flex items-center justify-center gap-1.5 ${
                !isLogin
                  ? 'bg-cyan-700 text-white shadow'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <UserPlus className="w-4 h-4" />
              <span>Create Account</span>
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="dashboard-username"
                className="block text-sm font-semibold text-slate-200 mb-1.5"
              >
                Username
              </label>
              <input
                id="dashboard-username"
                name="username"
                type="text"
                autoComplete="username"
                required
                minLength={3}
                maxLength={64}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Enter username or email"
                className="w-full px-3.5 py-2.5 rounded-lg bg-cyber-950 border border-cyber-700 text-slate-100 placeholder-slate-500 text-sm"
              />
            </div>

            <div>
              <label
                htmlFor="dashboard-password"
                className="block text-sm font-semibold text-slate-200 mb-1.5"
              >
                Password
              </label>
              <input
                id="dashboard-password"
                name="password"
                type="password"
                autoComplete={isLogin ? 'current-password' : 'new-password'}
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter password"
                className="w-full px-3.5 py-2.5 rounded-lg bg-cyber-950 border border-cyber-700 text-slate-100 placeholder-slate-500 text-sm"
              />
            </div>

            {error && (
              <div
                role="alert"
                className="rounded-lg border border-rose-800 bg-rose-950/40 px-3.5 py-2.5 text-sm text-rose-200"
              >
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 px-4 rounded-lg bg-cyan-700 hover:bg-cyan-600 disabled:opacity-50 text-white font-semibold text-sm transition-colors"
            >
              {submitting
                ? isLogin
                  ? 'Signing in...'
                  : 'Creating account...'
                : isLogin
                  ? 'Sign In'
                  : 'Create Account'}
            </button>
          </form>

          <div className="mt-6 pt-4 border-t border-cyber-800 text-xs text-slate-400">
            Default demo account:{' '}
            <code className="px-1.5 py-0.5 rounded bg-cyber-850 border border-cyber-700 text-cyan-400">
              admin
            </code>{' '}
            /{' '}
            <code className="px-1.5 py-0.5 rounded bg-cyber-850 border border-cyber-700 text-cyan-400">
              admin123
            </code>
          </div>
        </div>
      </main>
    </div>
  );
};
