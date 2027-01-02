# Changelog

Vein follows [Semantic Versioning](https://semver.org). Until 1.0, a minor version may break your code.

## 0.4.0 - unreleased

Mail: what Action Mailer does in Rails, and how mails look.

- **Capillary:** [mail](docs/mail.md) sent by jobs, so a mail goes out only if its transaction commits. With retries, languages, files, previews at `/vein/mails`, and hooks before and after. `vein g mail` adds it. [Action Mailer, section by section](docs/actionmailer.md) lists what's there and what's missing.
- **Looks:** headings, buttons, tables, columns and more that hold up in mail programs, with one theme for all mails and dark mode. Or write your own HTML and CSS, which moves into the elements. The plain text is made by itself.
- **Artwork:** an image in a mail can be an SVG. Vein draws it and sends a PNG, because Gmail and Outlook don't show SVG. Panels have colours of their own and reach the edges.
- **Examples:** the preview page shows 14 finished mails to copy from: six for marketing, each with its own artwork, and eight for business, such as an invoice and a weekly report. Their key figures, charts, steps and badges are parts for your own mails too.
- **Sending:** SMTP, Amazon SES, Resend, SendGrid, Postmark, Mailgun, `sendmail`, or a folder in development. `MAIL_URL` says which.
- **`vein.Catalog.text`:** any text in the reader's language, not only messages of validations.
- **Example:** [`apps/store`](apps/store) sends order mails in two languages.

### Upgrading

In `package.blood`, change the tag to `v0.4.0`. Run `blood pkg lock`.

## 0.3.0 - 2027-01-02

Background jobs, and files: what Active Job with Solid Queue and Active Storage do in Rails.

- **Pulse:** [background jobs](docs/jobs.md) in your own database, so a job exists only if its transaction commits. With retries, queues, priorities, limits, repeating jobs, and long jobs that go on after a release. `vein g job` adds it.
- **Files:** [uploads](docs/storage.md) on a disk, in S3 and services like it, or in Google Cloud Storage. With links that can end, a CDN, direct uploads, mirrors, and rules for size and type. `vein g scaffold user avatar:attachment` adds it. [Active Storage, section by section](docs/activestorage.md) lists what's there and what's missing.
- **Images:** resized, cropped and converted by Blood itself. Videos and PDF files get previews, and HEIC and AVIF photos variants, if `ffmpeg` and `poppler` are installed.
- **Example:** [`apps/album`](apps/album), with photos on a disk or in S3.
- **`c.page_of`:** like `paginate`, for rows that are shown as something else.
- **`vein.only`:** changes in a migration for one of the two databases.
- **`vein.Error.Unavailable`:** answers 503.
- **Forms:** `vein.Params.of_fields` reads form fields into a model.
- **Tests:** `vein.request` takes `bytes` for a body that isn't text. What generated tests share is in `tests/fakes.blood`.

### Upgrading

1. In `package.blood`, change the tag to `v0.3.0`. Run `blood pkg lock`.
2. In `main.blood`, add two lines after the one that opens the database: the comment `// vein:services`, then `vein.Extension.None,`. Without the second, the app doesn't compile.
3. For the generators of jobs and files, add the comment `// vein:layers` after `vein.Extension.None,`. On PostgreSQL, also add `// vein:pool` below `pool.max_size = vein.workers()`.
4. New tests use `Fakes`. Create `tests/fakes.blood` as in [`apps/blog`](apps/blog/tests/fakes.blood), with your app's name.
5. If you `match` every `vein.Error`, add `Unavailable`.

## 0.2.0 - 2027-01-01

Made for production traffic, and ActiveRecord's features on PostgreSQL. [ActiveRecord, section by section](docs/activerecord.md) lists them, and what's missing.

- **Blood 0.0.30** instead of 0.0.28.
- **All CPUs:** requests run on many threads, and on Linux in several processes. Set `WORKERS` and `PROCESSES`.
- **Fair turns:** each worker first answers whoever has waited longest, so no connection is always last.
- **Crashes:** a supervisor restarts a server process that dies. SIGHUP replaces them one at a time, for a release without a restart.
- **PostgreSQL:** `vein new APP --postgres`.
- **Lists:** `paginate` stops counting at 10,000 rows, and `c.paginate_by_id` reads a list of any length.
- **Queries:** parsed once per connection. Sorting uses an index where it used to sort the whole table.
- **`vein.Log`:** writes in batches, as JSON outside a terminal.
- **Models:** `update` writes only what changed. Callbacks, `unique()` rules, default scopes, optimistic and row locks, keys that are UUIDs, text or several columns, `insert_all`, `upsert_all`, `find_or_create`, `increment`, `touch` and more.
- **Associations:** `belongs_to`, `has_one`, `has_many`, through, polymorphic and by several columns, loaded one by one or many at once, with counters, `touch` and what happens when the parent goes.
- **Queries:** 69 more functions, among them `or`, `where_in`, joins, groups, sums, batches, unions, `WITH`, full-text search and `explain`.
- **Many at once:** `load_children` can take the first few for each owner, and `where_in_keys` finds rows by several columns together.
- **Keys of several columns in a URL:** `/seats/3_12`, with `c.keys` and `vein.url_key`.
- **Partitions:** `create_partition` and `drop_partition`, `with_options` for anything else after a table's columns, and `change_together` for one `ALTER TABLE` instead of many.
- **Responses:** JSON is written once instead of twice.
- **Column types:** dates, times, intervals, exact decimals, UUIDs, JSON, binary, arrays, ranges, hstore, enums and your own.
- **Encryption:** encrypted columns, with keys from a password, a key per value and compression if you like, hashed passwords and tokens.
- **Migrations:** described in Blood instead of SQL, and undone with `db:rollback`. Also `db:redo`, `db:up`, `db:down`, `db:prepare`, `db:seed`, `db:version` and `db:schema`.
- **The schema as a file:** `db:dump` and `db:load`.
- **Migrations:** say what they did and how long it took. An app can change the statements they run, for example to set a `lock_timeout`.
- **Messages in other languages,** chosen by `Accept-Language`.
- **Replicas:** reads can go to one, and a client still sees its own writes.
- **Tests:** fixtures in JSON, also for keys of several columns.
- **Generators:** more field types, arrays, `:unique`, `:index`, `--uuid`, and migrations from a name such as `add_slug_to_posts`.
- **`c.list`:** a page without a total, in one query.
- **Fixed:** a value in the path is percent-decoded, so a record with an id such as `new york` is found at its own URL.
- **Fixed:** the store example and the guide sold more than there was in stock when run on PostgreSQL.

### Upgrading

1. Run `blood update`. In `package.blood`, change `toolchain` to `0.0.30` and the tag to `v0.2.0`, and remove the `log` line. Run `blood pkg lock`.
2. In `main.blood`, provide `std.tasks.PoolTasks` after `std.sys.Host`, replace `std.Log.Null, log.Stderr(format: .Auto)` with `vein.Log(.{})`, and open SQLite with `sql.sqlite.Open(path, readers: vein.workers())`.
3. Add an index for every column your controllers pass to `c.sort`, `created_at` included.
4. If you read `X-Total-Count`: it's missing when a list has more than 10,000 rows, and later pages answer 400.
5. Rows without a value now sort first on SQLite, or last with `-`.
6. An unreachable database answers 503 instead of 500.
7. In `db/migrations.blood`, return `Vec<vein.Migration>`. Replace each `sql.Migration { version: V, name: "N", up: r##"..."## }` with `vein.sql_migration(V, "N", r##"..."##)`. Keep the SQL exactly as it is, because its checksum is recorded.
8. In tests, write `sql.sqlite.MemoryWith(migrations: vein.for_sqlite(blog.migrations()))`.
9. `c.id()` returns a `vein.Key`, which `find` and `destroy` take. Elsewhere, write `vein.key(7i64)`.
10. `vein.destroy` also needs `std.sys.Clock`.
11. Timestamps: change `created_at: str` and `updated_at: str` to `vein.DateTime`, and `""` in `blank` to `vein.DateTime.blank()`. A `str` still works on SQLite.

## 0.1.0 - 2026-12-31

The first release, for Blood 0.0.28.

- **Routing:** `resources`, `namespace`, `nested` and single routes, with a `/up` health check.
- **Controllers:** typed path and query parameters, JSON responses, pagination, sorting and bearer tokens.
- **Models:** permitted attributes, validations, automatic timestamps, and create, save, find and destroy.
- **Queries:** chainable filters, order, limit and offset, on SQLite.
- **Errors:** RFC 9457 `application/problem+json` for every failure, with database causes only in the log.
- **Middleware:** request log and CORS.
- **Commands:** `server`, `routes`, `db:migrate` and `db:status`.
- **`vein`:** `new`, and `g scaffold`, `model`, `controller` and `migration`.
- **Testing:** `vein.request`, with no sockets and an in-memory database.
