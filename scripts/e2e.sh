#!/bin/sh
# Does what a new user does, against this checkout instead of the published release: creates a
# project outside the repository, scaffolds it, resolves Vein by Git tag, then checks, tests,
# migrates, serves and calls it, and kills a server process to see it replaced. Needs blood, git and
# curl. Usage: scripts/e2e.sh [PORT]
#
# On PostgreSQL instead of SQLite: DATABASE_URL=postgres://... scripts/e2e.sh [PORT]. The database
# must be empty.
set -eu

port=${1:-38499}
repo=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d "${TMPDIR:-/tmp}/vein-e2e.XXXXXX")
server=
cleanup() {
  if [ -n "$server" ]; then kill "$server" 2>/dev/null || true; fi
  rm -rf "$work"
}
trap cleanup EXIT
trap 'exit 1' INT TERM

fail() { echo "e2e: $*" >&2; exit 1; }

# expect STATUS METHOD PATH [BODY]
expect() {
  want=$1 method=$2 path=$3
  shift 3
  if [ $# -gt 0 ]; then
    got=$(curl -sS -o "$work/body" -w '%{http_code}' -X "$method" "http://127.0.0.1:$port$path" -d "$1")
  else
    got=$(curl -sS -o "$work/body" -w '%{http_code}' -X "$method" "http://127.0.0.1:$port$path")
  fi
  [ "$got" = "$want" ] || fail "$method $path answered $got, not $want: $(cat "$work/body")"
  echo "ok: $method $path $got"
}

cd "$repo"
blood build vein_cli.main -o "$work/vein"
version=$("$work/vein" version | cut -d' ' -f2)

# A one-commit copy of the working tree, tagged as the release, stands in for GitHub.
mkdir "$work/origin"
cp -R vein "$work/origin/vein"
git -C "$work/origin" init -q
git -C "$work/origin" add -A
git -C "$work/origin" -c user.name=e2e -c user.email=e2e@example.invalid -c commit.gpgsign=false commit -qm "vein $version"
git -C "$work/origin" -c tag.gpgsign=false tag "v$version"

cd "$work"
if [ -n "${DATABASE_URL:-}" ]; then ./vein new shop --postgres; else ./vein new shop; fi
cd shop
sed "s|https://github.com/akhil-gautam/vein.git|file://$work/origin|" package.blood > package.tmp
mv package.tmp package.blood
grep -q "file://$work/origin" package.blood || fail "package.blood has no Vein URL to replace"
blood pkg lock
../vein g scaffold product name:str price:int 'notes:str?' active:bool weight:float
../vein g scaffold review product:references stars:int body:str
../vein g model supplier name:str
../vein g controller pages about contact
../vein g scaffold event 'name:str:unique' 'state:enum(draft,open)' 'tags:str[]' 'price:decimal?' on:date starts_at:datetime meta:json --uuid
../vein g scaffold seat event:references label:str
../vein g migration add_sku_to_products 'sku:str?:index'
../vein g migration count_things 'CREATE VIEW totals AS SELECT count(*) AS n FROM products' 'DROP VIEW totals'
# What a person would add: a seed.
awk '{ print } /fn routes\(mut r/ { print "\n    fn migrating(version: i64, statement: str) -> Vec<str> { [\"CREATE TABLE IF NOT EXISTS before_$version (id integer)\", statement.clone()] }\n\n    fn seed() fails { vein.Error, sql.Error } {\n        let supplier = vein.Model.blank<Supplier>()\n        supplier.name = \"Acme\"\n        let _ = vein.find_or_create(vein.from<Supplier>().where_eq(\"name\", \"Acme\"), supplier)?\n    }" }' main.blood > main.tmp
mv main.tmp main.blood
blood check
blood test
# Advice is fine: a new controller declares services that its first real action will use.
blood lint > "$work/lint" 2>&1 || true
if grep "warning lint" "$work/lint"; then fail "generated code has lint warnings"; fi
blood build shop.main -o ./shop-server

if ./shop-server 2>"$work/refused"; then fail "served with pending migrations"; fi
grep -q "pending migration" "$work/refused" || fail "wrong refusal: $(cat "$work/refused")"
./shop-server db:migrate 2>"$work/progress" || fail "db:migrate: $(cat "$work/progress")"
grep -q 'create_products: migrated in [0-9]* ms' "$work/progress" || fail "no progress: $(cat "$work/progress")"
./shop-server db:schema | grep -q '^before_' || fail "the app's own statement didn't run"
[ "$(./shop-server db:migrate)" = "0 migration(s) applied" ] || fail "migrated twice"
[ "$(./shop-server db:rollback 3)" = "3 migration(s) undone" ] || fail "rollback"
./shop-server db:status | grep -q '^down .*count_things' || fail "db:status doesn't show the rollback"
[ "$(./shop-server db:migrate)" = "3 migration(s) applied" ] || fail "migrating again"
./shop-server db:redo
last=$(./shop-server db:version)
./shop-server db:down "$last"
./shop-server db:status | grep -q '^down .*count_things' || fail "db:down"
./shop-server db:up "$last"
if ./shop-server db:status | grep '^down '; then fail "db:up"; fi
./shop-server db:prepare
./shop-server db:seed
./shop-server db:seed
./shop-server db:status
./shop-server db:version
./shop-server db:schema | grep -q '^products' || fail "db:schema"
./shop-server db:dump structure.sql
grep -q 'CREATE TABLE "*products' structure.sql || fail "db:dump"
if ./shop-server db:load structure.sql 2>/dev/null; then fail "db:load filled a database that has tables"; fi
if [ -z "${DATABASE_URL:-}" ]; then
  DATABASE_PATH=loaded.db ./shop-server db:load structure.sql
  [ "$(DATABASE_PATH=loaded.db ./shop-server db:migrate)" = "0 migration(s) applied" ] || fail "db:load"
fi
./shop-server routes

PORT=$port PROCESSES=2 WORKERS=2 ./shop-server 2>"$work/log" &
server=$!
until_up() {
  tries=0
  until curl -sS -o /dev/null "http://127.0.0.1:$port/up" 2>/dev/null; do
    tries=$((tries + 1))
    [ "$tries" -lt 50 ] || fail "the server never answered: $(cat "$work/log")"
    sleep 0.2
  done
}
until_up
expect 201 POST /products '{"name":"Lamp","price":40,"active":true,"weight":1.5}'
expect 200 GET /products/1
expect 200 PATCH /products/1 '{"product":{"price":45}}'
expect 422 POST /products '{"name":"","price":"free"}'
expect 201 POST /reviews '{"product_id":1,"stars":5,"body":"Bright"}'
expect 409 POST /reviews '{"product_id":9,"stars":5,"body":"Lost"}'
expect 409 DELETE /products/1
expect 200 GET '/products?sort=-created_at&per_page=1'
expect 200 GET /pages/about
expect 204 DELETE /reviews/1
expect 204 DELETE /products/1
expect 404 GET /products/1
expect 404 GET /nope
expect 404 GET /products/abc
expect 201 POST /events '{"name":"Launch","state":"open","tags":["a","b,c"],"price":"19.90","on":"2027-03-01","starts_at":"2027-03-01T10:00:00+01:00","meta":{"room":4}}'
grep -q '"state":"open".*"b,c".*"price":"19.90*".*"2027-03-01T09:00:00' "$work/body" || fail "an event came back changed: $(cat "$work/body")"
event=$(sed 's/.*"id":"\([0-9a-f-]*\)".*/\1/' "$work/body")
expect 200 GET "/events/$event"
expect 404 GET /events/7
expect 422 POST /events '{"name":"Launch","state":"closed","tags":"a","on":"2027-02-30","starts_at":"soon","meta":1}'
expect 201 POST /seats "{\"event_id\":\"$event\",\"label\":\"A1\"}"
expect 409 DELETE "/events/$event"

crashed=$(pgrep -P "$server" | head -n 1)
[ -n "$crashed" ] || fail "the supervisor has no processes"
kill -KILL "$crashed"
sleep 1
until_up
[ "$(pgrep -P "$server" | wc -l | tr -d ' ')" = 2 ] || fail "the crashed process wasn't replaced: $(cat "$work/log")"
if pgrep -P "$server" | grep -qx "$crashed"; then fail "the crashed process is still there"; fi
echo "ok: a killed process was replaced"

kill -TERM "$server"
wait "$server" || fail "the server didn't stop cleanly"
server=
echo "e2e: passed"
