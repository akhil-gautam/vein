# Working on Vein

Vein is a Rails-like framework for JSON REST APIs in Blood, a pre-alpha compiled language. This file is for agents changing **Vein itself**. To build an app **with** Vein, read [docs/agents.md](docs/agents.md) instead.

Blood is too new for you to know from training. Read `blood guide` first, and use `blood show SYMBOL` before you call anything you haven't seen: `blood show http.Response.json`, `blood map 'sql.*' --sig`.

## Layout

| Path | Holds |
|---|---|
| `vein/` | The framework. Apps depend on this folder by Git tag |
| `vein_pulse/` | Background jobs: what a job is, storing one, the threads, repeating ones, the `jobs:` commands |
| `vein_storage/` | Files: services (disk, S3, Google), attaching, links, forms, images. Depends on `vein_pulse` |
| `vein_mail/` | Mail, called Capillary: messages, the HTML and its theme, ways to send, previews. Depends on `vein_pulse` |
| `vein_cli/` | The `vein` command: `names.blood` (names and fields), `templates.blood` (every generated file), `generate.blood` (the plan of changes), `main.blood` (arguments) |
| `apps/blog/` | Exactly what the generators write, except `package.blood`, which uses the Vein in this repository. Don't edit it by hand: change the templates and regenerate |
| `apps/store/` | A handwritten example. The docs quote it |
| `apps/album/` | An example with files. It's the only app here that compiles with S3 |
| `vein_pg/` | Tests on a real PostgreSQL. `library.blood` and `members.blood` hold the models that the docs' examples use |
| `docs/` | Guides for people, plus `agents.md` for agents building apps |
| `assets/` | The logo. After changing a file, rebuild `vein-logo.zip`: `cd assets && rm vein-logo.zip && zip -X vein-logo.zip *.svg *.png *.ico` |
| `scripts/check_services.py` | Runs the S3 and Google services against a server that checks every signature by itself |
| `scripts/check_mail.py` | Sends mails to servers of its own, over SMTP and as each service wants them, and checks every byte, signature and refusal |
| `scripts/check_docs.py` | Compiles the Blood examples in the guides about records, jobs, files and mail, and runs them if `TEST_DATABASE_URL` is set |
| `scripts/e2e.sh` | Creates, builds and calls a new app, the way a user would. With `DATABASE_URL` set to an empty PostgreSQL database, the app uses that |

[docs/architecture.md](docs/architecture.md) explains how a request flows and which file does what.

## Commands

```sh
blood check                                 # the whole workspace
blood test --skip-tag postgres --skip-tag services   # or: blood test vein, blood test -k "bearer token"
TEST_DATABASE_URL=postgres://... blood test vein_pg --skip-tag services   # its database must be empty or only used for this
scripts/check_services.py                   # needs python3 and openssl
scripts/check_mail.py                       # the same
scripts/check_docs.py                       # or: scripts/check_docs.py queries
blood lint                                  # must report 0 findings
blood build vein_cli.main -o bin/vein
scripts/e2e.sh                              # under a minute; needs git and curl
```

Run all of them before you call a change done. `blood test` doesn't cover what only happens in a separate project, such as capabilities and dependency resolution. `scripts/e2e.sh` does.

## Rules

- **Test behaviour through `vein.request`**, as `vein/vein_tests.blood` does. Add a test with every change.
- **Generated code must compile unedited**, pass its own test and have no lint warnings. After changing a template, run the end-to-end script and regenerate `apps/blog`.
- **A generator changes everything or nothing.** Add to the `Plan`. Never write a file directly.
- **Never leak a database cause** to a client. It goes to the log: see `database_failure` in `vein/app.blood`.
- **A schema change writes the same SQL for ever.** Apps recorded its checksum, and `db:migrate` refuses a migration whose SQL differs. Give new SQL a function of its own.
- **Bind values, quote names.** Use `sql"... $value"` and `sql.ident(column)`. Never paste text into SQL.
- **Capabilities live in three places:** `vein/package.blood`, the `PACKAGE` template and `apps/*/package.blood`. If Vein needs a new one, change all three. Every user has to approve it, so avoid it if you can.
- **Public API needs `///` docs** that say what it does and how it fails.
- **Be honest in [docs/activerecord.md](docs/activerecord.md).** A feature is "Yes" when a test on PostgreSQL covers it.
- **The same goes for [docs/activestorage.md](docs/activestorage.md), [docs/actionmailer.md](docs/actionmailer.md)** and the table in `docs/jobs.md`.
- **Files from strangers are hostile.** The content decides the type, never the sender. What could run a script is sent as plain bytes. A program only gets a file whose content shows its type.
- **Nothing in a mail can add a header, a recipient or a tag.** Values go through `flaw`, `escape` or `html"..."`. An error or a log never has a password or what a mail says.
- **A mail is never sent unencrypted** unless the setting says `smtp+plain`.
- **Keep the docs true.** When behaviour changes, update the guide in `docs/`, `docs/agents.md` and `CHANGELOG.md` in the same change.

## Traps

- `std.text.show(method)` prints `Method.Get`. Use `http.method_name(method)`.
- Closure types can't declare `needs`, so a helper that takes a closure can't give it another `sql.Db`. That's why there's no `vein.transaction`.
- Everything provided to `vein.run` is shared by its workers, so it must be `shareable`: atomics and mutexes, no cells.
- `sql.asc` and `sql.desc` add `NULLS LAST`, and then PostgreSQL can't use an ordinary index for `DESC`. Use `ordering` in `vein/relation.blood`.
- `sql.ident` makes a query dynamic, so `sql` doesn't cache it unless you add `.with_prepare(.Always)`.
- `SELECT ... FROM (SELECT ...)` on Blood 0.0.28's SQLite, run by several threads, uses up a little memory each time.
- A trap, such as an index out of bounds, ends the process, not the request.
- `serve` in `vein/commands.blood` may have only one `fork`. With a second one, Blood 0.0.30 refuses to build an app that has many layers, and only `blood build` notices. `scripts/e2e.sh` builds such an app.
- In a transaction, model functions only join in under `provide { sql.InTx(tx.id()) }`.
- A test in `vein/` can't provide `std.sys.Host` or a `.Live` layer: an app that depends on Vein checks that test too, and refuses it. Use the `.Test` and `std.sim` layers, and put a test that needs SQLite in `vein/vein_tests.blood`. Only `scripts/e2e.sh` notices.
- `std.os.from_raw` needs `std.os.Libc`, and so `.Ffi`, which every user would have to approve. In a test, make up a descriptor with `std.os.Fd.virtual`.
- `blood test` shows what a test prints only when the test fails.
- A layer that reads `std.sys.Env` can't be shared by the workers, and only an app's `main` notices: `blood check album`. Take the value as a parameter, and call `vein.env` in `main`.
- `std.sys.Random.Fixed` gives the same bytes every time, so two files would get the same name. Use `vein_storage.Settings.Test` or `Settings.Fake`.
- `std.sys.MemFs` begins without any folder, `/tmp` included.
- Blood 0.0.30's SQLite refuses a correlated `EXISTS` that has a `JOIN` or a `CAST` in it. Use `IN (SELECT ..)`.
- Blood's SQLite (0.0.30) reads the whole table for `UPDATE .. WHERE id = (SELECT ..)`, for `IN (SELECT ..)` next to `ORDER BY .. LIMIT`, and where only an index with a `where` would help. It has no `EXPLAIN` and no `WITH RECURSIVE`. Measure with 20,000 rows, as `steady` in `vein_pg/pulse_tests.blood` does.
- PostgreSQL may take `pulse_ready` for a query about one queue, and read past every other job. See `next_in` in `vein_pulse/worker.blood`.
- Blood's TLS is 1.3 only. Mailgun's HTTP service and Postmark's SMTP refuse that, so Mailgun goes over SMTP and Postmark over HTTP.
- Blood's Markdown makes a link of an email address in the flavour `.Gfm`, even if it's escaped. Use `.Document`.
- `text.lower()` can have another length in bytes than `text`. Never cut one by the length of the other: that's a trap, in both senses.
- Blood has no `println`. Use `std.sys.Stdio.eprintln`.
- `std.path.parent("main.blood")` is an empty string, not a failure.
- After adding or deleting an app, run `blood pkg lock`, or the build stops on an outdated `package.lock`.
- Layers in `provide` apply left to right. The last `http.App` layer sees a request first.

## Releasing

See [CONTRIBUTING.md](CONTRIBUTING.md#releasing).
