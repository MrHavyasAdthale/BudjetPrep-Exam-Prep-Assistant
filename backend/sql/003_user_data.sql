-- Phase 6B: per-user data (profiles, study history, doubts, exams) with row level security.
-- Run this once in the Supabase SQL Editor, after 001 and 002. Safe to re-run.
--
-- Who writes what:
--   * The FastAPI backend writes every row with the SERVICE key (bypasses RLS) after it has
--     verified the user's login token, and always sets user_id to that verified user.
--   * The browser only uses Supabase Auth (sign up / sign in). RLS below still lets a
--     logged-in user read ONLY their own rows if anything ever queries these tables directly.
--   * Exam questions (with correct answers) are readable by the user only after the attempt
--     is submitted, so answers can't be read during an exam.

-- ---------------------------------------------------------------- profiles
create table if not exists public.profiles (
    id uuid primary key references auth.users (id) on delete cascade,
    full_name text,
    exam_target text check (exam_target in ('upsc', 'banking', 'ssc', 'other')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- Create a profile row automatically when someone signs up (name/target come from sign-up metadata).
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
    insert into public.profiles (id, full_name, exam_target)
    values (
        new.id,
        nullif(new.raw_user_meta_data ->> 'full_name', ''),
        case
            when new.raw_user_meta_data ->> 'exam_target' in ('upsc', 'banking', 'ssc')
                then new.raw_user_meta_data ->> 'exam_target'
            else 'other'
        end
    )
    on conflict (id) do nothing;
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute function public.handle_new_user();

-- Profiles for users who signed up before this migration
insert into public.profiles (id, full_name)
select u.id, nullif(u.raw_user_meta_data ->> 'full_name', '')
from auth.users u
on conflict (id) do nothing;

-- ---------------------------------------------------------------- study sessions
create table if not exists public.study_sessions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    budget_year text not null,
    speech_type text not null check (speech_type in ('Interim', 'Full')),
    topic text not null,
    status text not null,                 -- ok / insufficient_source_material / ...
    summary_points integer not null default 0,
    mcqs integer not null default 0,
    created_at timestamptz not null default now()
);
create index if not exists idx_study_sessions_user on public.study_sessions (user_id, created_at desc);

-- ---------------------------------------------------------------- doubt questions
create table if not exists public.doubt_questions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    budget_year text not null,
    speech_type text not null check (speech_type in ('Interim', 'Full')),
    topic text not null,
    question text not null check (char_length(question) <= 300),
    status text not null,                 -- ok / not_in_speech / ...
    answer jsonb not null default '[]'::jsonb,   -- [{text, para_no, page}]
    created_at timestamptz not null default now()
);
create index if not exists idx_doubt_questions_user on public.doubt_questions (user_id, created_at desc);

-- ---------------------------------------------------------------- exams
create table if not exists public.exam_attempts (
    id uuid primary key,
    user_id uuid not null references auth.users (id) on delete cascade,
    speeches text[] not null,
    topics text[] not null,
    requested_count integer not null,
    question_count integer not null,
    total_seconds integer not null,
    started_at timestamptz not null,
    submitted_at timestamptz,
    status text not null default 'in_progress'
        check (status in ('in_progress', 'completed', 'terminated')),
    terminated_reason text,
    correct_count integer,
    wrong_count integer,
    unanswered_count integer,
    base_marks numeric(6, 2),
    time_bonus numeric(6, 2),
    total_score numeric(6, 2),
    max_score numeric(6, 2),
    accuracy_pct integer,
    result jsonb                          -- full results payload shown on the results page
);
create index if not exists idx_exam_attempts_user on public.exam_attempts (user_id, started_at desc);

create table if not exists public.exam_questions (
    attempt_id uuid not null references public.exam_attempts (id) on delete cascade,
    position integer not null,
    question_id text not null,
    user_id uuid not null references auth.users (id) on delete cascade,
    speech text not null,
    topic text not null,
    complexity text not null,
    para_no text not null,
    page integer,
    question text not null,
    options jsonb not null,               -- 4 options in the order shown to the student
    correct_index integer not null check (correct_index between 0 and 3),
    explanation text not null,
    allocated_seconds integer not null,
    primary key (attempt_id, question_id)
);

create table if not exists public.exam_answers (
    attempt_id uuid not null references public.exam_attempts (id) on delete cascade,
    question_id text not null,
    user_id uuid not null references auth.users (id) on delete cascade,
    option_index integer not null check (option_index between 0 and 3),
    answered_at timestamptz not null default now(),
    primary key (attempt_id, question_id)
);

-- ---------------------------------------------------------------- row level security
alter table public.profiles enable row level security;
alter table public.study_sessions enable row level security;
alter table public.doubt_questions enable row level security;
alter table public.exam_attempts enable row level security;
alter table public.exam_questions enable row level security;
alter table public.exam_answers enable row level security;

drop policy if exists "own profile read" on public.profiles;
create policy "own profile read" on public.profiles
    for select to authenticated using ((select auth.uid()) = id);
drop policy if exists "own profile update" on public.profiles;
create policy "own profile update" on public.profiles
    for update to authenticated using ((select auth.uid()) = id) with check ((select auth.uid()) = id);

drop policy if exists "own study read" on public.study_sessions;
create policy "own study read" on public.study_sessions
    for select to authenticated using ((select auth.uid()) = user_id);

drop policy if exists "own doubts read" on public.doubt_questions;
create policy "own doubts read" on public.doubt_questions
    for select to authenticated using ((select auth.uid()) = user_id);

drop policy if exists "own attempts read" on public.exam_attempts;
create policy "own attempts read" on public.exam_attempts
    for select to authenticated using ((select auth.uid()) = user_id);

drop policy if exists "own answers read" on public.exam_answers;
create policy "own answers read" on public.exam_answers
    for select to authenticated using ((select auth.uid()) = user_id);

-- Questions carry correct answers: visible to their owner only after the attempt is submitted.
drop policy if exists "own submitted questions read" on public.exam_questions;
create policy "own submitted questions read" on public.exam_questions
    for select to authenticated using (
        (select auth.uid()) = user_id
        and exists (
            select 1 from public.exam_attempts a
            where a.id = attempt_id and a.submitted_at is not null
        )
    );

-- No insert/update/delete policies for the anon or authenticated roles on purpose:
-- only the backend (service key) writes these tables.
