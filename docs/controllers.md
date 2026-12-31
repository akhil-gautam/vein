# Controllers

A controller is a namespace with a `call` function that picks the action, and one function per action.

```blood
/// REST actions for `posts`.
namespace blog.posts

pub fn call(c: vein.Ctx) -> http.Response needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    match c.action {
        "index" => index(c)?,
        "create" => create(c)?,
        _ => fail c.no_action(),
    }
}

priv fn create(c: vein.Ctx) -> http.Response needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    let p = c.params("post")?
    let post = vein.create(vein.build<blog.Post>(mut p)?)?
    c.created(post, post.id)
}
```

Two parts of the signature are worth knowing:

- `needs { sql.Db, std.sys.Clock }` lists the services the action uses. Saving a record needs the clock for its timestamps. An action that only reads can leave `std.sys.Clock` out.
- `fails { vein.Error, sql.Error }` lists how it can fail. `?` after a call passes its failure up, and Vein turns it into a [response](errors.md).

## Reading the request

`c` is a `vein.Ctx`.

| Call | Gives |
|---|---|
| `c.id()?` | The `{id}` in the path as an `i64`. Anything but a positive integer answers 404 |
| `c.id("post_id")?` | The same for another path parameter |
| `c.param("slug")` | A path parameter as `Option<str>` |
| `c.query("q")` | A query-string value as `Option<str>`, decoded |
| `c.params("post")?` | The JSON body as `vein.Params`. Invalid JSON, or anything but an object, answers 400 |
| `c.page()?` | `?page=` and `?per_page=` as a `vein.Page` |
| `c.sort(allowed, default)?` | The checked `?sort=` value |
| `c.request` | The underlying `http.Request`, for headers and anything else |

`c.params("post")` accepts both `{"title":"Hi"}` and `{"post":{"title":"Hi"}}`. Use `c.params()` for no wrapper.

A body can be up to 1 MiB. A larger one answers 413.

### Body values without a model

`get` reads one value, and gives `.None` if it's missing or has another type:

```blood
let p = c.params()?
let email = p.get<str>("email") ?? ""
let remember = p.get<bool>("remember") ?? false
```

It reads `str`, `bool`, `i64`, `f64` and `Option` of these.

## Answering

| Call | Answers |
|---|---|
| `c.render(200, value)` | `value` as JSON, with that status |
| `c.created(post, post.id)` | 201, with `Location: <request path>/<id>` |
| `c.no_content()` | 204 with no body |
| `c.paginate(rows)?` | 200 with one page of a [query](queries.md) |

Each returns an `http.Response`, so you can add headers: `c.render(200, post).with_header("Cache-Control", "no-store")`.

### Choosing what to show

`render` takes anything with `@derive(std.Json)`. Rendering a model sends every column, so when some are private, render a struct of your own:

```blood
/// What a client sees of an order: no email address.
@derive(std.Json)
pub struct Summary {
    pub id: i64,
    pub quantity: i64,
    pub placed_at: str,
}

priv fn summary(o: store.Order) -> Summary {
    Summary { id: o.id, quantity: o.quantity, placed_at: o.created_at.clone() }
}
```

Then `c.render(200, summary(order))`, or `c.render(200, [summary(o) for o in orders])` for a list.

## Lists

```blood
priv fn index(c: vein.Ctx) -> http.Response needs { sql.Db } fails { vein.Error, sql.Error } {
    let order = c.sort(["title", "created_at"], "-created_at")?
    c.paginate(vein.from<blog.Post>().order(order))?
}
```

- **Pages:** `?page=2&per_page=50`. Pages start at 1 and hold 25 rows, or up to 100 if the client asks. Zero, negative and non-numeric values answer 400.
- **Sorting:** `?sort=title`, or `?sort=-title` for the reverse. The first argument lists the columns a client may sort by; any other answers 400. The second is the order when the client doesn't say.
- **Headers:** `X-Total-Count` is the number of rows on all pages. `Link` has the URLs of the previous and next pages, and keeps the other query parameters.

## Before an action

Rails has `before_action`. Here, it's a call before the `match`:

```blood
pub fn call(c: vein.Ctx, admin_token: str) -> http.Response
    needs { sql.Db, std.sys.Clock }
    fails { vein.Error, sql.Error }
{
    if c.action != "index" && c.action != "show" { c.require_token(admin_token)? }
    match c.action {
        // ...
    }
}
```

`c.require_token(expected)?` lets a request through only with `Authorization: Bearer <expected>`, and otherwise answers 401. It compares the token without leaking how much of it matched. An empty `expected` refuses everyone, so forgetting to set the secret can't open the endpoint.

## Settings in controllers

Read environment variables once, in `main`, and hand them to the app layer as parameters:

```blood
pub layer App(admin_token: str): vein.Application needs { sql.Db, std.sys.Clock } {
    fn routes(mut r: vein.Routes) { draw(mut r) }

    fn call(c: vein.Ctx) -> http.Response fails { vein.Error, sql.Error } {
        match c.controller {
            "products" => store.products.call(c, admin_token)?,
            _ => fail c.no_action(),
        }
    }
}
```

In `main`, provide `App(vein.env("ADMIN_TOKEN", ""))` instead of `App`. Tests pass their own value. [`apps/store`](../apps/store) does this.
