import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Badge, Button, Card, Input, PageHeader, Textarea } from '../components/common/UI';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { extractApiError } from '../services/api';
import { analyticsService } from '../services/outreach.service';
export const ProfilePage = () => {
    const { session, refresh } = useAuth();
    const toast = useToast();
    const [saving, setSaving] = useState(false);
    const [profile, setProfile] = useState({
        full_name: '',
        phone: '',
        institution: '',
        degree: '',
        branch: '',
        graduation_year: '',
        cgpa: '',
        skills: '',
        projects: '',
        linkedin_url: '',
        github_url: '',
        leetcode_url: '',
        signature: '',
    });
    useEffect(() => {
        if (session) {
            setProfile((prev) => ({ ...prev, ...session.profile }));
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [session?.user.id]);
    const initials = (profile.full_name || session?.user.email || 'U')
        .split(/\s+/)
        .filter(Boolean)
        .slice(0, 2)
        .map((p) => p[0]?.toUpperCase() || '')
        .join('');
    return (<div className="space-y-4">
      <PageHeader title="Profile" subtitle="Your sender details, academic background, links, skills, and email signature used for personalized outreach." actions={<div className="flex items-center gap-2">
            <Link to="/gmail">
              <Button size="sm">Gmail Integration</Button>
            </Link>
            <Link to="/settings">
              <Button size="sm">Account Settings</Button>
            </Link>
          </div>}/>

      {/* Profile Summary Header Card */}
      <Card className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3.5 min-w-0">
          <div className="h-12 w-12 rounded-xl flex items-center justify-center text-white text-base font-extrabold shrink-0" style={{ background: 'linear-gradient(135deg, #003B3B 0%, #079B91 45%, #5638F5 100%)' }}>
            {initials || 'U'}
          </div>
          <div className="min-w-0">
            <div className="text-base font-bold text-slate-900 truncate">
              {profile.full_name || 'Set your full name'}
            </div>
            <div className="text-xs text-slate-500 break-all">{session?.user.email}</div>
          </div>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <Badge tone="indigo">{session?.plan.name || 'Free'}</Badge>
          <Badge tone={session?.gmail.connected ? 'green' : 'amber'}>
            {session?.gmail.connected ? 'Gmail Connected' : 'Gmail Not Connected'}
          </Badge>
        </div>
      </Card>

      <form className="space-y-4" onSubmit={async (e) => {
            e.preventDefault();
            setSaving(true);
            try {
                await analyticsService.saveProfile(profile);
                await refresh();
                toast.show('Profile saved', 'success');
            }
            catch (err) {
                toast.show(extractApiError(err), 'error');
            }
            finally {
                setSaving(false);
            }
        }}>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card className="space-y-3">
            <h2 className="text-sm font-bold text-slate-900">Personal &amp; Academic Details</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <Input label="Full Name" value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })}/>
              <Input label="Phone" value={profile.phone} onChange={(e) => setProfile({ ...profile, phone: e.target.value })}/>
              <Input label="Institution" value={profile.institution} onChange={(e) => setProfile({ ...profile, institution: e.target.value })}/>
              <Input label="Degree" value={profile.degree} onChange={(e) => setProfile({ ...profile, degree: e.target.value })}/>
              <Input label="Branch" value={profile.branch} onChange={(e) => setProfile({ ...profile, branch: e.target.value })}/>
              <div className="grid grid-cols-2 gap-2.5">
                <Input label="Grad Year" value={profile.graduation_year} onChange={(e) => setProfile({ ...profile, graduation_year: e.target.value })}/>
                <Input label="CGPA" value={profile.cgpa} onChange={(e) => setProfile({ ...profile, cgpa: e.target.value })}/>
              </div>
            </div>
          </Card>

          <Card className="space-y-3">
            <h2 className="text-sm font-bold text-slate-900">Public Profiles &amp; Links</h2>
            <div className="space-y-3">
              <Input label="LinkedIn URL" value={profile.linkedin_url} onChange={(e) => setProfile({ ...profile, linkedin_url: e.target.value })} placeholder="https://linkedin.com/in/..."/>
              <Input label="GitHub URL" value={profile.github_url} onChange={(e) => setProfile({ ...profile, github_url: e.target.value })} placeholder="https://github.com/..."/>
              <Input label="LeetCode URL" value={profile.leetcode_url} onChange={(e) => setProfile({ ...profile, leetcode_url: e.target.value })} placeholder="https://leetcode.com/..."/>
            </div>
          </Card>
        </div>

        <Card className="space-y-3">
          <h2 className="text-sm font-bold text-slate-900">Skills, Projects &amp; Email Signature</h2>
          <Textarea label="Key Skills" rows={2} value={profile.skills} onChange={(e) => setProfile({ ...profile, skills: e.target.value })}/>
          <Textarea label="Projects" rows={3} value={profile.projects} onChange={(e) => setProfile({ ...profile, projects: e.target.value })}/>
          <Textarea label="Email Signature" rows={3} value={profile.signature} onChange={(e) => setProfile({ ...profile, signature: e.target.value })}/>
          <div className="pt-1">
            <Button type="submit" size="md" variant="primary" disabled={saving}>
              {saving ? 'Saving…' : 'Save Profile'}
            </Button>
          </div>
        </Card>
      </form>
    </div>);
};
