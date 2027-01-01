# Queries

`vein.from<Book>()` starts a query. Nothing runs until you ask for rows.

```blood
let recent = vein.from<Book>()
    .where_eq("status", Status.InPrint)
    .where(sql"price > 5")
    .order("-created_at")
    .limit(10)
    .all()?
```

Values never become part of the SQL. They travel separately, and column names are quoted. The database parses each distinct query once per connection.

## Finding

| Call | Gives | Rails |
|---|---|---|
| `vein.find<Author>(id)?` | The record, or `NotFound`, which answers 404 | `find` |
| `vein.find_many<Author>([a, b])?` | All of them, by id. `NotFound` if one is missing | `find([a, b])` |
| `vein.find_by<Author, str>("email", x)?` | The first match, as an `Option`. The second type is the value's | `find_by` |
| `query.first()?`, `query.last()?` | An `Option` | `first`, `last` |
| `query.first_or_fail()?` | The first match, or `NotFound` | `first!` |
| `query.take()?` | Any match, in no particular order | `take` |
| `query.sole()?` | The only match. Fails if there are none or several | `sole` |
| `query.all()?`, `vein.all<Author>()?` | A `Vec` | `to_a`, `all` |
| `query.exists()?`, `query.many()?` | Whether there are any, or more than one | `exists?`, `many?` |

## Filtering

| Call | Keeps rows where |
|---|---|
| `.where_eq("title", x)` | the column is `x`. `.None` means `NULL` |
| `.where_not("title", x)` | it has another value |
| `.where_in("id", list)`, `.where_not_in("id", list)` | it's one of the list, or none of it |
| `.where_gt`, `.where_gte`, `.where_lt`, `.where_lte` | it's greater, greater or equal, less, less or equal |
| `.where_between("price", low, high)` | it's from `low` to `high`, both included |
| `.where_null("released_on")`, `.where_present("released_on")` | it has no value, or has one |
| `.where_contains_text("title", "ink")` | the text contains `ink`, in either case. `%` and `_` mean themselves |
| `.where_starts_with("title", "In")` | the text starts with `In` |
| `.where(sql"price > $x")` | any SQL condition holds |

Arrays, ranges, JSON and text search have [filters of their own](types.md).

Several filters must all hold. For anything else:

```blood
let ants = vein.from<Book>().where_eq("title", "Ant")
let cats = vein.from<Book>().where_eq("title", "Cat")

let either = ants.clone().or(cats.clone()).all()?               // where(..).or(..)
let others = ants.clone().invert().all()?                       // everything but Ant
let nobody = vein.from<Book>().none().all()?                    // an empty list
let dear = vein.from<Book>().where(sql"(price > 50 OR pages > 900)").all()?
```

To change a query you were given:

| Call | Does | Rails |
|---|---|---|
| `.unfiltered_by("status")` | Drops the filters on that column | `unscope(where: :status)`, `rewhere` |
| `.unfiltered()` | Drops all filters, the model's `scope` too | `unscope(:where)` |
| `.merge(other)` | Adds the filters, joins and order of another query | `merge` |
| `vein.unscoped<Book>()` | Starts without the model's `scope` | `unscoped` |

## Sorting and slicing

```blood
let page = vein.from<Book>().order("-price").order("title").offset(20).limit(10).all()?
```

| Call | Does | Rails |
|---|---|---|
| `.order("title")`, `.order("-title")` | Sorts up or down. Call it again to break ties | `order` |
| `.reorder("price")`, `.unordered()` | Replaces the order, or drops it | `reorder` |
| `.reverse_order()` | Turns it round | `reverse_order` |
| `.in_order_of("status", list)` | Sorts as in the list | `in_order_of` |
| `.order_by(sql"lower(title)", sql"lower(title) DESC")` | Sorts by any SQL. The second is the reverse, which `last` uses | `order(Arel.sql(..))` |
| `.limit(10)`, `.offset(20)` | Takes a slice | `limit`, `offset` |
| `.distinct()` | Drops repeated rows, as a join makes them | `distinct` |
| `.distinct_on("author_id")` | The first row for each author. Start the order with the same column | `DISTINCT ON` in SQL |

Vein always adds the key as the last sort column, so pages never repeat or skip a row. Rows without a value sort last on PostgreSQL and first on SQLite, and the other way round with `-`.

For a list in a controller, use [`c.paginate`, `c.list` or `c.paginate_by_id`](controllers.md#lists).

## Only some columns

```blood
let titles: Vec<str> = vein.from<Book>().order("title").pluck("title")?
let pairs: Vec<(vein.Uuid, str)> = vein.from<Book>().pluck_two("id", "title")?
let newest: Option<str> = vein.from<Book>().order("-created_at").pick("title")?
let ids = vein.from<Author>().ids()?
```

For rows of your own shape, derive `sql.Row` and name the columns to match:

```blood
@derive(sql.Row, std.Json)
pub struct Shelf { pub author_id: i64, pub books: i64, pub total: vein.Decimal }

pub fn shelves() -> Vec<Shelf> needs { sql.Db } fails { sql.Error } {
    vein.from<Book>()
        .group("author_id")
        .having(sql"count(*) > 3")
        .select(sql"author_id, count(*) AS books, sum(price) AS total")?
}
```

`regroup("status")` replaces an earlier `group`. To select again, call `select` with other columns: it's always the last step.

## Counting and adding up

```blood
let books = vein.from<Book>().where_eq("status", Status.InPrint)
let n = books.count()?
let authors = books.count_distinct("author_id")?
let total: Option<vein.Decimal> = books.sum("price")?
let mean: Option<vein.Decimal> = books.average("price")?
let most: Option<vein.Decimal> = books.maximum("price")?
let by_status: Vec<(Status, i64)> = vein.from<Book>().tally("status")?       // group(:status).count
```

They are `.None` when nothing matches. `minimum` works like `maximum`.

## Large tables

`batches` reads every row without holding them all in memory. It's Rails' `find_in_batches`, and with the inner loop, `find_each`:

```blood
let batches = vein.from<Author>().where_gt("books_count", 0i64).batches(500)
while batches.next()? is .Some(authors) {
    for author in authors { std.sys.Stdio.eprintln(author.name) }
}
```

To change a batch in one statement, as `in_batches` does, use its ids:

```blood
let batches = vein.from<Author>().batches(500)
while batches.next()? is .Some(authors) {
    let ids = [author.id for author in authors]
    let _ = vein.from<Author>().where_in("id", ids).update_all(sql"name = trim(name)")?
}
```

## Changing and deleting

```blood
let old = vein.from<Book>().where_eq("status", Status.SoldOut)
let changed = old.update_all(sql"pages = 0")?      // one UPDATE, no callbacks
let _ = vein.from<Author>().touch_all()?           // sets updated_at
let deleted = old.delete_all()?                    // one DELETE, no callbacks
```

`vein.destroy_all(query)?` runs callbacks and dependents for each row.

## Scopes

A scope is a function that returns a `vein.Relation`:

```blood
/// Books under `limit`, cheapest first.
pub fn cheap(limit: vein.Decimal) -> vein.Relation<Book> {
    vein.from<Book>().where_lt("price", limit).order("price")
}
```

Chain more onto it: `cheap(limit).where_eq("status", Status.InPrint).limit(5)`. For a filter that every query should have, see [`scope` in the model](models.md#several-models-in-one-table).

## Filters from the query string

```blood
let rows = vein.from<Book>()
if c.query("title") is .Some(text) { rows = rows.where_contains_text("title", text) }
if c.query("max_price") is .Some(text) {
    let .Some(limit) = vein.Decimal.parse(text) else { fail vein.Error.BadRequest { detail: "`max_price` must be a number" } }
    rows = rows.where_lte("price", limit)
}
c.paginate(rows.order(c.sort(["title", "price"], "title")?))?
```

`c.sort` only allows the columns you list. Never pass a client's text to `order` directly.

## Combining queries

```blood
let drafts = vein.from<Book>().where_eq("status", Status.Draft)
let long = vein.from<Book>().where_gt("pages", 500i64)

let any = drafts.union(long).order("title").all()?
let both = drafts.intersect(long).count()?
let short_drafts = drafts.except(long).all()?
```

`union_all` keeps a row that is in both twice. The result is a query like any other.

## Queries that build on queries

`with` names a query that the rest can use, and `with_recursive` one that builds on itself. Everyone below a person, however deep:

```blood
let below = vein.from<Person>()
    .with_recursive("below", sql"SELECT id FROM people WHERE boss_id = ${person.id} UNION ALL SELECT p.id FROM people p JOIN below ON p.boss_id = below.id")
    .where(sql"people.id IN (SELECT id FROM below)")
    .all()?
```

`from_query(sql"SELECT ...")` reads the model's columns from a query instead of its table.

## SQL

For everything else, Blood's `sql` library takes SQL directly. A `$value` in `sql"..."` is sent separately, so it can't change the query:

```blood
let low = 10i64
let n = sql"SELECT count(*) FROM books WHERE pages < $low".scalar<i64>()?
let changed = sql"UPDATE books SET pages = pages + 1 WHERE pages < $low".exec()?
let thin: Vec<Book> = sql"SELECT * FROM books WHERE pages < $low".query_as<Book>()?
```

| Rails | Vein |
|---|---|
| `find_by_sql` | `sql"...".query_as<Book>()?` |
| `connection.select_all` | `sql"...".query_as<Shelf>()?`, with your own struct |
| `connection.select_value` | `sql"...".scalar<i64>()?` |
| `connection.execute` | `sql"...".exec()?` |

## What the database does

```blood
let query = vein.from<Book>().where_eq("title", "Ink")
std.sys.Stdio.eprintln(query.to_sql()?)
std.sys.Stdio.eprintln(query.explain()?)                     // the plan
std.sys.Stdio.eprintln(query.explain(true)?)        // runs it, and measures each step
```

`.optimizer_hint("IndexScan(books)")` tells the `pg_hint_plan` extension how to run the query. `.annotate("shop page")` adds a comment to the SQL, to find the query again in PostgreSQL's log and `pg_stat_statements`.

`.lock()` is in [Models](models.md#locking), and joins are in [Associations](associations.md#joining).
