-- Every statement is safe to run again. Run by app.setup, as the owner of the database.

create table if not exists jobs (
    id            bigint generated always as identity primary key,
    title         text not null,
    description   text not null,
    apply_token   text not null unique,
    is_sample     boolean not null default false,
    archived      boolean not null default false,
    created_at    timestamptz not null default now()
);

create table if not exists rule_versions (
    id            bigint generated always as identity primary key,
    job_id        bigint not null references jobs,
    number        int not null,
    approved_by   text not null,
    approved_at   timestamptz not null default now(),
    created_at    timestamptz not null default now(),
    unique (job_id, number)
);

create table if not exists rules (
    id              bigint generated always as identity primary key,
    rule_version_id bigint not null references rule_versions,
    key             text not null,      -- stays the same across versions while the rule is unchanged
    kind            text not null check (kind in ('must', 'good')),
    text            text not null,
    main_question   text,
    created_at      timestamptz not null default now()
);

create table if not exists candidates (
    id            bigint generated always as identity primary key,
    job_id        bigint not null references jobs,
    name          text,
    contact       text,
    file_path     text,
    text          text,
    text_source   text check (text_source in ('file', 'pasted')),
    pasted_by     text,
    markers       jsonb,
    invite_token  text unique,
    created_at    timestamptz not null default now()
);

create table if not exists screenings (
    id              bigint generated always as identity primary key,
    candidate_id    bigint not null references candidates,
    rule_version_id bigint not null references rule_versions,
    status          text not null default 'waiting'
                    check (status in ('waiting', 'in progress', 'done', 'failed', 'needs text')),
    tries           int not null default 0,
    hidden_text     text,
    hidden_hash     text,
    model           text,
    provider        text,
    prompt_version  text,
    reused_from     bigint references screenings,
    created_at      timestamptz not null default now()
);

create table if not exists interviews (
    id              bigint generated always as identity primary key,
    candidate_id    bigint not null references candidates,
    rule_version_id bigint not null references rule_versions,
    status          text not null,
    consent_at      timestamptz,
    is_test         boolean not null default false,
    created_at      timestamptz not null default now()
);

create table if not exists messages (
    id               bigint generated always as identity primary key,
    interview_id     bigint not null references interviews,
    sender           text not null,
    text             text not null,
    rule_id          bigint references rules,
    follow_up_reason text,
    created_at       timestamptz not null default now()
);

create table if not exists results (
    id            bigint generated always as identity primary key,
    candidate_id  bigint not null references candidates,
    rule_id       bigint not null references rules,
    outcome       text not null check (outcome in ('met', 'not met', 'unclear')),
    quote         text,
    reason        text not null,
    source        text not null check (source in ('cv', 'chat', 'manager')),
    screening_id  bigint references screenings,
    message_id    bigint references messages,
    flag          text,
    set_by        text not null,
    created_at    timestamptz not null default now()
);

create table if not exists decisions (
    id              bigint generated always as identity primary key,
    candidate_id    bigint not null references candidates,
    rule_version_id bigint not null references rule_versions,
    choice          text not null check (choice in ('yes', 'no')),
    reason          text not null,
    decided_by      text not null,
    created_at      timestamptz not null default now()
);

create table if not exists drafts (
    id            bigint generated always as identity primary key,
    job_id        bigint not null references jobs,
    candidate_id  bigint references candidates,
    kind          text not null check (kind in ('rules', 'advert', 'outreach', 'offer', 'message')),
    text          text,
    rules         jsonb,
    terms         jsonb,
    sent_by       text,
    sent_at       timestamptz,
    created_at    timestamptz not null default now()
);

alter table drafts add column if not exists approved_by text;
alter table drafts add column if not exists approved_at timestamptz;
alter table drafts drop constraint if exists drafts_kind_check;
alter table drafts add constraint drafts_kind_check check (kind in ('rules', 'advert', 'outreach', 'offer', 'rejection', 'message'));

-- One set of unapproved rules per job.
create unique index if not exists one_rules_draft_per_job on drafts (job_id) where kind = 'rules';

create table if not exists events (
    id            bigint generated always as identity primary key,
    job_id        bigint references jobs,
    candidate_id  bigint references candidates,
    actor         text not null,
    action        text not null,
    details       jsonb,
    why           text,
    created_at    timestamptz not null default now()
);

create table if not exists llm_calls (
    id            bigint generated always as identity primary key,
    purpose       text not null,
    model         text not null,
    provider      text,
    input_tokens  int,
    output_tokens int,
    ok            boolean not null,
    created_at    timestamptz not null default now()
);

-- Columns added after the first deploy.
alter table candidates add column if not exists file_name text;
alter table candidates add column if not exists read_warning text;
alter table screenings add column if not exists error text;
alter table screenings add column if not exists warnings jsonb;
alter table results add column if not exists hidden_quote text;
alter table jobs add column if not exists intake jsonb;
alter table jobs add column if not exists closed_at timestamptz;
alter table llm_calls add column if not exists finish_reason text; -- "length" means the answer was cut off
-- typed by someone who applied through the link
alter table candidates add column if not exists applicant_name text;
alter table candidates add column if not exists applicant_contact text;
-- what the chat said differs from what the CV check found
alter table results add column if not exists differs boolean not null default false;
-- the rules whose main questions this chat asks, fixed when the invitation is made
alter table interviews add column if not exists rule_ids bigint[] not null default '{}';
alter table interviews add column if not exists warning text;
-- a result kept because the rule did not change points to the result it was copied from
alter table results add column if not exists carried_from bigint references results;
alter table rules add column if not exists ask_only boolean not null default false;

-- Add-only tables: no edit, delete or truncate, whoever asks.
create or replace function refuse_change() returns trigger language plpgsql as $$
begin
    raise exception 'table % is add-only: % is not allowed', tg_table_name, tg_op;
end
$$;

do $$
declare
    name text;
begin
    foreach name in array array['rule_versions', 'rules', 'messages', 'results', 'decisions', 'events', 'llm_calls']
    loop
        execute format(
            'create or replace trigger add_only before update or delete or truncate on %I
             for each statement execute function refuse_change()', name);
    end loop;
end
$$;
