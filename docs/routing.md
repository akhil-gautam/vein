# Routing

`draw` in `routes.blood` builds the route table. Each route sends a method and a path to `controller#action`.

```blood
pub fn draw(mut r: vein.Routes) {
    r.namespace("/api/v1") { mut r =>
        r.resources("products")
        r.post("/products/{id}/archive", "products#archive")
        r.nested("products", "product_id") { mut r =>
            r.resources("orders", only: ["index", "create"])
        }
    }
    // vein:routes
}
```

Print the result with `blood run store.main -- routes`.

## Resources

`r.resources("posts")` draws:

| Method | Path | Action |
|---|---|---|
| `GET` | `/posts` | `index` |
| `POST` | `/posts` | `create` |
| `GET` | `/posts/{id}` | `show` |
| `PATCH`, `PUT` | `/posts/{id}` | `update` |
| `DELETE` | `/posts/{id}` | `destroy` |

Rails' `new` and `edit` show forms, so Vein leaves them out. Draw fewer with `only` or `except`:

```blood
r.resources("orders", only: ["index", "create"])
r.resources("tags", except: ["destroy"])
```

## Single routes

`get`, `post`, `put`, `patch` and `delete` take a path and a target:

```blood
r.get("/", "home#index")
r.post("/products/{id}/archive", "products#archive")
```

A `{name}` segment matches one path segment. Read it with `c.param("name")`, or as a record id with `c.id("name")?`. For any other method, use `r.route(.Options, "/things", "things#options")`.

## Namespaces

`r.namespace("/api/v1") { mut r => ... }` puts a prefix before every path inside. Namespaces can nest. The controller name doesn't change: `products` inside `/api/v1` is still `products`. To serve two versions with different code, use two controllers:

```blood
r.namespace("/api/v2") { mut r => r.get("/products", "products_v2#index") }
```

## Nested resources

`r.nested("products", "product_id") { mut r => ... }` puts `/products/{product_id}` before every path inside. In the controller, load the parent first, so that a missing one answers 404:

```blood
let product = vein.find<store.Product>(c.id("product_id")?)?
```

## Dispatch

`App.call` in `main.blood` sends each controller name to code:

```blood
match c.controller {
    "products" => store.products.call(c, admin_token)?,
    "orders" => store.orders.call(c)?,
    // vein:controllers
    _ => fail c.no_action(),
}
```

The generators add these lines. If you write a controller by hand, add its line too. A route to a controller or action that nothing handles answers 500 and logs its name.

## Built in

- `GET /up` answers `200 {"status":"ok"}`, for health checks. Don't draw a route for it yourself: the two would conflict.
- `HEAD` works wherever `GET` does.
- A path that matches nothing answers 404. A known path with the wrong method answers 405, with an `Allow` header.

## Mistakes caught at startup

The server refuses to start, and says why, if two routes match the same method and path, or if a target isn't written `controller#action`.
