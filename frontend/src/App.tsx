import React, { Suspense, lazy } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';
import { AppLayout } from './layouts/AppLayout';
import { LoginPage } from './pages/Login';
import { SignupPage } from './pages/Signup';
import { ForgotPasswordPage, ResetPasswordPage, VerifyEmailPage } from './pages/AuthExtras';
import { SkeletonRows } from './components/common/UI';

const DashboardPage = lazy(() => import('./pages/Dashboard').then((m) => ({ default: m.DashboardPage })));
const ContactsPage = lazy(() => import('./pages/Contacts').then((m) => ({ default: m.ContactsPage })));
const ResumesPage = lazy(() => import('./pages/Resumes').then((m) => ({ default: m.ResumesPage })));
const GeneratorPage = lazy(() => import('./pages/Generator').then((m) => ({ default: m.GeneratorPage })));
const ComposerPage = lazy(() => import('./pages/Composer').then((m) => ({ default: m.ComposerPage })));
const ApprovalsPage = lazy(() => import('./pages/Approvals').then((m) => ({ default: m.ApprovalsPage })));
const CampaignsPage = lazy(() => import('./pages/Campaigns').then((m) => ({ default: m.CampaignsPage })));
const SentEmailsPage = lazy(() => import('./pages/SentEmails').then((m) => ({ default: m.SentEmailsPage })));
const RepliesPage = lazy(() => import('./pages/Replies').then((m) => ({ default: m.RepliesPage })));
const FollowUpDraftsPage = lazy(() => import('./pages/FollowUpDrafts').then((m) => ({ default: m.FollowUpDraftsPage })));
const TemplatesPage = lazy(() => import('./pages/Templates').then((m) => ({ default: m.TemplatesPage })));
const AnalyticsPage = lazy(() => import('./pages/Analytics').then((m) => ({ default: m.AnalyticsPage })));
const GmailPage = lazy(() => import('./pages/Gmail').then((m) => ({ default: m.GmailPage })));
const ProfilePage = lazy(() => import('./pages/Profile').then((m) => ({ default: m.ProfilePage })));
const SettingsPage = lazy(() => import('./pages/Settings').then((m) => ({ default: m.SettingsPage })));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 20_000, retry: 1, refetchOnWindowFocus: false },
  },
});

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { session, loading } = useAuth();
  if (loading) return <div className="p-8 max-w-4xl mx-auto"><SkeletonRows rows={6} /></div>;
  if (!session) return <Navigate to="/login" replace />;
  return <>{children}</>;
};

export const App: React.FC = () => (
  <QueryClientProvider client={queryClient}>
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <Suspense fallback={<div className="p-8 max-w-4xl mx-auto"><SkeletonRows rows={5} /></div>}>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/signup" element={<SignupPage />} />
              <Route path="/forgot-password" element={<ForgotPasswordPage />} />
              <Route path="/reset-password" element={<ResetPasswordPage />} />
              <Route path="/verify-email" element={<VerifyEmailPage />} />
              <Route path="/resend-verification" element={<VerifyEmailPage />} />

              <Route
                element={
                  <ProtectedRoute>
                    <AppLayout />
                  </ProtectedRoute>
                }
              >
                <Route path="/dashboard" element={<DashboardPage />} />
                <Route path="/contacts" element={<ContactsPage />} />
                <Route path="/resumes" element={<ResumesPage />} />
                <Route path="/generator" element={<GeneratorPage />} />
                <Route path="/composer" element={<ComposerPage />} />
                <Route path="/approvals" element={<ApprovalsPage />} />
                <Route path="/preview" element={<ApprovalsPage />} />
                <Route path="/campaigns" element={<CampaignsPage />} />
                <Route path="/send-center" element={<CampaignsPage />} />
                <Route path="/sent-emails" element={<SentEmailsPage />} />
                <Route path="/replies" element={<RepliesPage />} />
                <Route path="/follow-ups" element={<FollowUpDraftsPage />} />
                <Route path="/templates" element={<TemplatesPage />} />
                <Route path="/analytics" element={<AnalyticsPage />} />
                <Route path="/settings" element={<SettingsPage />} />
                <Route path="/gmail" element={<GmailPage />} />
                <Route path="/profile" element={<ProfilePage />} />
                <Route path="/" element={<Navigate to="/dashboard" replace />} />
              </Route>

              <Route path="*" element={<Navigate to="/dashboard" replace />} />
            </Routes>
          </Suspense>
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  </QueryClientProvider>
);

export default App;
