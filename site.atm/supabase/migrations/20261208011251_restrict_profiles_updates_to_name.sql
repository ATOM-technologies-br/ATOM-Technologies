begin;

revoke update on table public.profiles from anon, authenticated;
revoke update (id, name, email, role, email_verified, created_at, updated_at)
  on table public.profiles from anon, authenticated;

grant update (name) on table public.profiles to authenticated;

commit;
