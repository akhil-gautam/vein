#!/bin/sh
# Does what a new user does, against this checkout instead of the published release: creates a
# project outside the repository, scaffolds it, resolves Vein by Git tag, then checks, tests,
# migrates, serves and calls it. Needs blood, git and curl. Usage: scripts/e2e.sh [PORT]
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
./vein new shop
cd shop
sed "s|https://github.com/akhil-gautam/vein.git|file://$work/origin|" package.blood > package.tmp
mv package.tmp package.blood
grep -q "file://$work/origin" package.blood || fail "package.blood has no Vein URL to replace"
blood pkg lock
../vein g scaffold product name:str price:int 'notes:str?' active:bool weight:float
../vein g scaffold review product:references stars:int body:str
../vein g model supplier name:str
../vein g controller pages about contact
../vein g migration add_sku_to_products 'ALTER TABLE products ADD COLUMN sku TEXT'
blood check
blood test
blood build shop.main -o ./shop-server

if ./shop-server 2>"$work/refused"; then fail "served with pending migrations"; fi
grep -q "pending migration" "$work/refused" || fail "wrong refusal: $(cat "$work/refused")"
./shop-server db:migrate
./shop-server db:status
./shop-server routes

PORT=$port ./shop-server 2>"$work/log" &
server=$!
tries=0
until curl -sS -o /dev/null "http://127.0.0.1:$port/up" 2>/dev/null; do
  tries=$((tries + 1))
  [ "$tries" -lt 50 ] || fail "the server never answered: $(cat "$work/log")"
  sleep 0.2
done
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
kill -TERM "$server"
wait "$server" || fail "the server didn't stop cleanly"
server=
echo "e2e: passed"
