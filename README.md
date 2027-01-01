# HR Connect AI — HR Email Automation

**Smart HR Outreach. Personalized Career Opportunities.**

A responsive Python + Streamlit + SQLite + Gmail API (OAuth 2.0) web application for managing HR contacts, role-specific PDF resumes, and personalized internship application emails with strict approval gates and permanent duplicate-send protection.

## Key Features

- **Responsive Website Layout:** Fixed horizontal top navbar on desktop/tablet (`Home`, `Contacts`, `Resumes`, `Composer`, `Preview`, `Send Center`, `Sent Emails`, `Analytics`, `Settings`, direct `Profile`), mobile slide-in hamburger drawer (`≤767px`), and full-width bottom footer.
- **HR Contact Management:** Import contacts from **CSV, Excel, or PDF** lists, validate/deduplicate normalized emails, add/edit/delete records, search & filter, and switch between `Table` and `Cards` views.
- **Individual & Bulk Resume Assignment:** Attach a dedicated PDF resume per HR contact (`resumes/contacts/`), upload role-specific PDFs in **Resume Library** (`resumes/library/`), assign one PDF to multiple selected contacts, and optionally set a default resume for newly imported contacts.
- **Email Composer & Realistic Preview:** Gmail-inspired editor and preview with exact subject, profile links, attached PDF preview, explicit **APPROVE EMAIL** workflow, and individual sending (never CC/BCC).
- **Smart Bulk Send Center:**
  - **Option A:** *Send to All Unsent Contacts* (automatically excludes already-sent, invalid, or missing-PDF contacts)
  - **Option B:** *Manual Checkbox Selection* with live eligibility breakdown
  - Mandatory **Test Email** verification before batch sending unlocks
  - Live progress dashboard with Pause / Resume / Stop and manual failed-email retry
- **Permanent Duplicate Prevention:** SQLite `email_send_history` ledger with partial `UNIQUE` indexes and atomic `BEGIN IMMEDIATE` send locks prevents duplicate emails even after re-importing CSV/Excel/PDF files or restarting the app.
- **Email Analytics:** Real SQLite metrics only — no fabricated open or reply rates.

## Security Safeguards

- Real Google OAuth 2.0 with least-privilege scopes (`gmail.send`, `userinfo.email`, `openid`) — never asks for a Gmail password.
- `.env`, `credentials.json`, `token.json`, `database/*.db`, `resumes/**/*.pdf`, and `contacts/hr_contacts.csv` are gitignored and never exposed in the UI.
- Strict `%PDF-` magic-byte validation, 20 MB upload cap, filename sanitization, and path-traversal guards.
- Previewing or editing never sends an email automatically.

## Running Locally

```bash
git clone https://github.com/jeetu7877/HR-Email-Automation.git
cd HR-Email-Automation
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Place your Google Cloud OAuth 2.0 Desktop App file at `./credentials.json`, fill in your profile links in `.env` (or in the **Resume & Profile** page), then run:

```bash
streamlit run app.py
```

## Deploying on Render

This repository includes `render.yaml`, `Procfile`, and `.streamlit/config.toml` configured to bind `0.0.0.0:$PORT`.

1. Connect `https://github.com/jeetu7877/HR-Email-Automation` in the **Render Dashboard** (`New → Blueprint` or `New → Web Service`).
2. **Build Command:** `pip install --upgrade pip && pip install -r requirements.txt`
3. **Start Command:** `streamlit run app.py --server.port $PORT --server.address 0.0.0.0 --server.headless true --browser.gatherUsageStats false`
4. Configure **Environment Variables** securely in Render:
   - `SENDER_NAME`, `SENDER_INSTITUTION`, `DEFAULT_SUBJECT`
   - `LINKEDIN_URL`, `GITHUB_URL`, `LEETCODE_URL`, `TEST_EMAIL_ADDRESS`
   - `DAILY_SEND_LIMIT`, `BATCH_SEND_LIMIT`, `SEND_DELAY_SECONDS`, `MAX_SEND_RETRIES`
   - **Gmail OAuth (Cloud):** Authorize Gmail once locally to generate `token.json`, then add its contents as secret environment variable `GMAIL_TOKEN_JSON` (and optionally `GMAIL_CREDENTIALS_JSON`), **or** upload them as Render Secret Files and set `GMAIL_CREDENTIALS_PATH` / `GMAIL_TOKEN_PATH` to `/etc/secrets/...`.
5. **Persistent Storage (Recommended for Production):** Render's free tier uses ephemeral storage, so SQLite data and uploaded PDFs reset on redeploys/restarts. On a paid Render plan, attach a Persistent Disk at `/var/data` and set:
   - `DATABASE_PATH=/var/data/emails.db`
   - `CONTACTS_DIR=/var/data/contacts`
   - `RESUMES_DIR=/var/data/resumes`

> Note: Interactive browser OAuth (`run_local_server`) works on local desktops only. On headless cloud servers like Render, supply `GMAIL_TOKEN_JSON` or a mounted Secret File `token.json`.

## Running Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -v tests/test_core.py
```
