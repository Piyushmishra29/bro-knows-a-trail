#!/usr/bin/env bash
# Ship the trail explorer to a VPS:  deploy.sh <ssh-host> [--db | --rollback]
#   no flag:     sync the website and config, reload the web server (no downtime)
#   --db:        also ship the local database. It is restored into a second database
#                (trails_new) beside the live one while the site keeps running; once it
#                passes a row-count check the two swap names, which takes a few seconds.
#                The previous database stays as trails_old until the next --db push.
#   --rollback:  swap the live database back to trails_old (undo the last --db push)
set -euo pipefail
HOST="${1:?usage: deploy.sh <ssh-host> [--db | --rollback]}"; MODE="${2:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"; DB="$HERE/.."; DEST=/srv/trails-stack

# runs a script on the server; every docker call inside must read from /dev/null, not from this stream
remote() { ssh "$HOST" "cd $DEST && $1 bash -s"; }

SWAP="$(cat <<'SWAPEOF'
set -euo pipefail
trap 'docker compose up -d >/dev/null 2>&1 </dev/null' EXIT
q() { docker compose exec -T db psql -U trails -d postgres -v ON_ERROR_STOP=1 -Atq "$@" </dev/null; }
has() { [ "$(q -c "select count(*) from pg_database where datname='$1'")" = 1 ]; }
has "$FROM" || { echo "no $FROM database on the server: nothing to swap"; exit 1; }
docker compose stop api tiles >/dev/null 2>&1 </dev/null || true
q -c "select pg_terminate_backend(pid) from pg_stat_activity where datname in ('trails','trails_new','trails_old') and pid<>pg_backend_pid()" >/dev/null
if [ "$FROM" = trails_new ]; then
  q -c "drop database if exists trails_old with (force)"
  if has trails; then q -c "alter database trails rename to trails_old"; fi
  q -c "alter database trails_new rename to trails"
else
  q -c "alter database trails rename to trails_swap"
  q -c "alter database trails_old rename to trails"
  q -c "alter database trails_swap rename to trails_old"
fi
docker compose up -d >/dev/null 2>&1 </dev/null
docker compose exec -T web sh -c "find /var/cache/nginx/api /var/cache/nginx/tiles -type f -delete 2>/dev/null; nginx -s reload" </dev/null
sleep 3
echo "live database is now: $(docker compose exec -T db psql -U trails -d trails -Atc "select count(*)||' trails in '||count(distinct country)||' countries' from trails" </dev/null)"
SWAPEOF
)"

if [ "$MODE" = "--rollback" ]; then
  echo "$SWAP" | remote "FROM=trails_old"; exit 0
fi

ssh "$HOST" "mkdir -p $DEST"
rsync -a --delete --exclude __pycache__ --exclude "test_*" "$DB/slots/" "$HOST:$DEST/slots/"
rsync -az "$HERE/docker-compose.prod.yml" "$HOST:$DEST/docker-compose.yml"
# the server keeps its own database password; create one on first run
ssh "$HOST" "cd $DEST && [ -f .env ] || (umask 077; echo POSTGRES_PASSWORD=\$(openssl rand -hex 24) > .env)"

if [ "$MODE" = "--db" ]; then
  ssh "$HOST" "cd $DEST && docker compose up -d db"
  # pre-flight: nothing raw or unlicensed goes live
  lq() { (cd "$DB" && docker compose exec -T db psql -U trails -d trails -Atc "$1" </dev/null); }
  RAW="$(lq 'select count(*) from trails t where not exists (select 1 from trail_curation c where c.id=t.id)')"
  [ "$RAW" = 0 ] || { echo "PRE-FLIGHT FAILED: $RAW trails have not been through the clean-up (run curate.sql and curate_apply.sh). Nothing was pushed."; exit 1; }
  BAD="$(lq "select count(*) from species_catalog where local_photo is not null and not public.wl_free(photo_attr)")"
  [ "$BAD" = 0 ] || { echo "PRE-FLIGHT FAILED: $BAD stored wildlife photos fail the licence rule (run wildlife_licence.sql). Nothing was pushed."; exit 1; }
  FAST="$(lq "select to_regprocedure('public.refresh_site_lists()') is not null")"
  [ "$FAST" = t ] || { echo "PRE-FLIGHT FAILED: the local database is missing the stored lists (perf_*.sql). Run them in build.sh order first, or the live site loses its speed-ups. Nothing was pushed."; exit 1; }
  echo "pre-flight passed: every listed trail is curated, every stored wildlife photo is freely licensed, stored lists present"
  WANTC="$(lq 'select count(distinct country) from trails')"
  DUMP="$(mktemp -d)/trails.dump"
  WANT="$(cd "$DB" && docker compose exec -T db psql -U trails -d trails -Atc 'select count(*) from trails')"
  (cd "$DB" && docker compose exec -T db pg_dump -U trails -d trails -Fc -Z 6 \
     --no-owner --exclude-table='public.osm_*' --exclude-table=public.trails_src \
     --exclude-table='public.euna_*' --exclude-table-data=public.trails_archive --exclude-table-data=public.trail_curation) > "$DUMP"
  ls -lh "$DUMP"
  rsync -a --progress "$DUMP" "$HOST:$DEST/trails.dump"
  rm -f "$DUMP"
  # restore beside the live database; the site keeps serving the current one
  remote "WANT=$WANT" <<'REMOTE'
set -euo pipefail
p() { docker compose exec -T db psql -U trails -v ON_ERROR_STOP=1 -Atq "$@" </dev/null; }
until docker compose exec -T db pg_isready -U trails -d postgres >/dev/null 2>&1 </dev/null; do sleep 2; done
p -d postgres -c "drop database if exists trails_new with (force)" -c "create database trails_new" \
  -c "do \$\$begin if not exists (select 1 from pg_roles where rolname='web_anon') then create role web_anon nologin; end if; end\$\$"
docker compose cp trails.dump db:/tmp/trails.dump </dev/null
docker compose exec -T db pg_restore -U trails -d trails_new --no-owner -j 4 /tmp/trails.dump </dev/null 2>&1 | tail -5 || true
docker compose exec -T db rm -f /tmp/trails.dump </dev/null; rm -f trails.dump
p -d trails_new -c "analyze" -c "do \$\$begin
  if to_regclass('public.photo_credits_mv') is not null then refresh materialized view public.photo_credits_mv; end if;
  if to_regclass('public.site_stats') is not null then refresh materialized view public.site_stats; end if;
  if to_regprocedure('public.refresh_site_tech()') is not null then perform public.refresh_site_tech(); end if;
  if to_regprocedure('public.refresh_site_lists()') is not null then perform public.refresh_site_lists(); end if; end\$\$"
GOT="$(p -d trails_new -c 'select count(*) from trails')"
if [ "$GOT" != "$WANT" ]; then echo "RESTORE CHECK FAILED: expected $WANT trails, got $GOT. Live site left untouched; trails_new kept for inspection."; exit 1; fi
echo "restored $GOT trails into trails_new"
REMOTE
fi

# HOLD="surf other" keeps those site folders on the server as they are (for a section still being rebuilt)
HOLDS=(); for h in ${HOLD:-}; do HOLDS+=(--exclude "/$h"); done
rsync -a --delete --info=progress2 --exclude trips/concepts --exclude '*.tmp' "${HOLDS[@]}" "$DB/web/" "$HOST:$DEST/web/"
# test the new web server config in a throwaway container first; a rejected config never reaches the live site
rsync -az "$HERE/nginx.prod.conf" "$HOST:$DEST/nginx.prod.conf.new"
ssh "$HOST" "cd $DEST && if [ -f secrets/pulse.conf ] && docker network inspect trails_inner >/dev/null 2>&1; then docker run --rm --network trails_inner -v $DEST/nginx.prod.conf.new:/etc/nginx/conf.d/default.conf:ro -v $DEST/secrets/pulse.conf:/etc/nginx/secrets/pulse.conf:ro nginx:alpine nginx -t >/dev/null 2>nginx-test.log || { cat nginx-test.log; rm -f nginx.prod.conf.new; echo 'CONFIG REJECTED: live site left untouched'; exit 1; }; fi; cat nginx.prod.conf.new > nginx.prod.conf; rm -f nginx.prod.conf.new" || exit 1

if [ "$MODE" = "--db" ]; then echo "$SWAP" | remote "FROM=trails_new"; fi
ssh "$HOST" "cd $DEST && docker compose up -d && docker compose exec -T web nginx -s reload && sleep 2 && docker compose ps --format '{{.Name}} {{.Status}}' && docker exec site-trails wget -qO- 'http://127.0.0.1/api/rpc/areas' | head -c 120"

# after every push: each site must answer, and after a database push the live counts must match this machine
echo; FAIL=0
for u in https://trails.broknowsaspot.online/ https://trails.broknowsaspot.online/data/ https://wildlife.broknowsaspot.online/ https://surf.broknowsaspot.online/ https://slots.broknowsaspot.online/ https://broknowsaspot.online/ https://trails.broknowsaspot.online/api/rpc/wildlife_stats https://trails.broknowsaspot.online/api/rpc/data_stats; do
  c="$(curl -s -m 40 -o /dev/null -w '%{http_code}' "$u" || true)"; if [ "$c" = 200 ]; then echo "ok   $u"; else echo "FAIL $u ($c)"; FAIL=1; fi
done
if [ "$MODE" = "--db" ]; then
  LIVE="$(curl -s -m 40 https://trails.broknowsaspot.online/api/rpc/areas | python3 -I -c 'import json,sys;d=json.load(sys.stdin);print(sum(r["trails"] for r in d),len({r["country"] for r in d}))' || true)"
  if [ "$LIVE" = "$WANT $WANTC" ]; then echo "ok   live serves $WANT trails in $WANTC countries"; else echo "FAIL live serves '$LIVE', expected '$WANT $WANTC'"; FAIL=1; fi
fi
if [ "$FAIL" = 0 ]; then echo "POST-DEPLOY CHECKS PASSED"; else echo "POST-DEPLOY CHECKS FAILED: see the lines above; deploy.sh <host> --rollback restores the previous database"; exit 1; fi
