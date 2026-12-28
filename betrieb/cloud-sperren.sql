-- w3rkraum Board · Cloud nach dem Umzug sperren (nur noch ansehen)
-- Im SQL Editor der Supabase-CLOUD ausführen, NACHDEM Skript 1 die Daten auf den Mac geholt hat.
-- Danach weist die Cloud jede Änderung zurück; das Netlify-Board meldet das sichtbar.
-- Rückgängig: cloud-entsperren.sql
create or replace function public.board_umgezogen() returns trigger
language plpgsql as $$
begin
  raise exception 'Das Board ist umgezogen. Bitte nur noch das Board auf dem eigenen Server benutzen.'
    using errcode = '42501';
end $$;

do $$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname = 'public'
           and (tablename like 'board\_%' or tablename like 'b2\_%' or tablename = 'kunden') loop
    execute format('drop trigger if exists board_umgezogen on public.%I', t);
    execute format('create trigger board_umgezogen before insert or update or delete on public.%I
                    for each row execute function public.board_umgezogen()', t);
  end loop;
end $$;

drop policy if exists "umgezogen dateien" on storage.objects;
create policy "umgezogen dateien" on storage.objects as restrictive for insert to authenticated
  with check (bucket_id <> 'board-dokumente');
