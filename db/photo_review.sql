-- Photo review: uses photo_score (built from Wikimedia Commons categories) to set aside off-topic photos
-- (species close-ups, people, buildings, signs) and to put landscape photos first. Reversible: rows move to photos_rejected.
begin;
create table if not exists photos_rejected (like photos including defaults);
with gone as (delete from photos p using photo_score s where s.page=p.page and s.bad and not s.good returning p.*)
insert into photos_rejected select * from gone;
with r as (select p.id, row_number() over (partition by p.kind,p.ref_id order by (case when s.good and not s.bad then 0 when s.bad then 2 else 1 end), p.rank, p.id)-1 nr
           from photos p left join photo_score s on s.page=p.page)
update photos p set rank=r.nr from r where r.id=p.id and p.rank is distinct from r.nr;
commit;
analyze photos;
