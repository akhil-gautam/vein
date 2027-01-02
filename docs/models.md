# Models

A model is a struct with one field per column, plus an `impl vein.Model` with at least three functions.

```blood
/// A row of `authors`.
@derive(sql.Table, sql.Params, std.Json, Eq, Show)
@sql.Table(name: "authors")
pub struct Author {
    pub id: i64,
    pub name: str,
    pub email: str,
    pub books_count: i64,
    pub created_at: vein.DateTime,
    pub updated_at: vein.DateTime,
}

impl vein.Model for Author {
    fn blank() -> Author {
        Author { id: 0, name: "", email: "", books_count: 0, created_at: vein.DateTime.blank(), updated_at: vein.DateTime.blank() }
    }

    fn assign(mut author: Author, mut p: vein.Params) {
        p.set("name", mut author.name)
        p.set("email", mut author.email)
    }

    fn validate(author: Author, mut errors: vein.Errors) {
        errors.presence("name", author.name)
        errors.email("email", author.email)
    }
}
```

`vein g model author name:str email:str` writes this for you, along with its [migration](migrations.md).

- **`blank`** is a new record before anything is set. These are your default values.
- **`assign`** says what a request may set. See [below](#what-a-request-may-set).
- **`validate`** says what a record must be like. See [Validations](validations.md).

The examples on this page and the next ones use the models in [`vein_pg/library.blood`](../vein_pg/library.blood): authors with books, topics that label books, and reviews.

## Fields

Field names match column names. The order is the order of the JSON.

| Blood | PostgreSQL |
|---|---|
| `str`, `bool`, `f64` | `text`, `boolean`, `double precision` |
| `i64`, `i32` | `bigint`, `integer` |
| `Option<T>` | the same type, allowing `NULL` |
| `vein.DateTime`, `vein.Date`, `vein.Decimal`, `vein.Uuid`, `vein.Json`, `vein.Array<T>` and more | see [Column types](types.md) |

Some fields mean something to Vein:

| Field | Meaning |
|---|---|
| `id` | The key: an `i64` or a `vein.Uuid`. `0` or nil means the record isn't saved yet |
| `created_at`, `updated_at` | Filled in for you. Both are optional |
| `lock_version: i64` | Keeps two people from overwriting each other. See [Locking](#locking) |

### Other keys

Mark a key that isn't called `id` with `@sql.Table(pk: true)`. For a key of several columns, mark one of them and name them all in `key`:

```blood
/// A seat is known by its hall and its number in that hall.
@derive(sql.Table, sql.Params, std.Json, Eq, Show)
@sql.Table(name: "seats")
pub struct Seat {
    @sql.Table(pk: true) pub hall: i64,
    pub number: i64,
    pub taken: bool,
}

impl vein.Model for Seat {
    fn blank() -> Seat { Seat { hall: 0, number: 0, taken: false } }
    fn assign(mut seat: Seat, mut p: vein.Params) { p.set("taken", mut seat.taken) }
    fn validate(_seat: Seat, mut _errors: vein.Errors) { }
    fn key() -> Vec<str> { ["hall", "number"] }
}
```

Use `vein.find_keyed` and `vein.destroy_record` with it:

```blood
let seat = vein.find_keyed<Seat>([vein.key(1i64), vein.key(12i64)])?
vein.destroy_record(seat)?
```

In a URL, its values are joined by `_`, as in Rails: `/seats/1_12`. In a controller, `c.keys` reads that, and `vein.url_key` writes it:

```blood
pub fn call(c: vein.Ctx) -> http.Response needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    match c.action {
        "show" => c.render(200, vein.find_keyed<Seat>(c.keys<Seat>()?)?),
        "create" => {
            let p = c.params("seat")?
            let seat = vein.create(vein.build<Seat>(mut p)?)?
            c.created(seat, vein.url_key(seat)?)
        },
        _ => fail c.no_action(),
    }
}
```

### Columns the database fills in

Name a generated column in `generated`, and Vein reads it but never writes it: `fn generated() -> Vec<str> { ["full_name"] }`.

## What a request may set

`assign` is Rails' strong parameters. Only the attributes it names are read from a request, so a client can't set `id` or a column you add later by accident.

`p.set("name", mut author.name)` works for both create and update:

- If the body has `name`, it's written to the field.
- If the body doesn't, the field keeps its value.
- If the value has the wrong type, the request answers 422 with a message such as `must be an integer`.
- `null` clears an `Option` field, and is an error for any other.

Set what comes from somewhere else, such as the path or the signed-in user, in the controller: `draft.author_id = .Some(author.id)`.

## Creating

```blood
let draft: Author = vein.Model.blank<Author>()
draft.name = "Ursula"
draft.email = "ursula@example.com"
let author = vein.create(draft)?

// Or in one expression. Fields you leave out come from `blank`.
let other = vein.create(Author { name: "Iain", email: "iain@example.com", ..vein.Model.blank<Author>() })?
```

`create` validates and inserts, and returns the row as the database stored it, with its `id`. The one you passed in isn't changed.

From a request:

```blood
let p = c.params("author")?
let author = vein.create(vein.build<Author>(mut p)?)?
c.created(author, author.id)
```

| Call | Does | Rails |
|---|---|---|
| `vein.build<Author>(mut p)?` | Makes a valid, unsaved record from a request | `Author.new(author_params)` |
| `vein.create(author)?` | Validates and inserts | `create!` |
| `vein.find_or_create(query, author)?` | The first match of `query`, or else a new record | `find_or_create_by!` |
| `vein.create_or_find(author, query)?` | Inserts, or finds the record if it's there already. Best when two requests race | `create_or_find_by!` |
| `vein.find_or_build(query, author)?` | The first match, or `author` unsaved | `find_or_initialize_by` |

```blood
let wanted = vein.from<Topic>().where_eq("name", "history")
let topic = vein.find_or_create(wanted, Topic { id: 0, name: "history" })?
```

## Reading

```blood
let author = vein.find<Author>(vein.key(7i64))?          // fails with NotFound, which answers 404
let same = vein.find_by<Author, str>("email", "ann@example.com")?   // an Option<Author>
let some = vein.find_many<Author>([vein.key(1i64), vein.key(2i64)])?
let first = vein.from<Author>().order("name").first()?
```

A `vein.Key` holds an id of any type. `c.id()?` gives the one in the path, and `vein.key(x)` makes one from an `i64`, a `vein.Uuid` or a `str`. An id of the wrong kind, such as `abc`, is a record that isn't there: 404.

Everything else is in [Queries](queries.md).

## Updating

```blood
let edited = ann.clone()
edited.name = "Ann Lee"
let saved = vein.update(ann, edited)?
```

`vein.update(before, after)` validates, then writes only the columns that differ, and nothing at all if none do. `vein.save(record)` writes every column. Prefer `update`: two requests that change different columns then don't undo each other.

What changed:

```blood
let edited = ann.clone()
edited.name = "Ann Lee"
assert vein.changed(ann, edited)? == ["name"]
for change in vein.changes(ann, edited)? { std.sys.Stdio.eprintln("${change.column} changed") }
```

These skip validations and callbacks, like their Rails namesakes:

| Call | Does | Rails |
|---|---|---|
| `vein.update_column<Author, str>(id, "name", "Ann")?` | Writes one column | `update_column` |
| `vein.increment<Author>(id, "books_count", 1)?` | Adds to a number in the database, so it's safe when requests race | `increment!` |
| `vein.toggle<Seat>(id, "taken")?` | Flips a `bool` | `toggle!` |
| `vein.touch<Author>(id)?` | Sets `updated_at` to now | `touch` |

## Deleting

| Call | Does | Rails |
|---|---|---|
| `vein.destroy<Author>(id)?` | Deletes the row, along with its [dependents](associations.md#when-the-parent-goes) and callbacks | `destroy!` |
| `vein.destroy_record(author)?` | The same for a record you have | `destroy!` |
| `vein.destroy_all(query)?` | `destroy` for every match | `destroy_all` |
| `vein.delete<Author>(id)?` | Only deletes the row | `delete` |
| `query.delete_all()?` | Deletes every match with one statement | `delete_all` |

`destroy` and `delete` fail with `NotFound` when there's no such row.

## Many rows at once

```blood
let topics = vein.insert_all([Topic { id: 0, name: "art" }, Topic { id: 0, name: "law" }])?

// Overwrites the name where the id exists already.
let _ = vein.upsert_all(topics, vein.Conflicts { unique_by: ["id"], update: ["name"] })?

// Skips rows that clash with any unique index.
let _ = vein.upsert_all([Topic { id: 0, name: "art" }], vein.Conflicts {})?
```

They skip validations and callbacks, as in Rails, and take one statement for many rows: 20,000 rows are no problem.

## Callbacks

Functions in `impl vein.Model` that run around a write. Leave out those you don't need.

| Function | When |
|---|---|
| `before_validation(mut r)` | Before `validate`. Trim and normalise here |
| `before_save(mut r)`, `before_create(mut r)`, `before_update(mut r)` | After `validate`, before the write |
| `after_create(r)`, `after_update(r)`, then `after_save(r)` | With the write, in its transaction |
| `before_destroy(r)`, `after_destroy(r)` | With the delete, in its transaction |

The `before` ones change the record. The others can't reach the database themselves: they return the SQL to run. All of it happens, or none of it.

```blood
impl vein.Model for Topic {
    fn blank() -> Topic { Topic { id: 0, name: "" } }
    fn assign(mut topic: Topic, mut p: vein.Params) { p.set("name", mut topic.name) }
    fn validate(topic: Topic, mut errors: vein.Errors) { errors.presence("name", topic.name) }

    fn before_validation(mut topic: Topic) { topic.name = topic.name.trim().lower() }

    fn after_create(topic: Topic) -> vein.Effects {
        vein.Effects.of([sql"INSERT INTO audits (note) VALUES (${"created ${topic.name}"})"])
    }
}
```

- **Conditions** (`:if`, `:unless`) are an `if` in the function. Return `vein.Effects.none()` when there's nothing to do.
- **Stopping a write** (`throw :abort`) is an error in `validate`, or `vein.Dependent.restrict` for a delete.
- **After the commit** (`after_commit`): put the code after the call, because `create` has committed by then. Or start a [job](jobs.md) from the callback with `vein_pulse.queries(..)`: it runs only if the transaction commits. To tell another program, return `vein.notify("orders", "${order.id}")` from a callback: PostgreSQL sends it only if the transaction commits.
- **`after_find`, `after_initialize`, `around_*`:** there are none. Call a function.

## Transactions

Writes that belong together go in a function of their own, run through `sql.InTx`:

```blood
pub fn publish(author: Author, book: Book) -> Book needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    sql.tx_write { mut tx =>
        provide { sql.InTx(tx.id()) } { add_book(author, book)? }
    }?
}

priv fn add_book(author: Author, book: Book) -> Book needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    let saved = vein.create(author)?
    let mine = book.clone()
    mine.author_id = .Some(saved.id)
    vein.create(mine)?
}
```

If `add_book` fails anywhere, nothing it wrote is kept.

**Don't leave out `sql.InTx`.** Without it, `vein.create` uses another connection, outside your transaction.

- A `create` inside a transaction has a savepoint of its own. If you catch its failure, the rest of the transaction goes on: Rails' `requires_new: true`.
- For another isolation level, use `sql.tx_with(.Exclusive)` in place of `sql.tx_write`. PostgreSQL then runs it as `SERIALIZABLE`.

### Two requests at the same time

Don't read a value, check it, and save the result:

```blood
// Wrong. Two requests both read 1, both pass the check, and both sell the last copy.
let book = vein.find<Book>(vein.key(ink.id))?
if book.pages < 1 { fail vein.Error.Conflict { detail: "Out of stock" } }
let sold = book.clone()
sold.pages -= 1
let _ = vein.update(book, sold)?
```

On PostgreSQL, a transaction alone doesn't prevent this. In our test, 128 clients bought 1,094 of 100 lamps. Let one `UPDATE` check and change the row together, and look at how many rows it changed. The same test then sold exactly 100:

```blood
let taken = sql"UPDATE books SET pages = pages - 1 WHERE id = ${ink.id} AND pages >= 1".exec()?
if taken == 0 { fail vein.Error.Conflict { detail: "Out of stock" } }
```

## Locking

**Optimistic:** add `lock_version: i64` to the struct and the table. Every `update` and `save` adds one to it, and fails with `Conflict`, which answers 409, if someone else saved the record since you read it.

**Pessimistic:** lock the row until the transaction ends, so that others wait:

```blood
/// Call this in a transaction.
fn rename(id: vein.Key, name: str) -> Author needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    let author = vein.find_locked<Author>(id)?
    let edited = author.clone()
    edited.name = name.clone()
    vein.update(author, edited)?
}
```

On a query, `.lock()` is `FOR UPDATE`. `.lock(.SkipLocked)` leaves out rows that someone else holds, as a job queue needs.

When no row stands for the work, lock a name: `vein.advisory_lock("nightly-report")?` waits for it, and `vein.try_advisory_lock("nightly-report")?` says at once whether you got it. Both hold until the transaction ends.

## Several models in one table

Rails' single-table inheritance. Each model names its rows in `scope`, and fills in the same value in `blank`:

```blood
@derive(sql.Table, sql.Params, std.Json, Eq, Show)
@sql.Table(name: "vehicles")
pub struct Car { pub id: i64, pub kind: str, pub name: str, pub seats: Option<i64> }

impl vein.Model for Car {
    fn blank() -> Car { Car { id: 0, kind: "Car", name: "", seats: .None } }
    fn assign(mut car: Car, mut p: vein.Params) { p.set("name", mut car.name) }
    fn validate(_car: Car, mut _errors: vein.Errors) { }
    fn scope() -> Option<sql.Query> { .Some(sql"vehicles.kind = 'Car'") }
}
```

`vein.find`, `vein.from`, `update` and `destroy` then see only cars. `vein.unscoped<Car>()` sees every row. `scope` is also Rails' `default_scope`, such as `.Some(sql"discarded_at IS NULL")` for soft deletion.

For models that share some columns but not the rest (Rails' `delegated_type`), give each a table and link them with a [polymorphic association](associations.md#belonging-to-one-of-several).

## JSON

`@derive(std.Json)` makes `c.render(200, author)` work. To leave out a field or add one, render a struct of your own:

```blood
@derive(std.Json)
pub struct AuthorCard { pub id: i64, pub name: str, pub titles: Vec<str> }

pub fn card(author: Author) -> AuthorCard needs { sql.Db } fails { sql.Error } {
    let titles: Vec<str> = vein.children(author, Book.author())?.order("title").pluck("title")?
    AuthorCard { id: author.id, name: author.name.clone(), titles }
}
```
