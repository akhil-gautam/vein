# How Vein works

Vein sits on top of two of Blood's own packages: `http`, for the server and router, and `sql`, for the database. This page is for people who want to know what happens underneath, or to change Vein.

## Services and layers

Blood code says which services it uses (`needs { sql.Db }`), and `provide { ... }` picks the layer that implements each. Vein is mostly a stack of these layers:

```blood
provide {
    vein.Log(.{}),                                    // std.Log
    sql.sqlite.Open(path, readers: vein.workers()),   // sql.Db
    vein.Extension.None,                              // vein.Extension: background work
    App,                                              // vein.Application: your routes and dispatch
    vein.Rack,                                        // http.App: turns requests into actions
    vein.RequestLog,                                  // http.App: wraps the one above
} {
    vein.run(migrations())
}
```

`vein.Extension` is where packages add background work and commands. An app without any provides `vein.Extension.None`. [Jobs](jobs.md) replace it with `vein_pulse.Workers`.

Each layer can use the ones listed before it. That's why tests are cheap: they swap the database, clock and log for test versions, and everything above stays the same.

## A request, step by step

1. `http` accepts the connection and parses the request. It refuses oversized or malformed ones by itself.
2. The middleware runs, from the last listed to the first.
3. `vein.Rack` looks at the matched route. It answers `/up`, 404 and 405 itself.
4. For the rest, it builds a `vein.Ctx` with the controller, action and path parameters, and calls `Application.call`.
5. Your `App` picks the controller, and the controller picks the action.
6. The action returns an `http.Response` or fails with a `vein.Error` or `sql.Error`, which `Rack` turns into problem+json.
7. The response passes back through the middleware.

All of this happens on one thread, a worker, which handles one request at a time. Every process has several, and they share the listener, the database connections and the log. The compiler checks that the layers they share are safe to share.

## Processes

The program you start is a supervisor (`vein/supervisor.blood`). It runs itself again as `server --supervised-by <its pid>`, once per process, and restarts the ones that end. Eight failures to start in a row stop it with an error, so a broken release doesn't restart forever. A server process whose supervisor is gone stops by itself.

## Records without metaprogramming

`@derive(sql.Table, sql.Params)` makes the compiler write functions that list a struct's columns and values. `vein.create<T>` and `vein.update<T>` are ordinary generic functions that build one `INSERT` or `UPDATE` from those lists, and use `RETURNING` to hand back the stored row.

Only a model with callbacks, dependents or counters needs more than one statement, and so a transaction. Vein knows from what the model returns, and for the others it skips the transaction's two extra trips to the database. Values are always bound, and column names are always quoted.

`vein.Model` adds what a derive can't know: default values, which attributes a request may set, what is valid, and what happens around a write.

## The source

| File | Holds |
|---|---|
| `vein/app.blood` | The `Application` service and the `Rack` layer |
| `vein/routes.blood` | The routing functions |
| `vein/context.blood` | `Ctx`: reading requests, building responses, pagination |
| `vein/params.blood` | Reading JSON bodies into typed fields |
| `vein/model.blood` | `Model`, `create`, `save`, `destroy`, `find` |
| `vein/relation.blood` | Chainable queries |
| `vein/association.blood` | `belongs_to`, and finding parents and children |
| `vein/key.blood` | `Key`: an id of any type |
| `vein/types/` | The column types: dates, decimals, UUIDs, JSON, arrays, ranges, enums |
| `vein/schema.blood`, `vein/migration.blood` | Changes to the schema, and running and undoing them |
| `vein/introspection.blood` | The tables and columns as they are |
| `vein/encryption.blood`, `vein/password.blood` | Encrypted columns, and hashed passwords |
| `vein/dump.blood` | The schema as SQL, and back |
| `vein/json.blood` | Writes a response's JSON in one go instead of two |
| `vein/fixtures.blood` | Records for tests, from JSON |
| `vein/translations.blood` | Messages in the client's language |
| `vein/replica.blood` | Whether a request may read from a replica |
| `vein/postgres.blood` | Advisory locks, `NOTIFY`, materialized views |
| `vein/validations.blood` | `presence`, `length` and the rest |
| `vein/errors.blood` | `Error`, and how each failure is answered |
| `vein/middleware.blood` | `RequestLog` and `Cors` |
| `vein/commands.blood` | `run`: `server`, `routes`, the `db:` commands, and the workers |
| `vein/balance.blood` | Spreading connections evenly over the workers |
| `vein/turns.blood` | The order in which a worker answers: whoever has waited longest goes first |
| `vein/socket.blood` | `PatientNet`: four system calls less per question to PostgreSQL |
| `vein/supervisor.blood` | Starting, replacing and stopping server processes |
| `vein/log.blood` | `Log`, which writes in batches |
| `vein/testing.blood` | `request` and `body_text` |
| `vein_pulse/job.blood`, `vein_pulse/store.blood` | What a job is, and storing one |
| `vein_pulse/worker.blood`, `vein_pulse/repeat.blood` | The threads that run jobs, and repeating ones |
| `vein_pulse/manage.blood` | The `jobs:` commands, and `work_off` for tests |
| `vein_storage/files.blood` | The settings, and `Files`: the service behind every place that keeps files |
| `vein_storage/disk.blood`, `s3.blood`, `gcs.blood` | Those places |
| `vein_storage/blob.blood`, `attach.blood` | Files and what ties them to records |
| `vein_storage/links.blood`, `form.blood`, `token.blood` | Links, uploads, and the signatures that protect them |
| `vein_storage/transform.blood`, `media.blood`, `heif.blood` | Images, previews through `ffmpeg` and `pdftoppm`, and the size of HEIC and AVIF files |
| `vein_storage/types.blood` | Recognizing a file's type from its content |
| `vein_mail/letters.blood` | The kinds of mail, and sending them now or as jobs |
| `vein_mail/message.blood`, `address.blood` | A mail, its checks, and how it's written for mail servers |
| `vein_mail/parts.blood`, `figures.blood`, `drawings.blood`, `theme.blood`, `css.blood`, `plain.blood` | The HTML that mail programs understand, and the plain text |
| `vein_mail/post.blood`, `smtp.blood`, `web.blood`, `local.blood` | `Post`, the service behind every way to send, and those ways |
| `vein_mail/dkim.blood`, `previews.blood`, `examples/` | Signatures, the pages at `/vein/mails`, and the finished mails they show |
| `vein_pg/` | Tests of everything above on a real PostgreSQL |
| `vein_cli/` | The `vein` command: names, templates, and a plan of file changes that is written only if all of it can be |

## Decisions

**Dispatch is a `match` you can read.** Blood has no reflection, so `"posts#index"` can't find a function by its name. The generators write the `match` instead, and the compiler checks it.

**Wrong attributes are ignored, and wrong types are refused.** An unknown attribute may only mean that the client is newer than the server. A string where a number belongs is a mistake, so it answers 422.

**The server won't run on an old schema.** Failing at startup is easier to notice than failing on some requests.

**Nothing loads by itself.** In Rails, `book.author` may run a query. Here, each query is a call you can see, and it can fail, so the compiler makes you say what happens then.

**Callbacks return SQL.** One that runs with a write can't do anything else, such as calling another service while the transaction holds its locks.

**Jobs are rows in your database.** A queue of its own would be faster, but then a job could run for a record that was rolled back, or get lost when the queue is down.

**A file is uploaded before its record is saved.** The other way round, a saved record could lack its file. If saving fails, the file is deleted, and if the process dies in between, the daily job finds it.

**Programs never see a file that only claims to be a video.** `ffmpeg` also reads playlists, which can name other files, so the content has to show the type.

**Database causes stay in the log.** An error message can reveal table names or data.

**A list has an end.** `paginate` could count and skip through any table, and one visitor asking for page 40,000 could then slow down everyone. It stops at 10,000 rows, says so, and leaves the rest to `paginate_by_id`.

**Apps depend on a Git tag.** Blood has no central package registry. `package.lock` records the exact commit and a hash of its contents.
