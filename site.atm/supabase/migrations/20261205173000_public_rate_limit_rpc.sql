begin;

create or replace function public.check_rate_limit(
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
    returning attempts into current_attempts;

    return current_attempts <= p_max_attempts;
end;
$$;

revoke all on function public.check_rate_limit(text, integer, integer)
    from public, anon, authenticated;
grant execute on function public.check_rate_limit(text, integer, integer)
    to service_role;

commit;
