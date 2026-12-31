# Queries

`vein.from<Post>()` starts a query. Nothing runs until you ask for rows.

```blood
let recent = vein.from<blog.Post>()
    .where_eq("published", true)
    .where(sql"views > $minimum")
    .order("-created_at")
    .limit(10)
    .all()?
```

## Finding records

| Call | Gives |
|---|---|
| `vein.find<Post>(7)?` | The post with id 7, or fails with `NotFound`, which answers 404 |
| `vein.find_by<Post, str>("slug", "hello")?` | The first match, as an `Option<Post>`. The second type is the value's |
| `vein.all<Post>()?` | Every post, by id |

## Building a query

| Call | Does |
|---|---|
| `.where_eq("column", value)` | Keeps rows where the column has that value |
| `.where(sql"views > $n")` | Keeps rows that match an SQL condition |
| `.order("title")`, `.order("-title")` | Sorts up or down. Call it again to break ties |
| `.limit(10)`, `.offset(20)` | Takes a slice |

Several filters must all hold. For "or", write it in one condition: `.where(sql"(views > $n OR pinned)")`.

Vein always adds `id` as the last sort column, so pages never repeat or skip a row.

## Running it

| Call | Gives |
|---|---|
| `.all()?` | `Vec<Post>` |
| `.first()?` | `Option<Post>` |
| `.first_or_fail()?` | A `Post`, or fails with `NotFound` |
| `.count()?` | How many rows match, whatever `limit` and `offset` say |
| `.exists()?` | Whether any row matches |
| `c.paginate(query)?` | A response with [one page](controllers.md#lists) |

If you built the query in a variable, hand it over with `move`: `c.paginate(move rows)?`.

## Scopes

A Rails scope is a function that returns a `vein.Relation`:

```blood
/// Products still on sale.
pub fn on_sale() -> vein.Relation<Product> {
    vein.from<Product>().where_eq("archived", false)
}
```

Chain more onto it: `store.on_sale().where(sql"price_cents <= $limit").order("name")`.

## Filters from the query string

```blood
let rows = store.on_sale()
if c.query("max_price") is .Some(raw) {
    let limit = std.num.parse_i64(raw) catch {
        _ => fail vein.Error.BadRequest { detail: "`max_price` must be an integer" },
    }
    rows = rows.where(sql"price_cents <= $limit")
}
c.paginate(move rows)?
```

## Raw SQL

Blood's `sql` library is there when a query outgrows `Relation`:

```blood
let total = sql"SELECT coalesce(sum(quantity), 0) FROM orders WHERE product_id = $id".scalar<i64>()?
let changed = sql"UPDATE posts SET views = views + 1 WHERE id = $id".exec()?
```

For rows of your own shape, derive `sql.Row` and name the columns to match:

```blood
@derive(sql.Row, std.Json)
pub struct Sales { pub product_id: i64, pub sold: i64 }

let sales = sql"SELECT product_id, sum(quantity) AS sold FROM orders GROUP BY product_id".query_as<Sales>()?
```

## Is this safe from SQL injection?

Yes, as long as you use `sql"..."`. A `$value` in it is sent to the database separately from the SQL, so it can't change the query. Column names given to `where_eq` and `order` are quoted. Still, don't pass a client's text to `order` directly: use `c.sort`, which only allows the columns you list.
