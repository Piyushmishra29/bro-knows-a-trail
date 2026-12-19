#!/usr/bin/env bash
# Curation step 2: move every trail that curate.sql did not mark keep / keep_unnamed into trails_archive.
# Works in small batches, each its own short transaction, so it can run beside an import or enrichment job
# without holding locks; a batch that loses a lock race is simply retried. Then runs curate_apply.sql.
set -u; cd "$(dirname "$0")"
P="docker compose exec -T db psql -U trails -d trails -At -v ON_ERROR_STOP=1"
Q="set lock_timeout='8s'; with pick as (select c.id, c.verdict from trail_curation c join trails t using (id)
     where c.verdict not in ('keep','keep_unnamed') order by c.id limit ${BATCH:-5000}),
   gone as (delete from trails t using pick p where t.id = p.id returning t.*)
   insert into trails_archive select g.*, p.verdict, now() from gone g join pick p using (id) returning 1"
total=0; fails=0
while :; do
  n=$($P -c "$Q" 2>/dev/null | grep -c '^1$'); rc=${PIPESTATUS[0]}
  if [ "$n" -gt 0 ]; then total=$((total+n)); fails=0; printf '\rarchived %d' "$total"
  else
    left=$($P -c "select count(*) from trail_curation c join trails t using (id) where c.verdict not in ('keep','keep_unnamed')")
    [ "$left" = "0" ] && break
    fails=$((fails+1)); [ $fails -gt 40 ] && { echo; echo "gave up with $left left"; exit 1; }; sleep 3
  fi
done
echo; $P < curate_apply.sql
