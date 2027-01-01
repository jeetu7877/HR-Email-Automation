import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle2, Loader2, MailCheck, XCircle } from 'lucide-react';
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
  const token = params.get('token') || '';
  const initialStatus = params.get('status') || '';
  const [email, setEmail] = useState(params.get('email') || '');
  const [otp, setOtp] = useState('');
  const [status, setStatus] = useState<'idle' | 'loading' | 'ok' | 'error'>(token ? 'loading' : 'idle');
  const [msg, setMsg] = useState(() => {
    if (token) return 'Verifying your email link…';
    if (initialStatus === 'failed_not_configured') {
      return 'Account created, but no transactional email provider is configured on this server (set BREVO_API_KEY and SMTP_FROM_EMAIL).';
    }
    if (initialStatus.startsWith('failed')) {
      return 'Account created, but the email provider rejected the verification email. Please check provider settings or try resending.';
    }
    if (initialStatus.startsWith('accepted')) {
      return 'Verification email accepted by our mail provider. Check your inbox and spam folder for the 6-digit code (expires in 15 min) or link.';
    }
    return '';
  });
  const [deliveryWarn, setDeliveryWarn] = useState(initialStatus.startsWith('failed'));
  const [cooldown, setCooldown] = useState(() => {
    const raw = Number(params.get('cooldown') || '0');
    return initialStatus.startsWith('accepted') && raw > 0 ? raw : 0;
  });
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!token) return;
    authService
      .verifyEmail(token)
      .then((r) => {
        setStatus('ok');
        setDeliveryWarn(false);
        setMsg(r.message);
      })
      .catch((e) => {
        setStatus('error');
        setMsg(extractApiError(e));
      });
  }, [token]);

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = window.setTimeout(() => setCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => window.clearTimeout(t);
  }, [cooldown]);

  const submitOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setDeliveryWarn(false);
    try {
      const r = await authService.verifyOtp(email, otp);
      setStatus('ok');
      setMsg(r.message);
    } catch (err) {
      setStatus('error');
      setMsg(extractApiError(err));
    } finally {
      setSubmitting(false);
    }
  };

  const handleResend = async () => {
    if (!email.trim() || cooldown > 0) return;
    setSubmitting(true);
    try {
      const r = await authService.resendVerification(email);
      setDeliveryWarn(r.email_sent === false);
      setStatus(r.email_sent === false ? 'error' : 'idle');
      setMsg(r.message);
      setCooldown(r.cooldown_seconds || 60);
    } catch (err) {
      setStatus('error');
      setMsg(extractApiError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-white flex items-center justify-center p-4">
      <Card className="w-full max-w-[420px] p-6 space-y-4">
        <div className="text-center flex flex-col items-center gap-2">
          {status === 'loading' ? (
            <Loader2 className="h-9 w-9 text-indigo-600 animate-spin" />
          ) : status === 'ok' ? (
            <CheckCircle2 className="h-9 w-9 text-emerald-600" />
          ) : status === 'error' ? (
            <XCircle className="h-9 w-9 text-red-600" />
          ) : (
            <MailCheck className="h-9 w-9 text-indigo-600" />
          )}
          <h1 className="text-lg font-bold text-slate-900">
            {status === 'loading'
              ? 'Verifying Email…'
              : status === 'ok'
                ? 'Email Verified Successfully!'
                : status === 'error' && token
                  ? 'Invalid or Expired Link'
                  : status === 'error' && deliveryWarn
                    ? 'Verification Email Not Sent'
                    : 'Verify Your Email'}
          </h1>
          {!token && status !== 'ok' && (
            <p className="text-xs text-slate-500">
              {email ? <>Click the <strong>Verify Email Address</strong> link sent to <strong className="text-slate-800">{email}</strong> or enter the 6-digit code below.</> : 'Click the verification link in your email or enter your 6-digit code below.'}
            </p>
          )}
        </div>

        {msg && (
          <div
            className={`rounded-lg border px-3 py-2.5 text-xs leading-relaxed ${
              status === 'ok'
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                : status === 'error' || deliveryWarn
                  ? 'bg-red-50 border-red-200 text-red-800'
                  : 'bg-indigo-50 border-indigo-200 text-indigo-900'
            }`}
          >
            {msg}
          </div>
        )}

        {status === 'loading' && (
          <p className="text-center text-xs text-slate-500">Please wait while we confirm your verification link…</p>
        )}

        {status === 'error' && token && (
          <div className="space-y-3">
            <Input label="Resend Verification Link To" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@gmail.com" />
            <Button type="button" variant="primary" className="w-full" disabled={submitting || !email.trim() || cooldown > 0} onClick={handleResend}>
              {cooldown > 0 ? `Resend Verification Email (${cooldown}s)` : 'Resend Verification Email'}
            </Button>
          </div>
        )}

        {status !== 'ok' && status !== 'loading' && !token && (
          <form onSubmit={submitOtp} className="space-y-3">
            <Input label="Registered Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="you@gmail.com" />
            <Input
              label="6-Digit Verification Code"
              inputMode="numeric"
              maxLength={6}
              value={otp}
              onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
              placeholder="123456"
              className="text-center text-lg font-bold tracking-[0.35em]"
              required
            />
            <Button type="submit" variant="primary" className="w-full" disabled={submitting || otp.length !== 6}>
              {submitting ? 'Verifying…' : 'Verify Email'}
            </Button>
            <Button type="button" variant="default" className="w-full" disabled={submitting || !email.trim() || cooldown > 0} onClick={handleResend}>
              {cooldown > 0 ? `Resend Verification Email (${cooldown}s)` : 'Resend Verification Email'}
            </Button>
          </form>
        )}

        <div className="text-center pt-1">
          <Link to="/login">
            <Button type="button" variant={status === 'ok' ? 'primary' : 'default'} className="w-full">
              Go to Login
            </Button>
          </Link>
        </div>
      </Card>
    </div>
  );
};
