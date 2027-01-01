import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Send } from 'lucide-react';
import { Button, Card, Input } from '../components/common/UI';
import { extractApiError } from '../services/api';
import { authService } from '../services/auth.service';
export const SignupPage = () => {
    const navigate = useNavigate();
    const [fullName, setFullName] = useState('');
    const [email, setEmail] = useState('');
    const [password, setPassword] = useState('');
    const [confirm, setConfirm] = useState('');
    const [error, setError] = useState('');
    const [submitting, setSubmitting] = useState(false);
    const handleSubmit = async (e) => {
        e.preventDefault();
        setError('');
        setSubmitting(true);
        try {
            const r = await authService.signup({ full_name: fullName, email, password, confirm_password: confirm });
            const qs = new URLSearchParams({
                email: r.email || email.trim().toLowerCase(),
                status: r.delivery_status || (r.email_sent ? 'accepted' : 'failed_not_configured'),
                cooldown: String(r.cooldown_seconds || 60),
            });
            navigate(`/verify-email?${qs.toString()}`, { replace: true });
        }
        catch (err) {
            setError(extractApiError(err));
        }
        finally {
            setSubmitting(false);
        }
    };
    return (<div className="min-h-screen bg-white flex items-center justify-center p-4">
      <Card className="w-full max-w-[420px] p-6">
        <div className="flex items-center gap-2.5 mb-5">
          <div className="h-9 w-9 rounded-lg bg-navy-900 flex items-center justify-center">
            <Send className="h-4 w-4 text-white"/>
          </div>
          <div>
            <h1 className="text-base font-bold text-slate-900 leading-tight">HR Connect AI</h1>
            <p className="text-[11px] text-slate-500">Create your free outreach workspace</p>
          </div>
        </div>

        {error && <div className="mb-3 rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700">{error}</div>}

        <form onSubmit={handleSubmit} className="space-y-3">
          <Input id="name" label="Full Name" value={fullName} onChange={(e) => setFullName(e.target.value)} required placeholder="Your name"/>
          <Input id="email" label="Email Address" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="you@gmail.com"/>
          <Input id="pw" label="Password (min 8 chars)" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8}/>
          <Input id="cpw" label="Confirm Password" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required minLength={8}/>
          <Button type="submit" variant="primary" className="w-full" disabled={submitting}>
            {submitting ? 'Creating account…' : 'Create Free Account'}
          </Button>
        </form>

        <div className="mt-4 text-center text-[11.5px] text-slate-500">
          Already have an account? <Link to="/login" className="text-indigo-600 font-semibold hover:underline">Sign in</Link>
        </div>
      </Card>
    </div>);
};
