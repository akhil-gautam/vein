# Models

A model is a struct with one field per column, plus an `impl vein.Model` with three functions.

```blood
/// A row of `products`.
namespace store

@derive(sql.Table, sql.Params, std.Json, Eq, Show)
@sql.Table(name: "products")
pub struct Product {
    pub id: i64,
    pub sku: str,
    pub name: str,
    pub price_cents: i64,
    pub archived: bool,
    pub created_at: str,
    pub updated_at: str,
}

impl vein.Model for Product {
    fn blank() -> Product {
        Product { id: 0, sku: "", name: "", price_cents: 0, archived: false, created_at: "", updated_at: "" }
    }

    fn assign(mut product: Product, mut p: vein.Params) {
        p.set("sku", mut product.sku)
        p.set("name", mut product.name)
        p.set("price_cents", mut product.price_cents)
    }

    fn validate(product: Product, mut errors: vein.Errors) {
        errors.presence("sku", product.sku)
        errors.length("name", product.name, min: 2, max: 80)
        errors.range("price_cents", product.price_cents, min: 1)
    }
}
```

## Fields

| Blood | SQLite |
|---|---|
| `str` | `TEXT` |
| `i64` | `INTEGER` |
| `f64` | `REAL` |
| `bool` | `BOOLEAN` |
| `Option<T>` | the same, allowing `NULL` |

- `id: i64` is the primary key. `0` means the record isn't saved yet.
- `created_at: str` and `updated_at: str` are filled in for you, in UTC with microseconds: `2026-12-31T17:20:54.400106Z`. They sort correctly as text. Both are optional: leave a field out and Vein doesn't miss it.
- Field names match column names. The order doesn't matter to the database, but it's the order of the JSON.

## `blank`

A new record before anything is set. These are your default values.

## `assign`: what a request may set

`assign` is Rails' strong parameters. Only the attributes named here are read from a request, so a client can't set `id`, `archived` or a column you add later by accident.

`p.set("name", mut product.name)` works for both create and update:

- If the body has `name`, it's written to the field.
- If the body doesn't, the field keeps its value.
- If the value has the wrong type, the field keeps its value and the request answers 422 with a message such as `must be an integer`.
- `null` clears an `Option` field, and is an error for any other.

Leave out attributes that come from somewhere else, such as the path or the signed-in user, and set them in the controller: `draft.post_id = post.id`.

## Validations

`validate` runs before every create and save. Each check adds a message under a field name.

| Check | Message |
|---|---|
| `errors.presence("title", post.title)` | can't be blank |
| `errors.length("title", post.title, min: 2, max: 80)` | is too short (minimum is 2 characters), is too long (maximum is 80 characters) |
| `errors.range("stars", review.stars, min: 1, max: 5)` | must be greater than or equal to 1, must be less than or equal to 5 |
| `errors.inclusion("size", shirt.size, ["s", "m", "l"])` | is not included in the list |
| `errors.email("email", order.email)` | is not an email address |
| `errors.check("sku", !product.sku.contains(" "), "can't contain spaces")` | your own |
| `errors.add("base", "is closed for orders")` | your own, always |

`min` and `max` are both optional. `length` counts characters, not bytes. `email` only checks the shape: one `@` with text on both sides.

`validate` can't reach the database. For uniqueness, put `UNIQUE` on the column: a duplicate answers 409. That also holds when two requests race, which a check in code wouldn't.

To check an optional field, look inside it first:

```blood
if post.subtitle is .Some(text) { errors.length("subtitle", text, max: 200) }
```

## Creating and saving

| Call | Does |
|---|---|
| `vein.build<Post>(mut p)?` | Makes a valid, unsaved record from a request |
| `vein.assign(mut post, mut p)?` | Applies a request to a record, then validates it |
| `vein.create(post)?` | Validates and inserts, and returns the row as stored, with its `id` |
| `vein.save(post)?` | Validates and updates every column but `created_at`, and returns the row |
| `vein.destroy<Post>(id)?` | Deletes the row |
| `vein.validate(post)?` | Only validates |

`save` and `destroy` fail with `NotFound` if the row is gone. Always use the record that `create` and `save` return: the one you passed in isn't changed.

```blood
let product = vein.find<store.Product>(c.id()?)?
product.archived = true
c.render(200, vein.save(product)?)
```

Without a request:

```blood
let post = vein.create(blog.Post { title: "Hello", body: "First", ..vein.Model.blank<blog.Post>() })?
```

`save` writes every column. If two requests load the same record and save different changes, the later save wins for the whole row. When that matters, load and save inside a transaction.

## Transactions

Writes that belong together go in a function of their own, run through `sql.InTx`:

```blood
pub fn place(order: Order) -> Order needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    sql.tx_write { mut tx =>
        provide { sql.InTx(tx.id()) } { take_and_record(order)? }
    }?
}

priv fn take_and_record(order: Order) -> Order needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    let product = vein.find<Product>(order.product_id)?
    if product.stock < order.quantity {
        fail vein.Error.Conflict { detail: "Only ${product.stock} left" }
    }
    product.stock -= order.quantity
    let _ = vein.save(product)?
    vein.create(order)?
}
```

If `take_and_record` fails anywhere, nothing it wrote is kept.

**Don't leave out `sql.InTx`.** Without it, `vein.save` doesn't use the open transaction. It waits for the transaction to finish instead, and fails as busy.

## Relationships

`vein g model comment post:references` adds `post_id`, its foreign key and an index. There are no association methods: write the query.

| Rails | Vein |
|---|---|
| `comment.post` | `vein.find<blog.Post>(comment.post_id)?` |
| `post.comments` | `vein.from<blog.Comment>().where_eq("post_id", post.id)` |

A foreign key to a missing row answers 409, and so does deleting a row that others still point to. For Rails' `dependent: :destroy`, write `ON DELETE CASCADE` in the migration.
