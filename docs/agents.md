# Vein reference for AI agents

The complete API of Vein 0.1.0, a Rails-like framework for JSON REST APIs in Blood 0.0.28. It's enough to build an app without reading Vein's source.

Blood is a new language and Vein a new framework. Your training data probably has neither, so don't fill gaps from Rust, Ruby or Rails. If something isn't here, look it up:

```sh
blood guide                    # the language in one page; `blood guide list` for more
blood show vein.Ctx.paginate   # source of any symbol: vein.*, http.*, sql.*, std.*
blood map 'vein.*' --sig       # every signature
```

## Working loop

1. Generate first: `vein g scaffold|model|controller|migration`. It keeps routes, dispatch and migrations in step.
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
| `db/migrations.blood` | `blog` | `fn migrations() -> Vec<sql.Migration>` |
| `tests/posts_tests.blood` | `blog.posts` | request tests |

There are no imports. Use full names from other namespaces: `blog.Post`, `vein.find`, `http.Response`.

## CLI

```text
vein new APP
vein g scaffold NAME [FIELD:TYPE ...]     model, migration, controller, routes, dispatch, test
vein g model NAME [FIELD:TYPE ...]        model, migration
vein g controller NAME [ACTION ...]       controller with GET /NAME/ACTION routes
vein g migration NAME "SQL"
vein version

types: str int float bool references      append ? for optional: 'subtitle:str?'

blood run APP.main -- server|routes|db:migrate|db:status
```

`references` adds `NAME_id` with a foreign key to the plural table, which must be created by an earlier migration. Quote fields containing `?`. The generators insert above the comments `// vein:routes`, `// vein:controllers` and `// vein:migrations`: keep them.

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
            let p = c.params("post")?
            vein.assign(mut post, mut p)?
            c.render(200, vein.save(post)?)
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
c.id(name: str = "id") -> i64 fails { vein.Error }                 // positive integer, else 404
c.query(name: str) -> Option<str>                                  // decoded query value
c.params(root: str = "") -> vein.Params fails { vein.Error }       // body, wrapped in {root: ..} or not
c.page() -> vein.Page fails { vein.Error }                         // .number .size
c.sort(allowed: [str], default: str) -> str fails { vein.Error }   // "title" or "-title"
c.require_token(expected: str) fails { vein.Error }                // Bearer token, else 401
c.render(status: u16, value) -> http.Response                      // value: anything with std.Json
c.created(value, id: i64) -> http.Response                         // 201 + Location
c.no_content() -> http.Response                                    // 204
c.paginate(move rows: vein.Relation<T>) -> http.Response
    needs { sql.Db } fails { vein.Error, sql.Error }               // X-Total-Count + Link
c.no_action() -> vein.Error
response.with_header(name, value) -> http.Response
```

`page` and `per_page` default to 1 and 25; `per_page` is capped at 100.

## Model

```blood
namespace blog

@derive(sql.Table, sql.Params, std.Json, Eq, Show)
@sql.Table(name: "posts")
pub struct Post {
    pub id: i64,
    pub title: str,
    pub subtitle: Option<str>,
    pub created_at: str,
    pub updated_at: str,
}

impl vein.Model for Post {
    fn blank() -> Post { Post { id: 0, title: "", subtitle: .None, created_at: "", updated_at: "" } }

    fn assign(mut post: Post, mut p: vein.Params) {
        p.set("title", mut post.title)
        p.set("subtitle", mut post.subtitle)
    }

    fn validate(post: Post, mut errors: vein.Errors) {
        errors.presence("title", post.title)
    }
}
```

- Field types: `str`, `i64`, `f64`, `bool`, `Option` of these. Field names equal column names.
- `created_at` and `updated_at` are set by Vein. Never assign them.
- `assign` lists what a request may set. Leave out ids, owners, roles and anything taken from the path.
- `render(200, post)` sends every field. For private columns, render another struct with `@derive(std.Json)`.

Validation, inside `validate`:

```blood
errors.presence(field, value: str)
errors.length(field, value: str, min: 2, max: 80)       // min and max each optional
errors.range(field, value: i64, min: 1, max: 5)         // min and max each optional
errors.inclusion(field, value: str, ["a", "b"])
errors.email(field, value: str)
errors.check(field, ok: bool, message: str)
errors.add(field, message: str)
if post.subtitle is .Some(text) { errors.length("subtitle", text, max: 200) }
```

`validate` can't query the database. For uniqueness, use `UNIQUE` in the migration: a duplicate answers 409.

Persistence:

```blood
vein.build<T>(mut p) -> T fails { vein.Error }                     // from a request, validated, unsaved
vein.assign(mut record, mut p) fails { vein.Error }                // apply a request, then validate
vein.validate(record) fails { vein.Error }
vein.create(record) -> T    needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error }
vein.save(record) -> T      needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error }
vein.destroy<T>(id)         needs { sql.Db }                fails { vein.Error, sql.Error }
vein.find<T>(id) -> T       needs { sql.Db }                fails { vein.Error, sql.Error }
vein.find_by<T, V>(column, value: V) -> Option<T>   needs { sql.Db } fails { sql.Error }
vein.all<T>() -> Vec<T>                             needs { sql.Db } fails { sql.Error }
```

- Use what `create` and `save` return. The argument isn't changed.
- A record from code: `blog.Post { title: "Hi", ..vein.Model.blank<blog.Post>() }`.

Body values without a model: `p.get<str>("email") -> Option<str>`, `p.has("email") -> bool`.

## Queries

```blood
vein.from<blog.Post>()
    .where_eq("published", true)
    .where(sql"views > $minimum")
    .order("-created_at")
    .limit(10)
    .offset(20)
```

End with `.all()?` (`Vec<T>`), `.first()?` (`Option<T>`), `.first_or_fail()?` (`T`, else 404), `.count()?` (`i64`), `.exists()?` (`bool`), or `c.paginate(query)?`. Conditions are joined with AND. A query held in a variable is passed with `move`: `c.paginate(move rows)?`.

A scope is a function returning `vein.Relation<Post>`. Associations are queries: `vein.from<blog.Comment>().where_eq("post_id", post.id)`.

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

`sql.InTx` is required, and the work must be in a separate function. Without it, `vein.save` waits on the open transaction and fails with `sql.Error.Busy` (503).

## Migrations

```blood
sql.Migration { version: 20270101000000, name: "add_slug", up: r##"
ALTER TABLE posts ADD COLUMN slug TEXT;
"## },
```

SQLite's SQL, oldest first, forward only. Never edit one that has run: `db:migrate` then fails with `MigrationMismatch`. A new column takes five steps: migration, struct field, `blank`, `assign` if clients may set it, `validate` if it has rules.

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

Automatic: unique or foreign key violation 409, other constraint 422, database busy 503, other database error 500 with the cause only in the log. Bodies are `application/problem+json`: `{"status","title","detail","errors"?}`. The client sees `detail`.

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
}
```

`main` provides, in order: log layers, `sql.sqlite.Open(path, .{})`, `App`, `vein.Rack`, then middleware, and calls `vein.run(migrations())`. Optional: `vein.run(migrations(), vein.Config { port: 4000, public: true })`.

- Middleware goes after `vein.Rack`, and the last one listed sees a request first: `vein.Cors(move cors)`, `vein.RequestLog`.
- Settings: `vein.env("NAME", "default")` in `main`, passed as a layer parameter: `pub layer App(admin_token: str): vein.Application ...`, provided as `App(admin_token)`.
- Read from the environment by Vein: `PORT`, `HOST` (`0.0.0.0` for every interface), `DATABASE_PATH` (in the generated `main`).

Custom middleware:

```blood
pub layer NoStore: http.App needs { http.App } {
    fn routes(mut b: http.RouterBuilder) fails { http.RouteConflict } { http.App.routes(mut b)? }
    fn handle(mut req: http.Request) -> http.Response {
        http.App.handle(mut req).with_header("Cache-Control", "no-store")
    }
}
```

## Tests

```blood
test "posts can be created" {
    provide { std.sys.Clock.Test, std.sys.Random.Fixed, std.Log.Null, sql.sqlite.MemoryWith(migrations: blog.migrations()), blog.App, vein.Rack } {
        let res = vein.request(.Post, "/posts", body: r#"{"title":"Hi"}"#, headers: "Authorization: Bearer x")
        assert res.status == 201
        assert res.header("Location") == .Some("/posts/1")
        let post = std.json.decode<blog.Post>(vein.body_text(res))?
        assert post.title == "Hi"
        assert vein.from<blog.Post>().count()? == 1
    }
}
```

Every layer in that `provide` list is needed, in that order. Each test gets its own database.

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
- **Unused results** must be dropped openly: `let _ = vein.save(post)?`.
- **Struct update:** `Post { title: "Hi", ..other }`.
- **List comprehension:** `[summary(o) for o in orders]`.

## What Vein doesn't have

HTML, forms, sessions, cookies, file uploads, callbacks, association methods, eager loading, background jobs, mailers, a console, rollback, code reloading, TLS, and concurrent actions. Don't invent an API for these. Say that it's missing, or write it in plain Blood.
