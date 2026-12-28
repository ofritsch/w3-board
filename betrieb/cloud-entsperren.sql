-- w3rkraum Board · Sperre der Cloud wieder aufheben (Gegenstück zu cloud-sperren.sql)
do $$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname = 'public'
           and (tablename like 'board\_%' or tablename like 'b2\_%' or tablename = 'kunden') loop
    execute format('drop trigger if exists board_umgezogen on public.%I', t);
  end loop;
end $$;
drop policy if exists "umgezogen dateien" on storage.objects;
drop function if exists public.board_umgezogen();
