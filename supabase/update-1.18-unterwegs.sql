-- =====================================================================
-- w3rkraum Auftragsboard · Update auf 1.18: Bereich "unterwegs"
-- Im SQL-Editor (Supabase-Cloud bzw. Studio auf dem eigenen Rechner)
-- einfügen und ausführen. Kann gefahrlos mehrfach ausgeführt werden.
--
-- Wer in board_team den Bereich 'unterwegs' hat, sieht im Board nur die
-- Unterwegs-Ansicht und darf nur:
--   * Aufgaben in Projekten abhaken und anlegen
--   * Fotos und Dokumente anhängen (und das Titelfoto wählen)
-- Alles andere weist die Datenbank zurück, auch wenn jemand am Board
-- vorbei direkt auf die Datenbank zugreift.
--
-- Beispiel: Mitarbeiter JY auf "unterwegs" setzen
--   update public.board_team set bereich = 'unterwegs' where kz = 'JY';
-- Zurück auf normal:
--   update public.board_team set bereich = '' where kz = 'JY';
-- SD und OF (voll = true) haben immer alle Rechte.
-- =====================================================================

alter table public.board_team add column if not exists bereich text not null default '';

create or replace function public.board_ist_unterwegs() returns boolean
language sql stable security definer set search_path = public as $$
  select coalesce((select bereich = 'unterwegs' and not voll from public.board_team
                   where email = lower(coalesce(auth.jwt() ->> 'email', ''))), false);
$$;

-- Projekte: Rechnungsschutz wie bisher, dazu der Unterwegs-Schutz
create or replace function public.board_schutz() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if public.board_ist_voll() then
    new.updated_at := now();
    return new;
  end if;
  if public.board_ist_unterwegs()
     and (new.data - array['todos','docs','tf','log']) is distinct from (old.data - array['todos','docs','tf','log']) then
    raise exception 'Unterwegs dürfen nur Aufgaben, Fotos und Dokumente geändert werden'
      using errcode = '42501';
  end if;
  if (new.data -> 'rnr')     is distinct from (old.data -> 'rnr')
  or (new.data -> 'rnrKeep') is distinct from (old.data -> 'rnrKeep')
  or (new.data -> 'rdate')   is distinct from (old.data -> 'rdate')
  or (new.data -> 'typ')     is distinct from (old.data -> 'typ')
  or (new.data -> 'ord')     is distinct from (old.data -> 'ord')
  or (coalesce(new.data ->> 'c', '') = '4') <> (coalesce(old.data ->> 'c', '') = '4') then
    raise exception 'Nur SD und OF dürfen Rechnungen und die Reihenfolge in Auftrag ändern'
      using errcode = '42501';
  end if;
  new.updated_at := now();
  return new;
end $$;

drop trigger if exists board_schutz on public.board_projekte;
create trigger board_schutz before update on public.board_projekte
  for each row execute function public.board_schutz();

-- Mitarbeiter und Bestellung: unterwegs nur lesen
create or replace function public.board_schutz_unterwegs() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if public.board_ist_unterwegs() then
    raise exception 'Unterwegs nur lesen' using errcode = '42501';
  end if;
  if tg_op = 'DELETE' then return old; end if;
  return new;
end $$;

drop trigger if exists board_schutz_unterwegs on public.board_mitarbeiter;
create trigger board_schutz_unterwegs before insert or update or delete on public.board_mitarbeiter
  for each row execute function public.board_schutz_unterwegs();
drop trigger if exists board_schutz_unterwegs on public.board_bestellung;
create trigger board_schutz_unterwegs before insert or update or delete on public.board_bestellung
  for each row execute function public.board_schutz_unterwegs();

-- Dokumente: unterwegs darf hochladen, aber nichts löschen
drop policy if exists "board dokumente loeschen" on storage.objects;
create policy "board dokumente loeschen" on storage.objects for delete to authenticated
  using (bucket_id = 'board-dokumente' and public.board_ist_team() and not public.board_ist_unterwegs());
