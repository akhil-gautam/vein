# How Vein works

Vein is about 1,000 lines on top of two of Blood's own packages: `http`, for the server and router, and `sql`, for the database. This page is for people who want to know what happens underneath, or to change Vein.

## Services and layers

Blood code says which services it uses (`needs { sql.Db }`), and `provide { ... }` picks the layer that implements each. Vein is mostly a stack of these layers:

```blood
provide {
    std.Log.Null, log.Stderr(format: .Auto),   // std.Log
    sql.sqlite.Open(path, .{}),                // sql.Db
    App,                                       // vein.Application: your routes and dispatch
    vein.Rack,                                 // http.App: turns requests into actions
    vein.RequestLog,                           // http.App: wraps the one above
} {
    vein.run(migrations())
}
```

Each layer can use the ones listed before it. That's why tests are cheap: they swap the database, clock and log for test versions, and everything above stays the same.

## A request, step by step

1. `http` accepts the connection and parses the request. It refuses oversized or malformed ones by itself.
2. The middleware runs, from the last listed to the first.
3. `vein.Rack` looks at the matched route. It answers `/up`, 404 and 405 itself.
4. For the rest, it builds a `vein.Ctx` with the controller, action and path parameters, and calls `Application.call`.
5. Your `App` picks the controller, and the controller picks the action.
6. The action returns an `http.Response` or fails with a `vein.Error` or `sql.Error`, which `Rack` turns into problem+json.
7. The response passes back through the middleware.

All of this happens on one thread, one request at a time.

## Records without metaprogramming

`@derive(sql.Table, sql.Params)` makes the compiler write functions that list a struct's columns and values. `vein.create<T>` and `vein.save<T>` are ordinary generic functions that build one `INSERT` or `UPDATE` from those lists, and use `RETURNING` to hand back the stored row. Values are always bound, and column names are always quoted.

`vein.Model` adds the three things a derive can't know: default values, which attributes a request may set, and what is valid.

## The source

| File | Holds |
|---|---|
| `vein/app.blood` | The `Application` service and the `Rack` layer |
| `vein/routes.blood` | The routing functions |
| `vein/context.blood` | `Ctx`: reading requests, building responses, pagination |
| `vein/params.blood` | Reading JSON bodies into typed fields |
| `vein/model.blood` | `Model`, `create`, `save`, `destroy`, `find` |
| `vein/relation.blood` | Chainable queries |
| `vein/validations.blood` | `presence`, `length` and the rest |
| `vein/errors.blood` | `Error`, and how each failure is answered |
| `vein/middleware.blood` | `RequestLog` and `Cors` |
| `vein/commands.blood` | `run`: `server`, `routes`, `db:migrate`, `db:status` |
| `vein/testing.blood` | `request` and `body_text` |
| `vein_cli/` | The `vein` command: names, templates, and a plan of file changes that is written only if all of it can be |

## Decisions

**Dispatch is a `match` you can read.** Blood has no reflection, so `"posts#index"` can't find a function by its name. The generators write the `match` instead, and the compiler checks it.

**Wrong attributes are ignored, and wrong types are refused.** An unknown attribute may only mean that the client is newer than the server. A string where a number belongs is a mistake, so it answers 422.

**The server won't run on an old schema.** Failing at startup is easier to notice than failing on some requests.

**Database causes stay in the log.** An error message can reveal table names or data.

**Apps depend on a Git tag.** Blood has no central package registry. `package.lock` records the exact commit and a hash of its contents.
