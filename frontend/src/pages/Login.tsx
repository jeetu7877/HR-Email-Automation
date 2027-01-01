import React, { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Send } from 'lucide-react';
import { Button, Card, Input } from '../components/common/UI';
import { useAuth } from '../context/AuthContext';
import { extractApiError } from '../services/api';
import { authService } from '../services/auth.service';

export const LoginPage: React.FC = () => {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { setSessionData, session } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(params.get('error') || '');
  const [submitting, setSubmitting] = useState(false);

  React.useEffect(() => {
    if (session) navigate('/dashboard', { replace: true });
  }, [session, navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const res = await authService.login(email, password);
      setSessionData(res.session);
      navigate('/dashboard');
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-white flex items-center justify-center p-4">
      <Card className="w-full max-w-[400px] p-6">
        <div className="flex items-center gap-2.5 mb-5">
          <div className="h-9 w-9 rounded-lg bg-navy-900 flex items-center justify-center">
            <Send className="h-4 w-4 text-white" />
          </div>
          <div>
            <h1 className="text-base font-bold text-slate-900 leading-tight">HR Connect AI</h1>
            <p className="text-[11px] text-slate-500">HR Outreach &amp; Email Automation</p>
          </div>
        </div>

        <h2 className="text-lg font-bold text-slate-900 mb-1">Sign in to your workspace</h2>
        <p className="text-xs text-slate-500 mb-4">Your contacts, Gmail tokens, and replies remain strictly private.</p>

        {error && (
          <div className="mb-3 rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700 space-y-1">
            <div>{error}</div>
            {error.toLowerCase().includes('verify your email') && (
              <Link
                to={`/verify-email?email=${encodeURIComponent(email.trim().toLowerCase())}`}
                className="inline-block font-semibold text-indigo-700 underline"
              >
                Verify email or resend verification link &rarr;
              </Link>
            )}
          </div>
        )}
        {params.get('msg') && <div className="mb-3 rounded-lg bg-emerald-50 border border-emerald-200 px-3 py-2 text-xs text-emerald-700">{params.get('msg')}</div>}

        <form onSubmit={handleSubmit} className="space-y-3">
          <Input id="email" label="Email Address" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="you@gmail.com" />
          <Input id="password" label="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required placeholder="••••••••" />
          <Button type="submit" variant="primary" className="w-full" disabled={submitting}>
            {submitting ? 'Signing in…' : 'Sign In'}
          </Button>
        </form>

        <div className="flex items-center gap-3 my-4 text-[11px] text-slate-400">
          <div className="h-px flex-1 bg-slate-200" />
          OR
          <div className="h-px flex-1 bg-slate-200" />
        </div>

        <a href="/auth/google/login" className="w-full h-9 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-800 inline-flex items-center justify-center gap-2">
          Continue with Google
        </a>

        <div className="mt-4 flex items-center justify-between text-[11.5px] text-slate-500">
          <Link to="/forgot-password" className="text-indigo-600 hover:underline">Forgot password?</Link>
          <Link to="/signup" className="text-indigo-600 font-semibold hover:underline">Create account</Link>
        </div>
      </Card>
    </div>
  );
};
