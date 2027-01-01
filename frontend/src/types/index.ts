export interface UserSummary {
  id: string;
  email: string;
  role: string;
  is_verified: boolean;
  plan: string;
}

export interface UserProfile {
  full_name: string;
  phone: string;
  institution: string;
  degree: string;
  branch: string;
  graduation_year: string;
  cgpa: string;
  skills: string;
  projects: string;
  linkedin_url: string;
  github_url: string;
  leetcode_url: string;
  signature: string;
  avatar_url?: string;
}

export interface PlanSummary {
  code: string;
  name: string;
  max_contacts: number;
  daily_email_limit: number;
  max_resumes: number;
  max_templates: number;
  price_label: string;
}

export interface GmailStatus {
  connected: boolean;
  email: string;
  connected_at: string | null;
  has_send_scope: boolean;
  has_compose_scope: boolean;
  has_readonly_scope: boolean;
  sync_enabled: boolean;
  last_synced_at: string | null;
  last_sync_error: string;
}

export interface UserSettings {
  default_subject: string;
  daily_send_limit: number;
  batch_send_limit: number;
  send_delay_seconds: number;
  max_send_retries: number;
  notify_on_batch_complete: boolean;
  notify_on_failure: boolean;
  followup_enabled: boolean;
  followup_delay_days: number;
}

export interface SessionPayload {
  user: UserSummary;
  profile: UserProfile;
  plan: PlanSummary;
  usage: { contacts: number; resumes: number; emails_today: number };
  settings: UserSettings;
  gmail: GmailStatus;
  badges: {
    unread_replies: number;
    pending_approvals: number;
    followup_drafts: number;
    failed_sends: number;
  };
  features: {
    google_oauth_enabled: boolean;
    ai_enabled: boolean;
    sync_interval_minutes: number;
  };
  current_session_id: string;
}

export interface HRContact {
  id: string;
  company_name: string;
  hr_name: string;
  hr_email: string;
  designation: string;
  linkedin_url: string;
  company_website: string;
  company_domain: string;
  job_role: string;
  job_description: string;
  notes: string;
  resume_id: string | null;
  resume_filename: string | null;
  resume_size: number;
  status: string;
  already_sent: boolean;
  approved: boolean;
  last_contacted_at: string | null;
  last_error: string;
  created_at: string | null;
}

export interface ResumeItem {
  id: string;
  label: string;
  category: string;
  filename: string;
  file_size: number;
  is_default: boolean;
  uploaded_at: string | null;
  assigned_count: number;
}

export interface DraftRow {
  contact_id: string;
  company_name: string;
  hr_name: string;
  hr_email: string;
  job_role: string;
  company_website: string;
  subject: string;
  body_preview: string;
  has_draft: boolean;
  personalization_status: string;
  generation_source: string;
  approved: boolean;
  approved_at: string | null;
  already_sent: boolean;
  resume_id: string | null;
  resume_filename: string | null;
  resume_size: number;
  ready_to_approve: boolean;
}

export interface DraftDetail {
  contact: { id: string; company_name: string; hr_name: string; hr_email: string; job_role: string; status: string };
  subject: string;
  body: string;
  body_html: string;
  approved: boolean;
  resume: { id: string; filename: string; file_size: number } | null;
}

export interface SentEmailItem {
  id: string;
  company_name: string;
  recipient_email: string;
  sender_gmail: string;
  subject: string;
  body: string;
  resume_filename: string;
  status: string;
  gmail_message_id: string;
  error_message: string;
  attempts: number;
  sent_at: string | null;
}

export interface ReplyItem {
  id: string;
  company_name: string;
  hr_name: string;
  hr_email: string;
  subject: string;
  summary: string;
  reply_body?: string;
  original_subject?: string;
  original_body?: string;
  category: string;
  matched_by: string;
  is_read: boolean;
  gmail_thread_id: string;
  gmail_url: string;
  received_at: string | null;
}

export interface FollowUpItem {
  id: string;
  sent_history_id: string;
  company_name: string;
  hr_name: string;
  hr_email: string;
  job_role: string;
  cycle_number: number;
  original_sent_at: string | null;
  original_subject: string;
  days_without_reply: number;
  subject: string;
  body: string;
  gmail_draft_id: string;
  gmail_thread_id: string;
  gmail_open_url: string;
  generation_source: string;
  status: string;
  error_message: string;
  created_at: string | null;
}

export interface EmailTemplateItem {
  id: string;
  name: string;
  subject: string;
  body: string;
  is_default: boolean;
  created_at: string | null;
}

export interface CampaignItem {
  id: string;
  name: string;
  mode: string;
  status: string;
  total_selected: number;
  sent_count: number;
  failed_count: number;
  skipped_count: number;
  created_at: string | null;
  finished_at: string | null;
}

export interface SessionDevice {
  id: string;
  ip_address: string;
  user_agent: string;
  created_at: string | null;
  expires_at: string | null;
  is_current: boolean;
}
