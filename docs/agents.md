# Vein reference for AI agents

The API of Vein 0.4.0, a Rails-like framework for JSON REST APIs in Blood 0.0.30. It's enough to build an app without reading Vein's source. For what each ActiveRecord feature becomes, see [activerecord.md](activerecord.md).

Blood is a new language and Vein a new framework. Your training data probably has neither, so don't fill gaps from Rust, Ruby or Rails. If something isn't here, look it up:

```sh
blood guide                    # the language in one page; `blood guide list` for more
blood show vein.Ctx.paginate   # source of any symbol: vein.*, http.*, sql.*, std.*
blood map 'vein.*' --sig       # every signature
```

## Working loop

1. Generate first: `vein g scaffold|model|controller|job|mail|storage|migration`. It keeps routes, dispatch and migrations in step.
2. Edit the generated files.
3. `blood check`, then `blood test`, then `blood lint`. Fix the first error first: later ones are often caused by it.
4. For a live check: `blood run APP.main -- db:migrate`, then `PORT=4000 blood run APP.main` in the background, `curl`, and stop it. A running server doesn't reload code.

Run every command in the project's top folder, the one with `package.blood`.

## Project layout

In the examples, the app is `blog`. Its namespace is the package name.

| File | Namespace | Holds |
|---|---|---|
| `package.blood` | | dependencies and their capabilities |
| `main.blood` | `blog` | `layer App: vein.Application`, `fn main` |
| `routes.blood` | `blog` | `fn draw(mut r: vein.Routes)` |
| `models/post.blood` | `blog` | `struct Post`, `impl vein.Model for Post` |
| `controllers/posts.blood` | `blog.posts` | `fn call(c: vein.Ctx)`, one function per action |
| `db/migrations.blood` | `blog` | `fn migrations() -> Vec<vein.Migration>` |
| `tests/posts_tests.blood` | `blog.posts` | request tests |
| `tests/fakes.blood` | `blog` | `bundle Fakes`: the clock, log and so on for tests |
| `jobs.blood`, `jobs/NAME.blood` | `blog` | with jobs: `layer Work: vein_pulse.Jobs`, one struct and function per job |
| `mails.blood`, `mails/NAME.blood` | `blog` | with mail: `layer Letters: vein_mail.Mails`, one struct and function per mail |
| `storage.blood` | `blog` | with files: `fn storage() -> vein_storage.Config` |

There are no imports. Use full names from other namespaces: `blog.Post`, `vein.find`, `http.Response`.

## CLI

```text
vein new APP [--postgres]
vein g scaffold NAME [FIELD ...] [--uuid]    model, migration, controller, routes, dispatch, test
vein g model NAME [FIELD ...] [--uuid]       model, migration
vein g controller NAME [ACTION ...]          controller with GET /NAME/ACTION routes
vein g job NAME [FIELD ...]                  background job, test; the first also adds Pulse
vein g mail NAME [FIELD ...]                 mail, preview, test; the first also adds Capillary and Pulse
vein g mail MODEL NAME NAME ...              several about a model: MODEL_NAME, each with MODEL_id
vein g storage                               file storage; a field of type attachment does it too
vein g migration add_X_to_TABLE FIELD ...    add columns; also remove_X_from_TABLE
vein g migration NAME "SQL" ["UNDO SQL"]
vein version

FIELD is name:type
types:   str int float decimal bool date time datetime uuid json binary enum(draft,live) references attachment attachments
after:   ? optional, [] array: 'subtitle:str?' 'tags:str[]'
options: email:str:unique sku:str:index

blood run APP.main -- server|routes
blood run APP.main -- db:migrate [VERSION]|db:rollback [STEPS]|db:redo [STEPS]|db:up VERSION|db:down VERSION
blood run APP.main -- db:prepare|db:seed|db:status|db:version|db:schema|db:dump [FILE]|db:load FILE
```

After the first job, mail or file: `blood pkg lock`, then `db:migrate`. `blood run APP.main -- jobs|jobs:status|jobs:failed|jobs:retry ID|jobs:discard ID|jobs:pause QUEUE|jobs:resume QUEUE|jobs:repeats`.

`references` adds `NAME_id` with a foreign key to the plural table, which an earlier migration must create, and the association function. Quote fields that contain `?`, `[]` or `()`. The generators insert above the comments that start with `// vein:`: keep them.

## Routes

```blood
pub fn draw(mut r: vein.Routes) {
    r.resources("posts")                                    // index create show update destroy
    r.resources("tags", only: ["index"])                    // or except: [...]
    r.get("/about", "pages#about")                          // get post put patch delete
    r.namespace("/api/v1") { mut r => r.resources("users") }
    r.nested("posts", "post_id") { mut r => r.resources("comments", only: ["index", "create"]) }
    // vein:routes
}
```

- `resources("posts")`: `GET /posts` index, `POST /posts` create, `GET /posts/{id}` show, `PATCH` and `PUT /posts/{id}` update, `DELETE /posts/{id}` destroy.
- `namespace` changes only the path, not the controller name.
- `nested("posts", "post_id")` prefixes `/posts/{post_id}`.
- `GET /up` is built in. Don't draw it.
- Every controller needs an arm in `App.call` in `main.blood`: `"posts" => blog.posts.call(c)?,`.

## Controller

```blood
namespace blog.posts

pub fn call(c: vein.Ctx) -> http.Response needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    match c.action {
        "index" => {
            let order = c.sort(["title", "created_at"], "-created_at")?
            c.paginate(vein.from<blog.Post>().order(order))?
        },
        "show" => c.render(200, vein.find<blog.Post>(c.id()?)?),
        "create" => {
            let p = c.params("post")?
            let post = vein.create(vein.build<blog.Post>(mut p)?)?
            c.created(post, post.id)
        },
        "update" => {
            let post = vein.find<blog.Post>(c.id()?)?
            let edited = post.clone()
            let p = c.params("post")?
            vein.assign(mut edited, mut p)?
            c.render(200, vein.update(post, edited)?)
        },
        "destroy" => {
            vein.destroy<blog.Post>(c.id()?)?
            c.no_content()
        },
        _ => fail c.no_action(),
    }
}
```

`vein.Ctx`:

```blood
c.controller: str    c.action: str    c.request: http.Request
c.param(name: str) -> Option<str>                                  // path parameter
c.id(name: str = "id") -> vein.Key fails { vein.Error }            // for find, destroy and so on; an id of the wrong kind is 404
c.query(name: str) -> Option<str>                                  // decoded query value
c.params(root: str = "") -> vein.Params fails { vein.Error }       // body, wrapped in {root: ..} or not
c.page() -> vein.Page fails { vein.Error }                         // .number .size
c.sort(allowed: [str], default: str) -> str fails { vein.Error }   // "title" or "-title"
c.require_token(expected: str) fails { vein.Error }                // Bearer token, else 401
c.render(status: u16, value) -> http.Response                      // value: anything with std.Json
c.created(value, id) -> http.Response                              // 201 + Location; id: i64, Uuid or str
c.no_content() -> http.Response                                    // 204
c.paginate(move rows: vein.Relation<T>) -> http.Response
    needs { sql.Db } fails { vein.Error, sql.Error }               // X-Total-Count + Link, first 10,000 rows
c.list(move rows: vein.Relation<T>) -> http.Response               // pages without a total: one query, quickest
    needs { sql.Db } fails { vein.Error, sql.Error }               // Link: rel="prev" and rel="next"
c.paginate_by_id(move rows: vein.Relation<T>) -> http.Response     // ?after=ID, any length; no .order
    needs { sql.Db } fails { vein.Error, sql.Error }               // Link: rel="next"
c.no_action() -> vein.Error
response.with_header(name, value) -> http.Response
```

`page` and `per_page` default to 1 and 25; `per_page` is capped at 100. `paginate` answers 400 past 10,000 rows; `c.paginate(rows, 50_000)?` sets another limit. Every column passed to `sort` needs an index.

## Model

```blood
namespace blog

@derive(sql.Table, sql.Params, std.Json, Eq, Show)
@sql.Table(name: "posts")
pub struct Post {
    pub id: i64,                       // or vein.Uuid, or str
    pub author_id: i64,
    pub title: str,
    pub subtitle: Option<str>,
    pub created_at: vein.DateTime,
    pub updated_at: vein.DateTime,
}

pub fn Post.author() -> vein.BelongsTo<Post, Author> { vein.belongs_to("author_id") }

impl vein.Model for Post {
    fn blank() -> Post {
        Post { id: 0, author_id: 0, title: "", subtitle: .None, created_at: vein.DateTime.blank(), updated_at: vein.DateTime.blank() }
    }

    fn assign(mut post: Post, mut p: vein.Params) {
        p.set("title", mut post.title)
        p.set("subtitle", mut post.subtitle)
    }

    fn validate(post: Post, mut errors: vein.Errors) {
        errors.presence("title", post.title)
    }
}
```

- Field names equal column names. Vein sets `created_at` and `updated_at`: never assign them.
- `assign` lists what a request may set. Leave out ids, owners, roles and anything taken from the path.
- `render(200, post)` sends every field. For private columns, render another struct with `@derive(std.Json)`.

### Field types

`str i64 i32 f64 bool`, `Option` of any, and:

| Blood | PostgreSQL | Make one |
|---|---|---|
| `vein.DateTime`, `vein.Date`, `vein.Time` | `timestamptz`, `date`, `time` | `.now()`, `.today()`, `.parse(text) -> Option`, `Date.of(2026, 12, 31) -> Option`, `.plus(seconds or days)` |
| `vein.Decimal` | `numeric`, exact | `.parse("9.50") -> Option`, `.from_i64(n)`, `.from_cents(n)`, `.add .sub .mul .round(2)` |
| `vein.Uuid` | `uuid` | `.nil()` for a new key, `.random()?`, `.ordered()?`, `.parse(text) -> Option` |
| `vein.Json` | `jsonb` | `.empty()`, `.of(value)`, `.parse(text) -> Option`, `.get("k")`, `.set("k", v)`, `.decode<T>()` |
| `vein.Array<T>` | `T[]` | `vein.Array.of(["a"])`, read `.items` |
| `vein.Range<T>` | `daterange`, `tstzrange`, ... | `.of(from, to)`, `.through(from, to)`, `.since(from)` |
| `vein.Interval`, `vein.Binary`, `vein.Hstore` | `interval`, `bytea`, `hstore` | |
| an enum with `@derive(vein.Enum, Copy, Eq)` | enum type or `text` | `Status.InPrint` is `in_print` in SQL and JSON |
| `vein.Password` | `text` | `.none()`, `.hash(text)?`, `.matches(text)`. JSON and logs show `[FILTERED]` |
| `vein.Encrypted` | `text` | `cipher.encrypt("table.column", text)?`, `cipher.decrypt("table.column", value)?` |

Everything else PostgreSQL has (`inet`, `money`, `point`, ...) is a `str`. Your own type: `@derive(vein.Column)` and `impl vein.Scalar` with `write`, `read` and `expected`.

### Validation

```blood
errors.presence(field, str)                             errors.absence(field, str)
errors.required(field, option)                          errors.length(field, str, min: 2, max: 80)
errors.range(field, i64, min: 1, max: 5)                errors.compare(field, a, .Less, b)   // .AtMost .Equal .Other .AtLeast .Greater
errors.inclusion(field, str, ["a", "b"])                errors.exclusion(field, str, ["admin"])
errors.email(field, str)                                errors.odd(field, i64)   errors.even(field, i64)
errors.confirmation(field, str, again)                  errors.acceptance(field, bool)
errors.nested(field, record)                            errors.check(field, ok: bool, message)
errors.add(field, message)                              errors.add_base(message)
errors.add_kind(field, message, kind: "expired")        errors.is_kind(field, "blank") -> bool   errors.full_messages() -> Vec<str>
if post.subtitle is .Some(text) { errors.length("subtitle", text, max: 200) }
```

`min` and `max` are each optional. `validate` can't query the database. Translations: `vein.Translated(vein.Catalog.new().add("de", [("blank", "...")]))`, provided between `App` and `vein.Rack`.

### Optional functions of `vein.Model`

```blood
fn validate_new(r, mut errors)   fn validate_saved(r, mut errors)
fn unique() -> Vec<vein.Unique> { [vein.unique(["slug", "blog_id"])] }        // checked before a write: 422. Add a unique index too
fn before_validation(mut r)   fn before_save(mut r)   fn before_create(mut r)   fn before_update(mut r)
fn after_create(r) -> vein.Effects { vein.Effects.of([sql"INSERT INTO ..."]) }  // SQL that runs in the same transaction
fn after_update  fn after_save  fn before_destroy  fn after_destroy             // the same; vein.Effects.none() for nothing
fn dependents() -> Vec<vein.Dependent> { [vein.Dependent.delete(Comment.post())] }   // or .nullify, .restrict (409)
fn upkeep() -> Vec<vein.Upkeep> { [vein.Upkeep.count(Post.author(), "posts_count"), vein.Upkeep.touch(Post.author())] }
fn scope() -> Option<sql.Query> { .Some(sql"posts.deleted_at IS NULL") }        // default scope; vein.unscoped<T>() skips it
fn key() -> Vec<str> { ["hall", "number"] }                                     // key of several columns
fn generated() -> Vec<str> { ["slug"] }                                         // columns the database fills in
```

Write the types of `r` and `errors` as in `validate`. A column `lock_version: i64` turns on optimistic locking: a stale `update`, `save` or `destroy_record` answers 409.

### Reading and writing

Writes need `{ sql.Db, std.sys.Clock }`, reads `{ sql.Db }`. They fail with `{ vein.Error, sql.Error }`.

```blood
vein.key(x) -> vein.Key                          // from an i64, vein.Uuid or str. c.id()? is one already
vein.build<T>(mut p)? -> T                       // from a request: validated, unsaved
vein.assign(mut record, mut p)?                  // apply a request, then validate
vein.validate(record)?
vein.create(record)? -> T
vein.update(before, after)? -> T                 // writes the columns that differ. Prefer it to save
vein.save(record)? -> T                          // writes every column
vein.destroy<T>(key)?   vein.destroy_record(record)?   vein.destroy_all(query)? -> i64   // with callbacks and dependents
vein.delete<T>(key)?                             // the row only
vein.find<T>(key)? -> T                          // 404 when missing
vein.find_many<T>([key])? -> Vec<T>              // 404 when one is missing
vein.find_keyed<T>([key, key])? -> T             // a key of several columns
vein.find_keyed<T>(c.keys<T>()?)?                // the same from a URL such as /seats/1_12. vein.url_key(record)? writes it
vein.from<T>().where_in_keys(["a", "b"], [[key, key], [key, key]])?   // rows by several columns together
vein.find_locked<T>(key)? -> T                   // FOR UPDATE, in a transaction
vein.find_by<T, V>("column", value)? -> Option<T>
vein.all<T>()? -> Vec<T>
vein.find_or_create(query, record)?   vein.create_or_find(record, query)?   vein.find_or_build(query, record)?
vein.increment<T>(key, "column", 1)?   vein.toggle<T>(key, "column")?   vein.touch<T>(key)?
vein.update_column<T, V>(key, "column", value)?  // no validation, no callbacks
vein.insert_all([records])? -> Vec<T>            // one statement, no validation, no callbacks
vein.upsert_all([records], vein.Conflicts { unique_by: ["id"], update: ["name"] })? -> Vec<T>
vein.changed(before, after)? -> Vec<str>         // columns that differ. vein.changes has .column .from .to
vein.reset_count(key, Comment.post(), "comments_count")?
```

- Use what `create`, `update` and `save` return. The argument isn't changed.
- A record from code: `blog.Post { title: "Hi", ..vein.Model.blank<blog.Post>() }`.

Body values without a model: `p.get<str>("email") -> Option<str>`, `p.has("email") -> bool`, `p.object("address")? -> Option<vein.Params>`, `p.list("items")? -> Vec<vein.Params>`.

## Associations

One function per foreign key, on the model that has it. It serves both directions:

```blood
pub fn Comment.post() -> vein.BelongsTo<Comment, Post> { vein.belongs_to("post_id") }

vein.parent(comment, Comment.post())? -> Option<Post>
vein.children(post, Comment.post())? -> vein.Relation<Comment>     // .order(..).all()?
vein.child(post, Comment.post())? -> Option<Comment>               // has_one
vein.children_of(posts_query, Comment.post())                      // queries, for going through a table
vein.parents_of(labels_query, Label.topic())
let posts = vein.load_parents(comments, Comment.post())?           // one query for many: posts.of(comment) -> Option<Post>
let theirs = vein.load_children(posts, Comment.post(), vein.from<Comment>())?   // theirs.of(post) -> Vec<Comment>. A 4th argument, 3, loads the first 3 of each
```

Variants: `vein.belongs_to_any("subject", "Post")` (polymorphic: columns `subject_type`, `subject_id`), `.references("code")` for another key, `.and_by("shop_id", "shop_id")` for a second column. On those two, give the types: `vein.belongs_to<Line, Order>("number").references("number")`.

Never call `vein.parent` in a loop: use `load_parents`.

## Queries

```blood
vein.from<blog.Post>()
    .where_eq("published", true)       // where_not where_gt where_gte where_lt where_lte where_between(c, a, b)
    .where_in("status", ["a", "b"])    // where_not_in where_null(c) where_present(c)
    .where_contains_text("title", q)   // ignores case. where_starts_with(c, text) does not
    .where_contains("tags", array)     // @>. where_within <@, where_overlaps &&, where_matches(c, text, "english")
    .where(sql"views > $minimum")
    .order("-created_at")              // reorder reverse_order in_order_of(c, [..]) unordered order_by(sql, sql)
    .limit(10).offset(20).distinct()   // distinct_on(c) group(c) having(sql"..")
    .lock()                            // .lock(.SkipLocked), .Share, .NoKeyUpdate; in a transaction
```

- **Combine:** `.or(query)`, `.merge(query)`, `.invert()`, `.none()`, `.unfiltered_by("column")`, `.unfiltered()`, `.union(q)`, `.union_all(q)`, `.intersect(q)`, `.except(q)`, `.with("name", sql)`, `.with_recursive("name", sql)`, `.from_query(sql)`.
- **Join:** `.joins(Post.author())`, `.left_joins(..)`, `.joins_children(Comment.post())`, `.left_joins_children(..)`, `.with_children(..)` (has any), `.without_children(..)` (has none), `.join(sql"JOIN ...")`. Then name columns with their table: `"authors.name"`.
- **Rows:** `.all()? .first()? .last()? .take()?` (`Option`), `.first_or_fail()?` (404), `.sole()?`, `.ids()?`.
- **Columns:** `.pluck("title")?`, `.pluck_two("id", "title")?`, `.pick("title")?`, `.select(sql"author_id, count(*) AS n")?` into your struct with `@derive(sql.Row)`. Give the result a type: `let titles: Vec<str> = ...`.
- **Numbers:** `.count()? .exists()? .many()? .count_distinct("c")? .tally("status")?`, and `.sum("c")? .average .minimum .maximum`, which return an `Option` whose type you give.
- **Large tables:** `let b = query.batches(500)`, then `while b.next()? is .Some(rows) { }`.
- **Writes:** `.update_all(sql"views = views + 1")?`, `.delete_all()?`, `.touch_all()?`.
- **Look:** `.to_sql()?`, `.explain()?`, `.explain(true)?` (runs it), `.annotate("note")`, `.optimizer_hint("SeqScan(posts)")`.

A query held in a variable is passed with `move`: `c.paginate(move rows)?`. A scope is a function returning `vein.Relation<Post>`.

Raw SQL, always with `sql"..."` so that `$value` is bound:

```blood
sql"UPDATE posts SET views = views + 1 WHERE id = $id".exec()?                       // i64, rows changed
sql"SELECT count(*) FROM posts".scalar<i64>()?
sql"SELECT product_id, sum(quantity) AS sold FROM orders GROUP BY product_id".query_as<Sales>()?   // Sales: @derive(sql.Row)
```

## Transactions

```blood
pub fn place(order: Order) -> Order needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    sql.tx_write { mut tx =>
        provide { sql.InTx(tx.id()) } { take_and_record(order)? }
    }?
}
```

`sql.InTx` is required, and the work must be in a separate function. Without it, `vein.create` waits on the open transaction and fails with `sql.Error.Busy` (503).

Requests run at the same time, so never read a number, check it and save the result: two requests can both take the last one. Check and change it in one statement, and fail when it changed no row:

```blood
let taken = sql"UPDATE products SET stock = stock - $n WHERE id = $id AND stock >= $n".exec()?
if taken == 0 { fail vein.Error.Conflict { detail: "Out of stock" } }
```

PostgreSQL only: `vein.advisory_lock("name")?` and `vein.try_advisory_lock("name")?` in a transaction, and `vein.notify("channel", "text")`, a query to run or return from a callback. `c.may_read_replica()` and the layer `vein.ReadYourWrites(2)` are for an app with a replica: see [databases.md](databases.md).

## Migrations

```blood
vein.migration(20270101000000, "create_posts", [
    vein.create_table("posts", [
        vein.id(),                                                    // or vein.uuid_id()
        vein.references("author_id", "authors").on_delete(.Cascade),  // column, foreign key, index; .Uuid as third argument
        vein.column("title", .Text),
        vein.column("slug", .Text).optional().unique(),
        vein.column("price", .Decimal { precision: 10, scale: 2 }).default("0").check("price >= 0"),
        vein.timestamps(),
    ]),
    vein.add_index(vein.index("posts", ["-created_at"])),
]),
```

- **Types:** `.Text .Varchar(n) .Int .Int4 .Int2 .Float .Decimal{..} .Bool .Date .Time .DateTime .Interval .Uuid .Json .Binary .Named("inet")`, `vein.array_of(.Text)`.
- **Columns** are `NOT NULL` unless `.optional()`. Also `.generated(sql) .comment(text) .collate(name)`.
- **Changes:** `add_column(table, column)`, `drop_column(table, column)`, `rename_column(table, from, to)`, `change_type(table, column, from, to, using)`, `change_default(table, column, from: "0", to: "1")`, `require_column`, `release_column`, `rename_table`, `drop_table(name, columns)`, `add_index`, `drop_index`, `add_foreign_key(vein.foreign_key(table, column, to))`, `add_check(table, name, sql)`, `add_unique(table, name, columns)`, `add_exclusion(table, name, clash: "..")`, `create_enum(name, values)`, `add_enum_value`, `create_view(name, sql)`, `create_materialized_view`, `enable_extension(name)`, `create_join_table(name, references, references)`, `create_table_keyed(name, key, columns)`, `execute(up, down)`, `execute_postgres(up, down)`, `only(.Sqlite, [changes])` for one of the two databases. All start with `vein.`.
- **An index:** `vein.index(table, columns).unique().named(n).using("gin").where(sql).include(columns).concurrently()`. `concurrently` needs `vein.migration(..).without_transaction()`.

Oldest first. Changes undo themselves. Index every column you filter or sort by. Never edit a migration that has run: `db:migrate` then stops. A new column takes five steps: migration, struct field, `blank`, `assign` if clients may set it, `validate` if it has rules.

## Errors

Stop an action with `fail`:

| `fail vein.Error...` | Status |
|---|---|
| `BadRequest { detail: "..." }` | 400 |
| `Unauthorized { detail: "..." }` | 401 |
| `Forbidden { detail: "..." }` | 403 |
| `NotFound { detail: "..." }` | 404 |
| `Conflict { detail: "..." }` | 409 |
| `Invalid { errors }` (a `vein.Errors`) | 422 |
| `Unavailable { detail: "..." }` | 503 |

Automatic: a `unique()` rule 422, a unique index or foreign key 409, other constraint 422, database busy or unreachable 503, other database error 500 with the cause only in the log. Bodies are `application/problem+json`: `{"status","title","detail","errors"?}`. The client sees `detail`.

## main.blood

```blood
pub layer App: vein.Application needs { sql.Db, std.sys.Clock } {
    fn routes(mut r: vein.Routes) { draw(mut r) }
    fn call(c: vein.Ctx) -> http.Response fails { vein.Error, sql.Error } {
        match c.controller {
            "posts" => blog.posts.call(c)?,
            // vein:controllers
            _ => fail c.no_action(),
        }
    }

    // Optional: what db:seed runs. Write it so that it can run twice.
    fn seed() fails { vein.Error, sql.Error } { }
    fn migrating(_version: i64, statement: str) -> Vec<str> { [statement.clone()] }   // optional: what db:migrate runs instead
}
```

`main` provides `std.sys.Host` and `std.tasks.PoolTasks`, then, in order: `vein.Log(.{})`, `sql.sqlite.Open(path, readers: vein.workers())` (or `vein.PatientNet, sql.pg.Open(pool)`), the file layers if any, `vein.Extension.None` (required), `Work, vein_pulse.Workers(..)` if it has jobs (with mail: `vein_mail.Deliver(vein_mail.from_env()), Letters(host, from)` before `vein.Extension.None`, and `Work, vein_mail.MailJobs, vein_pulse.Workers(..)`), `App`, `vein.Rack`, then middleware, and calls `vein.run(migrations())`. Optional: `vein.run(migrations(), vein.Config { port: 4000, public: true })`.

- Middleware goes after `vein.Rack`, and the last one listed sees a request first: `vein.Cors(move cors)`, `vein.RequestLog`.
- Settings: `vein.env("NAME", "default")` in `main`, passed as a layer parameter: `pub layer App(admin_token: str): vein.Application ...`, provided as `App(admin_token)`.
- Read from the environment by Vein: `PORT`, `HOST` (`0.0.0.0` for every interface), `PROCESSES`, `WORKERS`, and in the generated `main` `DATABASE_PATH`, or `DATABASE_URL` and `DATABASE_CA`.
- All workers share the layers, so one you write must be thread-safe: `std.sync.Atomic` or `std.sync.Mutex`, not a cell.
- An index out of bounds or an integer overflow ends the server process, not only the request. Check a number from a client before you calculate or index with it.

Custom middleware:

```blood
pub layer NoStore: http.App needs { http.App } {
    fn routes(mut b: http.RouterBuilder) fails { http.RouteConflict } { http.App.routes(mut b)? }
    fn handle(mut req: http.Request) -> http.Response {
        http.App.handle(mut req).with_header("Cache-Control", "no-store")
    }
}
```

## Background jobs

Package `vein_pulse`. Add it with `vein g job send_welcome user_id:int`. Jobs are rows in the app's database, and the server's processes run them.

```blood
@derive(std.Json)
pub struct SendWelcome { pub user_id: i64 }

impl vein_pulse.Job for SendWelcome {
    fn name() -> str { "send_welcome" }
    fn settings(_job: SendWelcome) -> vein_pulse.Settings { vein_pulse.Settings { attempts: 5, wait: .Growing } }
}

priv fn send_welcome(run: vein_pulse.Run) needs { sql.Db, std.sys.Clock } fails { vein_pulse.Failure, vein.Error, sql.Error } {
    let job = run.job<SendWelcome>()?
}
```

- In `Work.perform`: `"send_welcome" => send_welcome(run)?,`. Repeating, in `Work.repeats`: `[vein_pulse.cron("30 9 * * mon-fri", Cleanup {}), vein_pulse.every(300, Refresh {})]`, in UTC.
- Start: `vein_pulse.later(job)?` returns `Option<i64>`, so write `let _ =`. Options: `after: 3600`, `at: .Some(time)`, `queue: "mail"`, `priority: .Some(-5)`. Many: `later_all(jobs)?`. Here and now: `vein_pulse.now(job)?`.
- In a model's callback: `vein.Effects.of(vein_pulse.queries(SendWelcome { user_id: user.id }))`.
- `Settings`: `queue: "default"`, `priority: 0` (lowest first), `attempts: 1`, `wait: .Seconds(3)` or `.Growing`, `limit: .Some(vein_pulse.Limit { key: "import 7", to: 1, otherwise: .Wait })` or `.Drop`.
- Fail with `vein_pulse.again("why")` to try again, or `vein_pulse.Failure.Stop { why }` (failed at once), `.Discard { why }` (deleted), `.Retry { why, attempts, seconds }`. Any other failure counts one attempt.
- List pools in `Workers(.{ pools })`? Then `pool.max_size += vein_pulse.connections(pools)`.
- A job can run twice after a crash: make the second time harmless. Long ones: `run.step("import") { mut step => ... step.cursor() ... step.advance("$id")? }?`, with `mut run`.
- Tests: provide `blog.Work`, then `vein_pulse.work_off()?` runs what is due and returns how many; `vein_pulse.waiting<SendWelcome>()?`.
- `vein_pulse.counts()?`, `retry(id)?`, `retry_failed()?`, `discard(id)?`, `discard_failed()?`, `pause(queue)?`, `resume(queue)?`. Rows: `vein.from<vein_pulse.Entry>()`.

## Mail

Package `vein_mail`. Add it with `vein g mail welcome user_id:int`. Mails are sent by jobs.

```blood
@derive(std.Json)
pub struct Welcome { pub user_id: i64 }

impl vein_mail.Letter for Welcome { fn name() -> str { "welcome" } }   // optional: fn settings(_l: Welcome) -> vein_mail.Settings { vein_mail.Settings { priority: -5, attempts: 10, queue: "mail" } }

priv fn welcome(e: vein_mail.Envelope, host: str) -> vein_mail.Mail needs { sql.Db } fails { vein_mail.Undelivered, vein.Error, sql.Error } {
    let user = vein.find<User>(vein.key(e.letter<Welcome>()?.user_id))?
    vein_mail.Mail {
        to: [vein_mail.address(user.email, name: user.name.clone())],
        subject: "Welcome",
        body: [.Heading("Hello ${user.name}"), .Text("Your account is ready."), .Button("Open it", "$host/account")],
    }
}
```

- In `mails.blood`: `"welcome" => welcome(e, host)?,` in `Letters.write`, and `vein_mail.sample(Welcome { user_id: 1 }),` in `samples`. `defaults` has `from`, `reply_to`, `headers`, `theme`.
- Send: `let _ = vein_mail.later(Welcome { user_id: user.id })?`, in the transaction if there is one. Options: `after: 3600`, `at: .Some(time)`, `locale: "de"` (then `e.locale`). Many: `later_all(letters)?`. At once: `now(letter)?`. Without sending: `draft(letter)?`.
- `Mail` fields: `to`, `cc`, `bcc`, `reply_to`, `from: .Some(address)`, `subject`, `preview`, `body`, `html: .Some(html"..")` with `css`, `text`, `theme`, `attachments`, `headers: [("X-A", "b")]`, `unsubscribe`. HTML and plain text are both made from `body`.
- Parts: `.Title(s)` (very large), `.Heading(s)`, `.Subheading(s)`, `.Text(s)`, `.Small(s)`, `.Markdown(s)` (only your own text; `vein_mail.escape_markdown(name)`), `.Button(label, url)`, `.Code(s)`, `.Image(vein_mail.Image { src, alt, width })`, `.Table(vein_mail.Table { head, rows, total, numbers: [1] })`, `.Columns([[..], [..]])`, `.Box([..])`, `.Divider`, `.Space(20)`, `.Html(html"..")`.
- For reports and notices: `.Banner(title, line)`, `.Badge("Paid", .Good)` (`.Neutral .Info .Good .Warning .Bad`), `.Buttons([(label, url), ..])`, `.Facts([(label, value), ..])`, `.Stats([vein_mail.Stat { label, value, change: "+6%", tone: .Good }])` (at most 4), `.Bars(vein_mail.Bars { rows: [("Berlin", 48_200, "€ 48,200")], full: 0 })`, `.Steps(["Ordered", "Packed", "Delivered"], 1)`.
- Artwork: `src` of an `Image` may be an SVG itself (`<svg ..>`), and the mail gets a PNG. No text, CSS, blur, masks or radial gradients in it. Colours: `.Panel(vein_mail.Panel { color: "#15110f", ink: "", button: "#ffc01f", centered: true, above: .Some(image), below: .None, parts: [..] })`. Directly in `body` it reaches the edges, in `.Columns` it's a card. For HTML of your own: `vein_mail.draw("a.png", svg, width)?` gives an attachment with `.url()`.
- Whole mails to copy from: `vein_mail/examples/*.blood` (marketing: product_launch, sale, event_invitation, newsletter, year_in_review, welcome; business: invoice, order_shipped, weekly_report, approval_request, security_alert, incident_update, trip, contract_renewal). At most 3 short columns in a table, so that it fits on a phone.
- `vein_mail.Theme { name, url, logo, accent: "#0a6e5c", footer: [.Small("..")], locale, dark, font, width, radius }`. Colours only as `#rrggbb`.
- Files: `vein_mail.attach("a.pdf", bytes)`, and `vein_mail.inline("logo.png", bytes)` with `.url()` as `src` in `html".."`.
- Optional in `Letters`: `before_send(e, mut mail) -> bool`, `after_send(e, sent, answer)`, `refused(e, why)`. `vein_mail.redirect(mut mail, address)` for staging.
- `MAIL_URL`: `smtp://user:password@host:587`, `smtps://`, `ses://REGION`, `resend://KEY`, `sendgrid://KEY`, `postmark://TOKEN`, `mailgun://user:password@us`, `folder:mails`. Also `MAIL_FROM`, `APP_HOST`. `MAIL_PREVIEWS=true` shows all at `/vein/mails`, in development only.
- Your own way to send: a layer with `fn send(ready: vein_mail.Ready) -> str fails { vein_mail.Undelivered }`. Fail with `.Later { why }`, `.Never { why }` or `.Partly { answer, why: [..] }` (some recipients got it).
- Tests: provide `vein_mail.Post.Memory, blog.Letters("https://app.example", "from@example.com"), blog.Work, vein_mail.MailJobs` after the database, then `vein_pulse.work_off()?` and `vein_mail.Outbox.sent()[0].mail.subject`, or `vein_mail.Outbox.sent_to("ada@example.org")`.

## Files

Package `vein_storage`. Add it with `vein g scaffold user name:str avatar:attachment images:attachments`, or `vein g storage`.

```blood
impl vein_storage.HasFiles for User {
    fn files() -> Vec<vein_storage.Slot> {
        [
            vein_storage.one("avatar", types: ["image/*"], max_size: .Some(5_000_000), variants: [
                vein_storage.Named { name: "thumb", transform: vein_storage.Transform { resize: .Fill { w: 100, h: 100 } }, ahead: true },
            ]),
            vein_storage.many("images", max_files: .Some(20), service: "amazon"),
        ]
    }
}
// and in impl vein.Model for User, or its files stay when it's deleted:
fn before_destroy(user: User) -> vein.Effects { vein.Effects.of(vein_storage.gone(user)) }
```

```blood
let input = vein_storage.input(c, ["avatar", "images"], "user")?                       // a form with files, or JSON with signed ids
let user = vein_storage.create(vein.build<blog.User>(mut input.params)?, input.files)?
let user = vein_storage.update(before, after, input.files)?                            // replaces a one, adds to a many; null deletes
c.created(vein_storage.json(user)?, user.id)                                           // the record plus links
let found = c.page_of(rows)?
found.render(vein_storage.json_all(found.items)?)

vein_storage.attach(user, "avatar", vein_storage.file("me.png", bytes))?   // returns a Blob; also attach_all, replace
vein_storage.attached(user, "avatar")?      // Option<Blob>; all_attached, is_attached
vein_storage.load(users, "avatar")?         // then .one(user)? or .of(user)?: no N+1
vein_storage.url(user, "avatar")?           // Option<str>; options: transform: .Some(t), download: true, proxy: .Some(true), seconds: 60
vein_storage.named<blog.User>("avatar", "thumb")?   // the Transform
vein_storage.having(rows, "avatar"); vein_storage.lacking(rows, "avatar"); vein_storage.having_file(rows, "avatar", sql"storage_blobs.byte_size > 1000")
vein_storage.purge_later(user, "avatar")?   // or purge, or detach, which keeps the files; a third argument .Some(blob) for just one
vein_storage.send(c, blob, download: true)? // answer with the file, after your own login check
vein_storage.direct_upload(c)?              // answer with an address the client sends a large file to
blob.url(); blob.signed_id(); blob.download()?; blob.download_part(0, 100)?; blob.open { path => .. }?; blob.meta(); blob.purge()?
vein_storage.variant(blob, transform)?      // makes it now, and returns its Blob
```

- `Transform` fields: `crop`, `resize` (`.Keep`, `.Limit`, `.Fit`, `.Fill`, `.Pad`, `.Cover`, each `{ w, h }`), `rotate`, `flip`, `grayscale`, `format` (`.Same`, `.Jpeg`, `.Png`, `.Webp`, `.Gif`), `quality`, `background`.
- Everyone who has a link can open it. For private files, use `send` in a controller, or `seconds`.
- Don't draw `vein_storage.draw(mut r, direct: true)` unless anyone may upload.
- Services are layers in `main.blood`, stacked on `vein_storage.Files.None`: `Disk(name, folder)`, `S3(name, bucket)`, `Gcs(name, bucket)`, `Mirror(name, primary, mirrors)`. See [storage.md](storage.md#where-files-are-kept) for what S3 needs in `package.blood`.
- Uploads are limited by `max_upload` in `storage.blood`. `main.blood` must pass `max_body: vein_storage.body_limit(storage().max_upload)` to `vein.run`.
- A function that attaches or reads files needs `vein_storage.Files, vein_storage.Settings, sql.Db, std.sys.Clock`. One that calls `variant` also needs `vein_storage.Programs, std.sys.Fs`.
- Tests: `let form = vein_storage.form_request([("user[name]", "Ada")], [("user[avatar]", vein_storage.file("a.png", bytes))])`, then `vein.request(.Post, "/users", headers: form.headers, bytes: form.bytes)`.

## Tests

```blood
test "posts can be created" {
    provide { blog.Fakes, sql.sqlite.MemoryWith(migrations: vein.for_sqlite(blog.migrations())), blog.App, vein.Rack } {
        let res = vein.request(.Post, "/posts", body: r#"{"title":"Hi"}"#, headers: "Authorization: Bearer x")
        assert res.status == 201
        assert res.header("Location") == .Some("/posts/1")
        let post = std.json.decode<blog.Post>(vein.body_text(res))?
        assert post.title == "Hi"
        assert vein.from<blog.Post>().count()? == 1
    }
}
```

Every layer in that `provide` list is needed, in that order. With jobs or files, add `blog.Work` after the database. Each test gets its own database. For many records: `vein.load_fixtures(r#"{"posts": {"hi": {"title": "Hi"}}}"#)?`, whose ids are `vein.fixture_id("hi")`.

## Blood, for people who know other languages

- **Failures:** `?` after every call that can fail, including `.all()?` and `c.id()?`. A function that uses `?` declares `fails { ... }`, except in tests. There are no exceptions.
- **Services:** a function that touches the database declares `needs { sql.Db }`, and saving also needs `std.sys.Clock`. Callers need the same.
- **`mut` and `move` at the call:** `vein.assign(mut post, mut p)?`, `c.paginate(move rows)?`. Plain arguments are borrowed.
- **`let` is already mutable.** There is no `let mut`.
- **Use after move:** `use of moved value` means you need `.clone()` at the earlier use.
- **Slices borrow:** `text[0..3].clone()` gives a `str` you can keep.
- **Numbers don't convert by themselves:** `n.to_i64()`, `n.to_u64()`. `.len()` is a `u64`. Annotate loop variables: `for i: i64 in 1..=3`.
- **Matching an option:** `if x is .Some(v) { }`, `let .Some(v) = x else { return .None }`, `x ?? fallback`.
- **Catching:** `try { f()? } catch { vein.Error.NotFound { .. } => fallback, _ => ? }`.
- **Strings:** `"$name ${a.b}"` interpolates. `r#"{"json":true}"#` is raw and doesn't.
- **Last expression** is the return value. No semicolons needed.
- **Unused results** must be dropped openly: `let _ = vein.create(post)?`.
- **Printing:** `std.sys.Stdio.eprintln(text)`. There is no `println`.
- **Struct update:** `Post { title: "Hi", ..other }`.
- **List comprehension:** `[summary(o) for o in orders]`.

## What Vein doesn't have

HTML, sessions, cookies, mailers, a console, code reloading, and TLS for clients. Don't invent an API for these. Say that it's missing, or write it in plain Blood.
