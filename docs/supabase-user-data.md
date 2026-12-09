# User accounts and saved progress (Supabase)

## What is stored

| Table | One row per | Written by |
|---|---|---|
| `profiles` | user (name, target exam) | trigger on sign-up |
| `study_sessions` | summary a user opened | backend `/study` |
| `doubt_questions` | doubt asked, with the cited answer | backend `/ask` |
| `exam_attempts` | timed exam (status, scores, result) | backend `/exam/setup`, `/exam/{id}/submit` |
| `exam_questions` | question served in an attempt (incl. correct answer) | backend `/exam/setup` |
| `exam_answers` | answer chosen | backend `/exam/{id}/answer` |

The browser only signs in with Supabase Auth and sends its access token to the backend.
The backend verifies the token (`supabase.auth.get_user`) and writes rows with the service key,
always with the verified `user_id`. Row level security lets a signed-in user read only their own
rows, and exam questions only after that exam is submitted. Nobody can write these tables with the
publishable key.

## Setup

1. Supabase → SQL Editor → run `backend/sql/003_user_data.sql` (safe to run again).
2. Supabase → Authentication → URL Configuration: set **Site URL** to the frontend URL
   (e.g. `https://budgetprep-web.onrender.com`) and add `https://<frontend>/login` and
   `http://localhost:5173/login` to **Redirect URLs**.
3. Supabase → Authentication → Sign In / Providers → Email: keep it enabled. "Confirm email" on is
   recommended (users get a link before first sign-in). The built-in mailer only sends a few
   emails per hour; add custom SMTP for real use.
4. Render → `budgetprep-web` → Environment: `VITE_SUPABASE_URL` (Project URL) and
   `VITE_SUPABASE_PUBLISHABLE_KEY` (Project Settings → API keys → publishable key, or the legacy
   "anon public" key). Redeploy, because Vite bakes these in at build time.
5. Render → `budgetprep-api`: nothing new. It already has `SUPABASE_URL` and `SUPABASE_SERVICE_KEY`.

## Dashboard rules (backend/progress.py)

- XP: +10 per correct exam answer, +5 per completed exam, +5 per summary studied, +2 per answered doubt.
- Level: 1 + XP ÷ 500. Streak: consecutive days (India time) with any activity.
- Topic accuracy: correct ÷ questions served, over submitted exams.
