# Column types

`str`, `bool`, `i64`, `i32`, `f64` and `Option<T>` are columns as they are. These cover the rest:

| PostgreSQL | Blood | In JSON | In a migration |
|---|---|---|---|
| `timestamptz`, `timestamp` | `vein.DateTime` | `"2026-12-31T17:20:54.400106Z"` | `.DateTime` |
| `date` | `vein.Date` | `"2026-12-31"` | `.Date` |
| `time` | `vein.Time` | `"17:20:54"` | `.Time` |
| `interval` | `vein.Interval` | `"P1DT2H"` | `.Interval` |
| `numeric` | `vein.Decimal` | `"12.50"` | `.Decimal { precision: 10, scale: 2 }` |
| `uuid` | `vein.Uuid` | `"0198c3f2-…"` | `.Uuid`, `vein.uuid_id()` |
| `jsonb`, `json` | `vein.Json` | the document itself | `.Json` |
| `bytea` | `vein.Binary` | base64 | `.Binary` |
| `text[]`, `bigint[][]`, … | `vein.Array<str>`, `vein.Array<vein.Array<i64>>` | a list | `vein.array_of(.Text)` |
| `daterange`, `tstzrange`, `int8range`, … | `vein.Range<vein.Date>`, … | an object | `.Named("daterange")` |
| an enum type | your own, with `@derive(vein.Enum)` | `"in_print"` | `vein.create_enum`, `.Named("status")` |
| `hstore` | `vein.Hstore` | an object | `.Named("hstore")` |
| `inet`, `cidr`, `macaddr`, `bit`, `point`, `box`, `money`, `ltree`, `tsvector`, `citext`, composite types | `str` | its text | `.Named("inet")` |

Each works as a field, in `where_eq`, in `sql"... $value"`, in a request and inside an array. A request with something else answers 422, with a message such as `must be a date, such as 2026-12-31`.

## Dates and times

```blood
let now = vein.DateTime.now()
let last_week = now.plus(-7 * 86_400)
let day = vein.Date.of(2026, 12, 31) ?? vein.Date.today()
let next = day.plus(1)
let fresh = vein.from<Book>().where_gt("created_at", last_week).where_lt("released_on", next).all()?
```

`vein.DateTime` is a moment. It reads any offset and always writes UTC, and microseconds survive. Parse text with `vein.DateTime.parse`, `vein.Date.parse`, `vein.Time.parse` and `vein.Interval`'s ISO 8601 form in a request.

## Money and other exact numbers

`vein.Decimal` never rounds, so `0.1 + 0.2` is `0.3`. In JSON it's a string, as in Rails, because many clients read JSON numbers as floats.

```blood
let price = vein.Decimal.parse("19.99") ?? vein.Decimal.zero()
let total = price.mul(vein.Decimal.from_i64(3)).round(2)
let with_shipping = total.add(vein.Decimal.from_cents(499))
if with_shipping > vein.Decimal.from_i64(50) { std.sys.Stdio.eprintln("free shipping") }
```

## UUIDs

`vein.Uuid.random()?` makes one, and `vein.Uuid.ordered()?` makes one that sorts by time, which keeps the index of a large table compact. Leave the key of a new record as `vein.Uuid.nil()`, and the database makes it.

## Enums

```blood
@derive(vein.Enum, Copy, Eq)
pub enum Status { Draft, InPrint, SoldOut }
```

`Status.InPrint` is `in_print` in the database, in JSON and in a request. Anything else in a request answers 422 and lists the values. The column can be a PostgreSQL enum (`vein.create_enum("status", ["draft", "in_print", "sold_out"])`) or `text`.

| Rails | Vein |
|---|---|
| `book.in_print?` | `book.status == .InPrint` |
| `book.in_print!` | change the field, then `vein.update` |
| `Book.in_print`, `Book.not_in_print` | `.where_eq("status", Status.InPrint)`, `.where_not(..)` |

## Arrays

```blood
let book = pen.clone()
book.tags = vein.Array.of(["ink", "craft"])
let saved = vein.update(pen, book)?
for tag in saved.tags.items { std.sys.Stdio.eprintln(tag) }

let both = vein.from<Book>().where_contains("tags", vein.Array.of(["ink", "craft"])).all()?   // has all of them
let any = vein.from<Book>().where_overlaps("tags", vein.Array.of(["ink", "paper"])).all()?    // has one of them
let many = vein.from<Book>().where(sql"cardinality(tags) >= 3").all()?
```

A `gin` index makes these quick: `vein.index("books", ["tags"]).using("gin")`. For elements that can be `NULL`, use `vein.Array<Option<str>>`.

## JSON

```blood
let meta = vein.Json.empty()
meta.set("pages", 320i64)
meta.set("cover", "hard")
let cover: Option<str> = meta.get("cover")

let shelf = vein.Json.parse("{\"cover\": \"hard\"}") ?? vein.Json.empty()
let hard = vein.from<Book>().where_contains("meta", shelf).all()?
let long = vein.from<Book>().where(sql"(meta->>'pages')::int > 300").all()?
```

`get` and `set` are Rails' store accessors. For a document with a shape, derive `std.Json` on a struct, write it with `vein.Json.of(settings)` and read it with `.decode<Settings>()`.

## Ranges

```blood
let from = vein.Date.parse("2026-07-01") ?? vein.Date.today()
let to = vein.Date.parse("2026-08-01") ?? vein.Date.today()
let july = vein.Range.of(from, to)                  // up to, but not including, 1 August
let first = july.lower                              // an Option: a range can be open
let busy = sql"SELECT count(*) FROM bookings WHERE during && $july".scalar<i64>()?
```

`vein.Range.through(a, b)` includes the end, and `vein.Range.since(a)` has none. On a model, use `where_contains` (`@>`), `where_within` (`<@`) and `where_overlaps` (`&&`). `vein.add_exclusion` keeps rows from overlapping.

## Full-text search

```blood
let found = vein.from<Book>().where_matches("title", "ink or \"old paper\" -glue", "english").all()?
```

It reads what people type into a search box. On a large table, give it an index: `vein.index("books", ["to_tsvector('english', title)"]).using("gin")`.

`where_contains_text("title", "ink")` finds any part of a word. Its index is `vein.index("books", ["title gin_trgm_ops"]).using("gin")`, after `vein.enable_extension("pg_trgm")`.

## Views

Derive `sql.Table` on a struct for the view, mark a column that tells its rows apart, and read it with `vein.unscoped`:

```blood
@derive(sql.Table, std.Json)
@sql.Table(name: "author_totals")
pub struct AuthorTotal { @sql.Table(pk: true) pub author_id: i64, pub total: vein.Decimal }

pub fn best() -> Vec<AuthorTotal> needs { sql.Db } fails { sql.Error } {
    vein.unscoped<AuthorTotal>().unordered().where(sql"total > 100").all()?
}
```

`vein.refresh_view("author_totals")?` fills a materialized view again.

## Your own

Say how a value reads and writes as text, and derive the rest:

```blood
@derive(Copy, Eq, vein.Column)
pub struct Percent { pub value: i64 }

impl vein.Scalar for Percent {
    fn write(x: Percent) -> str { "${x.value}" }
    fn read(text: str) -> Option<Percent> {
        let n: Option<i64> = try std.num.parse_i64(text)
        if n is .Some(value) && value >= 0 && value <= 100 { .Some(Percent { value }) } else { .None }
    }
    fn expected() -> str { "a whole percentage from 0 to 100" }
}
```

It's Rails' attributes API (`attribute :discount, :percent`). Now `pub discount: Percent` is a column.
