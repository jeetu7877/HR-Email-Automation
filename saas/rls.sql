-- HR Connect AI: Standalone PostgreSQL Row Level Security (RLS) Reference SQL
-- Automatically executed idempotently by saas.db.init_database() on PostgreSQL startup.

DO $$
DECLARE
    tbl text;
    tables text[] := ARRAY[
        'user_profiles',
        'gmail_connections',
        'hr_contacts',
        'resume_files',
        'email_drafts',
        'email_campaigns',
        'email_send_history',
        'user_settings',
        'email_templates',
        'subscriptions',
        'user_sessions',
        'verification_tokens',
        'email_verification_tokens',
        'password_reset_tokens',
        'user_usage',
        'companies',
        'gmail_threads',
        'hr_replies',
        'reply_classifications',
        'email_sync_history',
        'follow_up_drafts'
    ];
BEGIN
    FOREACH tbl IN ARRAY tables LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', tbl);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', tbl);
        EXECUTE format('DROP POLICY IF EXISTS rls_tenant_%I ON %I', tbl, tbl);
        EXECUTE format(
            'CREATE POLICY rls_tenant_%I ON %I USING (current_setting(''app.bypass_rls'', true) = ''on'' OR user_id = NULLIF(current_setting(''app.current_user_id'', true), '''')) WITH CHECK (current_setting(''app.bypass_rls'', true) = ''on'' OR user_id = NULLIF(current_setting(''app.current_user_id'', true), ''''))',
            tbl, tbl
        );
    END LOOP;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_live_sent_per_user
ON email_send_history (user_id, normalized_email)
WHERE send_mode = 'live' AND status = 'Sent';
