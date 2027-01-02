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

# Pulse depends on Vein, and Blood allows a file:// URL below the first level only when asked.
export BLOOD_PKG_ALLOW_LOCAL=1

cd "$repo"
blood build vein_cli.main -o "$work/vein"
version=$("$work/vein" version | cut -d' ' -f2)

# A one-commit copy of the working tree, tagged as the release, stands in for GitHub.
mkdir "$work/origin"
git ls-files -co --exclude-standard | while read -r file; do
  if [ -f "$file" ]; then mkdir -p "$work/origin/$(dirname "$file")" && cp "$file" "$work/origin/$file"; fi
done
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
../vein g job send_note product_id:int 'note:str?'
../vein g job tidy
../vein g mail arrival product_id:int
../vein g mail supplier greeting reminder
../vein g scaffold member name:str avatar:attachment photos:attachments
../vein g migration add_sku_to_products 'sku:str?:index'
../vein g migration count_things 'CREATE VIEW totals AS SELECT count(*) AS n FROM products' 'DROP VIEW totals'
blood pkg lock
# What a person would add: a job that does something, one that repeats, and a seed.
sed 's|let _job = run.job<SendNote>()?|let job = run.job<SendNote>()?\n    if job.product_id == 13 { fail vein_pulse.Failure.Stop { why: "unlucky" } }\n    let _ = sql"UPDATE products SET notes = ${job.note} WHERE id = ${job.product_id}".exec()?|' jobs/send_note.blood > job.tmp
mv job.tmp jobs/send_note.blood
sed 's|-> Vec<vein_pulse.Repeat> { \[|&vein_pulse.cron("0 3 * * *", Tidy {}), |' jobs.blood > jobs.tmp
mv jobs.tmp jobs.blood
# More places for files. An app with many layers once didn't build, and only "blood build" noticed.
awk '/vein:services/ { for (i = 1; i <= 6; i++) print "                vein_storage.Disk(\"more" i "\", \"storage/more" i "\"),"; print "                vein_storage.Mirror(\"both\", \"local\", [\"more1\"]), vein_storage.Mirror(\"all\", \"local\", [\"more1\", \"more2\"])," } { print }' main.blood > main.tmp
mv main.tmp main.blood
grep -q more6 main.blood || fail "main.blood has no place for services"
# Direct uploads are off until the app wants them.
sed 's|vein_storage.draw(mut r)|vein_storage.draw(mut r, direct: true)|' routes.blood > routes.tmp
mv routes.tmp routes.blood
awk '{ print } /let product = vein.create/ { print "    for id in [product.id, 13] { let _ = vein_pulse.later(shop.SendNote { product_id: id, note: .Some(\"from a job\") })? }"; print "    let _ = vein_mail.later(shop.Arrival { product_id: product.id })?" }' controllers/products.blood > products.tmp
mv products.tmp controllers/products.blood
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

MAIL_URL=folder:mails MAIL_PREVIEWS=true PORT=$port PROCESSES=2 WORKERS=2 ./shop-server 2>"$work/log" &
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
until curl -sS "http://127.0.0.1:$port/products/1" | grep -q 'from a job'; do
  tries=$((tries + 1))
  [ "$tries" -lt 100 ] || fail "the job never ran: $(cat "$work/log")"
  sleep 0.1
done
echo "ok: a job ran in the server"
tries=0
until grep -qs '^To: to@example.com' mails/*.eml; do
  tries=$((tries + 1))
  [ "$tries" -lt 100 ] || fail "the mail was never sent: $(cat "$work/log")"
  sleep 0.1
done
echo "ok: a mail was sent"
expect 200 GET /vein/mails
grep -q supplier_reminder "$work/body" || fail "no preview: $(cat "$work/body")"
expect 200 GET /vein/mails/examples/weekly_report
expect 200 GET /vein/mails/examples/sale/page
grep -q "data:image/png" "$work/body" || fail "the drawings of the sale are missing"
./shop-server jobs:failed | grep -q '13.*unlucky' || fail "jobs:failed: $(./shop-server jobs:failed)"
[ "$(./shop-server jobs:discard all)" = "1 job(s) deleted" ] || fail "jobs:discard"
./shop-server jobs:repeats | grep -q 'tidy.*0 3' || fail "jobs:repeats"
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

# Files: a form with a picture, its link, a part of it, a small version, and a direct upload.
printf 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==' | base64 -d > "$work/dot.png"
got=$(curl -sS -o "$work/body" -w '%{http_code}' "http://127.0.0.1:$port/members" -F 'member[name]=Ada' -F "member[avatar]=@$work/dot.png" -F "member[photos][]=@$work/dot.png" -F "member[photos][]=@$work/dot.png")
[ "$got" = 201 ] || fail "an upload answered $got: $(cat "$work/body")"
avatar=$(sed 's/.*"avatar":"\([^"]*\)".*/\1/' "$work/body")
curl -sSL -o "$work/back.png" "http://127.0.0.1:$port$avatar"
cmp "$work/dot.png" "$work/back.png" || fail "the picture came back changed"
part=$(curl -sSL -r 1-3 "http://127.0.0.1:$port$avatar")
[ "$part" = PNG ] || fail "a part of the picture is $part"
echo "ok: a picture was uploaded and came back"
sum=$(openssl dgst -md5 -binary "$work/dot.png" | base64)
size=$(wc -c < "$work/dot.png" | tr -d ' ')
expect 201 POST /storage/direct_uploads "{\"blob\":{\"filename\":\"dot.png\",\"content_type\":\"image/png\",\"byte_size\":$size,\"checksum\":\"$sum\"}}"
signed=$(sed 's/.*"signed_id":"\([^"]*\)".*/\1/' "$work/body")
target=$(sed 's/.*"direct_upload":{"url":"\([^"]*\)".*/\1/' "$work/body")
case $target in http*) ;; *) target="http://127.0.0.1:$port$target" ;; esac
got=$(curl -sS -o "$work/put" -w '%{http_code}' -X PUT -H 'Content-Type: image/png' --data-binary "@$work/dot.png" "$target")
[ "$got" = 204 ] || fail "a direct upload answered $got: $(cat "$work/put")"
expect 200 PATCH /members/1 "{\"avatar\":\"$signed\"}"
expect 422 PATCH /members/1 '{"avatar":"made-up"}'
expect 200 PATCH /members/1 '{"photos":null}'
grep -q '"photos":\[\]' "$work/body" || fail "null left photos: $(cat "$work/body")"
expect 204 DELETE /members/1
tries=0
while [ -n "$(find storage -type f ! -name '.secret*')" ]; do
  tries=$((tries + 1))
  [ "$tries" -lt 100 ] || fail "files were left behind: $(find storage -type f) $(cat "$work/log")"
  sleep 0.1
done
echo "ok: the files went with their record"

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

# Jobs in a process of their own, with the server running none.
./shop-server jobs:pause default
PROCESSES=1 ./shop-server jobs 2>"$work/jobs" &
server=$!
sleep 1
kill -0 "$server" || fail "the jobs process ended: $(cat "$work/jobs")"
./shop-server jobs:status | grep -q 'default.*paused' || fail "jobs:status"
./shop-server jobs:resume default
kill -TERM "$server"
wait "$server" || fail "the jobs process didn't stop cleanly: $(cat "$work/jobs")"
server=
echo "ok: jobs in a process of their own"
echo "e2e: passed"
