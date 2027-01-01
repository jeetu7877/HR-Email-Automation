import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Button, Card, Input } from '../components/common/UI';
import { extractApiError } from '../services/api';
import { authService } from '../services/auth.service';

export const ForgotPasswordPage: React.FC = () => {
  const [email, setEmail] = useState('');
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr('');
    try {
      const r = await authService.forgotPassword(email);
      setMsg(r.message);
    } catch (e2) {
      setErr(extractApiError(e2));
    }
  };

  return (
    <div className="min-h-screen bg-white flex items-center justify-center p-4">
      <Card className="w-full max-w-[400px] p-6 space-y-3">
        <h1 className="text-lg font-bold text-slate-900">Reset Password</h1>
        <p className="text-xs text-slate-500">Enter your email and we will send a single-use reset link if an account exists.</p>
        {err && <div className="rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700">{err}</div>}
        {msg && <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-3 py-2 text-xs text-emerald-700">{msg}</div>}
        <form onSubmit={submit} className="space-y-3">
          <Input label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <Button type="submit" variant="primary" className="w-full">Send Reset Link</Button>
        </form>
        <Link to="/login" className="block text-center text-xs text-indigo-600 hover:underline">Back to Sign In</Link>
      </Card>
    </div>
  );
};

export const ResetPasswordPage: React.FC = () => {
  const [params] = useSearchParams();
  const [pw, setPw] = useState('');
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr('');
    try {
      const r = await authService.resetPassword(params.get('token') || '', pw);
      setMsg(r.message);
    } catch (e2) {
      setErr(extractApiError(e2));
    }
  };

  return (
    <div className="min-h-screen bg-white flex items-center justify-center p-4">
      <Card className="w-full max-w-[400px] p-6 space-y-3">
        <h1 className="text-lg font-bold text-slate-900">Set New Password</h1>
        {err && <div className="rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700">{err}</div>}
        {msg && <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-3 py-2 text-xs text-emerald-700">{msg}</div>}
        <form onSubmit={submit} className="space-y-3">
          <Input label="New Password (min 8 chars)" type="password" minLength={8} value={pw} onChange={(e) => setPw(e.target.value)} required />
          <Button type="submit" variant="primary" className="w-full">Update Password</Button>
        </form>
        <Link to="/login" className="block text-center text-xs text-indigo-600 hover:underline">Go to Sign In</Link>
      </Card>
    </div>
  );
};

export const VerifyEmailPage: React.FC = () => {
  const [params] = useSearchParams();
  const [status, setStatus] = useState<'loading' | 'ok' | 'error'>('loading');
  const [msg, setMsg] = useState('Verifying your email…');

  useEffect(() => {
    const token = params.get('token') || '';
    authService
      .verifyEmail(token)
      .then((r) => {
        setStatus('ok');
        setMsg(r.message);
      })
      .catch((e) => {
        setStatus('error');
        setMsg(extractApiError(e));
      });
  }, [params]);

  return (
    <div className="min-h-screen bg-white flex items-center justify-center p-4">
      <Card className="w-full max-w-[400px] p-6 text-center space-y-3">
        <h1 className="text-lg font-bold text-slate-900">Email Verification</h1>
        <div className={`rounded-lg border px-3 py-2.5 text-xs ${status === 'ok' ? 'bg-emerald-50 border-emerald-200 text-emerald-700' : status === 'error' ? 'bg-red-50 border-red-200 text-red-700' : 'bg-slate-50 border-slate-200 text-slate-600'}`}>
          {msg}
        </div>
        <Link to="/login" className="inline-flex h-9 px-4 items-center justify-center rounded-lg bg-indigo-600 text-white text-xs font-semibold">
          Go to Sign In
        </Link>
      </Card>
    </div>
  );
};
