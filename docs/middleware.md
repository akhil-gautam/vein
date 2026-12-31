# Middleware

Middleware wraps the whole app. In Blood it's a layer that provides `http.App` and uses the `http.App` below it. List it after `vein.Rack` in `main.blood`:

```blood
provide {
    std.Log.Null, log.Stderr(format: .Auto),
    sql.sqlite.Open(path, .{}),
    App, vein.Rack, vein.Cors(move cors), vein.RequestLog,
} {
    vein.run(migrations())
}
```

**The last one sees a request first.** Here, `RequestLog` is outermost, so it also logs the preflight requests that `Cors` answers.

## Request log

`vein.RequestLog` is on in every new app. It writes one line per request to stderr:

```text
2026-12-31T14:17:52.811006Z INFO  PATCH /posts/1 200 ms=0.388917
```

It leaves out the query string, which can hold secrets.

## CORS

To let a web page on another origin call your API:

```blood
let cors = http.CorsConfig {
    allow_origins: ["https://app.example"],
    allow_headers: "Authorization, Content-Type",
}
```

Create it before `provide`, then add `vein.Cors(move cors)` as above. It answers preflight requests and adds the headers to every response, errors included, so the page can read them. An origin that isn't listed gets no CORS headers.

| Field | Default |
|---|---|
| `allow_origins` | none |
| `allow_methods` | `GET, POST, PUT, PATCH, DELETE, OPTIONS` |
| `allow_headers` | none. A browser needs `Content-Type` here to send JSON |
| `allow_credentials` | `false` |
| `max_age_secs` | not sent |

## Your own

```blood
/// Tells browsers and proxies not to keep any response.
pub layer NoStore: http.App needs { http.App } {
    fn routes(mut b: http.RouterBuilder) fails { http.RouteConflict } { http.App.routes(mut b)? }

    fn handle(mut req: http.Request) -> http.Response {
        http.App.handle(mut req).with_header("Cache-Control", "no-store")
    }
}
```

`http.App.handle(mut req)` calls the rest of the app. Do something before it, after it, or return a response without calling it at all. Always forward `routes` as shown.

A layer can take parameters (`pub layer Limit(max: u64): http.App ...`) and use other services by naming them in `needs`, such as `std.Log` or `std.sys.Clock`.

For something that concerns a single controller, a call at the top of its `call` is simpler. See [Before an action](controllers.md#before-an-action).
