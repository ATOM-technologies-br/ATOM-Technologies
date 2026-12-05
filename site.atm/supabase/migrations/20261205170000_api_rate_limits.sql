begin;

create table public.api_rate_limits (
    key_hash text primary key,
    attempts integer not null check (attempts > 0),
    window_started timestamptz not null
);
alter table public.api_rate_limits enable row level security;
revoke all on public.api_rate_limits from public, anon, authenticated;
grant all on public.api_rate_limits to service_role;

create or replace function atom_private.check_rate_limit(
    p_key_hash text,
    p_max_attempts integer,
    p_window_seconds integer
)
returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
    current_attempts integer;
    current_start timestamptz;
begin
    if p_key_hash !~ '^[a-f0-9]{64}$'
       or p_max_attempts < 1 or p_max_attempts > 1000
       or p_window_seconds < 1 or p_window_seconds > 86400 then
        raise exception 'invalid rate limit parameters';
    end if;

    insert into public.api_rate_limits (key_hash, attempts, window_started)
    values (p_key_hash, 1, now())
    on conflict (key_hash) do update
    set attempts = case
            when public.api_rate_limits.window_started
                 + make_interval(secs => p_window_seconds) <= now() then 1
            else public.api_rate_limits.attempts + 1
        end,
        window_started = case
            when public.api_rate_limits.window_started
                 + make_interval(secs => p_window_seconds) <= now() then now()
            else public.api_rate_limits.window_started
        end
    returning attempts, window_started into current_attempts, current_start;

    return current_attempts <= p_max_attempts;
end;
$$;

revoke all on function atom_private.check_rate_limit(text, integer, integer)
    from public, anon, authenticated;
grant execute on function atom_private.check_rate_limit(text, integer, integer)
    to service_role;

commit;
