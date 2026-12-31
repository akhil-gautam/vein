# Working on Vein

Vein is a Rails-like framework for JSON REST APIs in Blood, a pre-alpha compiled language. This file is for agents changing **Vein itself**. To build an app **with** Vein, read [docs/agents.md](docs/agents.md) instead.

Blood is too new for you to know from training. Read `blood guide` first, and use `blood show SYMBOL` before you call anything you haven't seen: `blood show http.Response.json`, `blood map 'sql.*' --sig`.

## Layout

| Path | Holds |
|---|---|
| `vein/` | The framework. Apps depend on this folder by Git tag |
| `vein_cli/` | The `vein` command: `names.blood` (names and fields), `templates.blood` (every generated file), `generate.blood` (the plan of changes), `main.blood` (arguments) |
| `apps/blog/` | Exactly what the generators write, except `package.blood`, which uses the Vein in this repository. Don't edit it by hand: change the templates and regenerate |
| `apps/store/` | A handwritten example. The docs quote it |
| `docs/` | Guides for people, plus `agents.md` for agents building apps |
| `assets/` | The logo. After changing a file, rebuild `vein-logo.zip`: `cd assets && rm vein-logo.zip && zip -X vein-logo.zip *.svg *.png *.ico` |
| `scripts/e2e.sh` | Creates, builds and calls a new app, the way a user would |

[docs/architecture.md](docs/architecture.md) explains how a request flows and which file does what.

## Commands

```sh
blood check                                 # the whole workspace
blood test                                  # or: blood test vein, blood test -k "bearer token"
blood lint                                  # must report 0 findings
blood build vein_cli.main -o bin/vein
scripts/e2e.sh                              # about 20 seconds; needs git and curl
```

Run all of them before you call a change done. `blood test` doesn't cover what only happens in a separate project, such as capabilities and dependency resolution. `scripts/e2e.sh` does.

## Rules

- **Test behaviour through `vein.request`**, as `vein/vein_tests.blood` does. Add a test with every change.
- **Generated code must compile unedited**, pass its own test and have no lint warnings. After changing a template, run the end-to-end script and regenerate `apps/blog`.
- **A generator changes everything or nothing.** Add to the `Plan`. Never write a file directly.
- **Never leak a database cause** to a client. It goes to the log: see `database_failure` in `vein/app.blood`.
- **Bind values, quote names.** Use `sql"... $value"` and `sql.ident(column)`. Never paste text into SQL.
- **Capabilities live in three places:** `vein/package.blood`, the `PACKAGE` template and `apps/*/package.blood`. If Vein needs a new one, change all three. Every user has to approve it, so avoid it if you can.
- **Public API needs `///` docs** that say what it does and how it fails.
- **Keep the docs true.** When behaviour changes, update the guide in `docs/`, `docs/agents.md` and `CHANGELOG.md` in the same change.

## Traps

- `std.text.show(method)` prints `Method.Get`. Use `http.method_name(method)`.
- Closure types can't declare `needs`, so a helper that takes a closure can't give it another `sql.Db`. That's why there's no `vein.transaction`.
- In a transaction, model functions only join in under `provide { sql.InTx(tx.id()) }`.
- `std.path.parent("main.blood")` is an empty string, not a failure.
- After adding or deleting an app, run `blood pkg lock`, or the build stops on an outdated `package.lock`.
- Layers in `provide` apply left to right. The last `http.App` layer sees a request first.

## Releasing

See [CONTRIBUTING.md](CONTRIBUTING.md#releasing).
