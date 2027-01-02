# Migrations

A migration is one change to the schema. They live in `db/migrations.blood`, oldest first, and are compiled into your program.

```blood
pub fn migrations() -> Vec<vein.Migration> {
    [
        vein.migration(20270101000000, "create_authors", [
            vein.create_table("authors", [
                vein.id(),
                vein.column("name", .Text),
                vein.column("email", .Text).unique(),
                vein.timestamps(),
            ]),
        ]),
        vein.migration(20270102000000, "add_site_to_authors", [
            vein.add_column("authors", vein.column("site", .Text).optional()),
        ]),
        // vein:migrations
    ]
}
```

Most changes know how to undo themselves, so there's no separate `down`.

## Adding one

| Command | Adds |
|---|---|
| `vein g model post title:str` | The model and a migration that creates its table. `vein g scaffold` does too |
| `vein g migration add_slug_to_posts 'slug:str?'` | `add_column`, and an index for `slug:str:index` or `slug:str:unique` |
| `vein g migration remove_slug_from_posts 'slug:str?'` | `drop_column` |
| `vein g migration fix_names "UPDATE ..." ["UNDO ..."]` | A migration in SQL |

A migration doesn't change your model. After adding a column, add the field to the struct, to `blank` and, if a request may set it, to `assign`.

## Running them

```sh
blood run shop.main -- db:migrate
```

| Command | Does | Rails |
|---|---|---|
| `db:migrate [VERSION]` | Runs what hasn't run, up to `VERSION` if given | `db:migrate` |
| `db:rollback [STEPS]` | Undoes the last one, or the last `STEPS` | `db:rollback STEP=n` |
| `db:redo [STEPS]` | Undoes and runs them again | `db:migrate:redo` |
| `db:up VERSION`, `db:down VERSION` | Runs or undoes only this one | `db:migrate:up`, `:down` |
| `db:status`, `db:version` | Lists them, or shows the last version | `db:migrate:status`, `db:version` |
| `db:prepare` | Migrates, and seeds a database that was empty | `db:prepare` |
| `db:seed` | Runs your [seed function](#first-data) | `db:seed` |
| `db:schema` | Prints the tables as they are | |
| `db:dump [FILE]`, `db:load FILE` | Writes the schema as SQL, and creates it from such a file | `db:schema:dump`, `db:schema:load` |

Each migration runs in a transaction, so one that fails leaves nothing behind. Programs that migrate at the same moment take turns, so every copy of your app can run `db:migrate` when it starts. Only a migration [outside a transaction](#tables-in-heavy-use) doesn't wait its turn: run that one from a single place. The server refuses to start while a migration is pending.

Create the database itself with PostgreSQL's `createdb shop_development`, and drop it with `dropdb`.

## Tables

```blood
vein.create_table("books", [
    vein.uuid_id(),
    vein.references("author_id", "authors").on_delete(.Cascade),
    vein.column("title", .Varchar(80)).comment("As printed"),
    vein.column("price", .Decimal { precision: 10, scale: 2 }).default("0").check("price >= 0"),
    vein.column("tags", vein.array_of(.Text)).default("'{}'"),
    vein.column("meta", .Json).default("'{}'"),
    vein.column("slug", .Text).generated("lower(title)"),
    vein.timestamps(),
])
```

- **The key:** `vein.id()` is a number the database counts up, `vein.uuid_id()` a random UUID. For a key of several columns, use `vein.create_table_keyed("seats", ["hall", "number"], [...])`.
- **A column** always has a value, unless you chain `.optional()`. It's Rails' `null: false`, by default.
- **Defaults, checks and generated columns** are SQL, so text needs quotes: `.default("'draft'")`.
- **`vein.references`** makes the column, its foreign key and its index. For a parent with a UUID: `vein.references("book_id", "books", .Uuid)`.
- **`vein.timestamps()`** is `created_at` and `updated_at`.

Types: `.Text`, `.Varchar(n)`, `.Int` (`bigint`), `.Int4`, `.Int2`, `.Float`, `.Decimal { precision, scale }`, `.Bool`, `.Date`, `.Time`, `.DateTime` (`timestamptz`), `.Interval`, `.Uuid`, `.Json` (`jsonb`), `.Binary`, `vein.array_of(..)`, and `.Named("citext")` for any other. [Column types](types.md) has the Blood type for each.

### Tables that link two others

```blood
vein.create_join_table("labels", vein.references("book_id", "books", .Uuid), vein.references("topic_id", "topics"))
```

It links each pair once, and the links go with either end.

### Partitions and table options

What PostgreSQL wants after a table's columns goes in `.with_options`. A partitioned table also has its parts:

```blood
[
    vein.create_table_keyed("events", ["id", "at"], [
        vein.column("id", .Uuid).default("gen_random_uuid()"),
        vein.column("at", .DateTime),
    ]).with_options("PARTITION BY RANGE (at)"),
    vein.create_partition("events_2027", "events", "FOR VALUES FROM ('2027-01-01') TO ('2028-01-01')"),
    vein.create_partition("events_rest", "events", "DEFAULT"),
]
```

Its key must include the column that divides it. `INHERITS (places)` and `WITH (fillfactor = 70)` work the same way. SQLite, in tests, makes an ordinary table of it.

Before you drop such a table, drop each part with `vein.drop_partition`, so that undoing it brings them back. `db:dump` doesn't know partitions and says so: use `pg_dump --schema-only`.

### Several changes to one table

Each change locks its table. `vein.change_together` makes one `ALTER TABLE` of them, so a large table is locked once, and rewritten at most once:

```blood
[
    vein.change_together([
        vein.add_column("books", vein.column("pages", .Int).default("0")),
        vein.add_check("books", "has_pages", "pages >= 0"),
        vein.change_default("books", "price", from: "0", to: "1"),
    ])
]
```

It joins neighbours that add, drop or change columns and constraints. Renames and indexes stay on their own. None of them can change a column that another has only just added.

## Changes

| Change | Undone by |
|---|---|
| `vein.create_table(name, [..])` | dropping it |
| `vein.drop_table(name, [..])` | creating it again, which is why it wants the columns. The rows are gone |
| `vein.rename_table(from, to)` | renaming it back |
| `vein.create_partition(name, table, rows)`, `vein.drop_partition(name, table, rows)` | each other, without the rows |
| `vein.change_together([..])` | undoing each, last first |
| `vein.add_column(table, column)`, `vein.drop_column(table, column)` | each other |
| `vein.rename_column(table, from, to)` | renaming it back |
| `vein.change_type(table, column, from, to, using)` | changing it back |
| `vein.change_default(table, column, from: "0", to: "1")` | changing it back. Leave out `from` or `to` for no default |
| `vein.require_column(table, column)`, `vein.release_column(table, column)` | each other. They add and drop `NOT NULL` |
| `vein.add_index(index)`, `vein.drop_index(index)` | each other |
| `vein.add_foreign_key(key)`, `vein.drop_foreign_key(key)` | each other |
| `vein.add_check(table, name, sql)`, `vein.drop_check(table, name, sql)` | each other |
| `vein.add_unique(table, name, columns, deferrable: true)` | dropping it |
| `vein.add_exclusion(table, name, clash: "..")` | dropping it |
| `vein.create_enum(name, values)`, `vein.rename_enum_value(name, from, to)` | dropping it, renaming it back |
| `vein.add_enum_value(name, value)` | nothing: PostgreSQL can't drop one |
| `vein.create_view(name, sql)`, `vein.create_materialized_view(name, sql)` | dropping it |
| `vein.enable_extension(name)`, `vein.create_schema(name)` | dropping it |
| `vein.comment_on_table(table, from, to)` | the old comment |
| `vein.execute(up, down)` | `down`, if you give it |

`drop_column` and `change_type` need the old definition so they can be undone. To undo a whole migration later, add `vein.reverting(version, name, earlier)`.

### Indexes

```blood
[
    vein.add_index(vein.index("books", ["author_id", "-created_at"])),
    vein.add_index(vein.index("books", ["lower(title)"]).unique().named("one_title")),
    vein.add_index(vein.index("books", ["tags"]).using("gin")),
    vein.add_index(vein.index("books", ["price"]).where("price > 0").include(["title"])),
]
```

A `-` sorts in reverse. Anything with a parenthesis or a space is an expression.

### Foreign keys and rules

```blood
[
    vein.add_foreign_key(vein.foreign_key("books", "editor_id", "authors").on_delete(.SetNull)),
    vein.add_check("books", "has_title", "title <> ''"),
    vein.add_unique("items", "one_position", ["position"], deferrable: true),
    vein.enable_extension("btree_gist"),
    vein.add_exclusion("bookings", "no_overlap", clash: "room_id WITH =, during WITH &&"),
]
```

`deferrable` checks at the end of the transaction, so two rows can swap places. Breaking a check answers 422. Breaking any of the others answers 409.

### SQL

```blood
vein.execute("CREATE FUNCTION two() RETURNS int AS 'SELECT 2' LANGUAGE sql", "DROP FUNCTION two()")
```

It may hold several statements. Without the second argument it can't be undone, which is Rails' `IrreversibleMigration`.

## What it says and runs

While they run, `db:migrate` and the others say on standard error what each migration did and how long it took. `VERBOSE=false` turns that off:

```
20270101000000 create_books: migrated in 12 ms
1 migration(s) applied
```

Rails lets you replace how migrations run with an execution strategy. In Vein, add `migrating` to your `App`. It gets each statement and returns what to run instead:

```blood
// not checked here: scripts/e2e.sh runs an app with such a function
fn migrating(_version: i64, statement: str) -> Vec<str> {
    ["SET LOCAL lock_timeout = '5s'", statement.clone()]
}
```

With this one, a migration that can't get its lock in 5 seconds gives up, and the requests that queue behind it go on. Only the commands call it, so tests run the migrations as they are.

Rails writes its version into each migration, as in `Migration[8.2]`, because a newer Rails may do something else for the same line. In Vein, the same line always writes the same SQL, and a test keeps it that way.

## Tables in heavy use

A plain index blocks writes until it's built, and a new foreign key checks every row. For a large table that's in use:

```blood
pub fn careful() -> Vec<vein.Migration> {
    [
        vein.migration(1, "index_books_on_price", [
            vein.add_index(vein.index("books", ["price"]).concurrently()),
        ]).without_transaction(),
        vein.migration(2, "add_editor", [
            vein.add_foreign_key(vein.foreign_key("books", "editor_id", "authors").not_valid()),
        ]),
        vein.migration(3, "check_editors", [
            vein.validate_constraint("books", "fk_books_editor_id"),
        ]),
    ]
}
```

Give a migration without a transaction one change only: if it fails half-way, the first half stays. PostgreSQL then also leaves an invalid index behind, which you drop before you try again.

A new column needs `.optional()` or a `.default(..)` if the table has rows.

## Changing data

Use SQL in the migration, not your models: a model changes later, and the migration must still do what it did.

```blood
vein.migration(20270103000000, "fill_in_slugs", [
    vein.execute("UPDATE posts SET slug = lower(title) WHERE slug IS NULL", "SELECT 1"),
])
```

## First data

Add `seed` to the `App` layer in `main.blood`, next to `routes` and `call`:

```blood
fn seed() needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    for name in ["art", "law"] {
        let _ = vein.find_or_create(vein.from<Topic>().where_eq("name", name), Topic { id: 0, name: name.clone() })?
    }
}
```

`db:seed` runs it. Write it so that it can run twice.

## The schema as it is

```sh
blood run shop.main -- db:dump db/structure.sql
blood run shop.main -- db:load db/structure.sql
```

`db:dump` writes the whole schema as SQL: Rails' `structure.sql`, without `pg_dump`. Keep it in Git, and each change shows what it did to the schema. `db:load` creates an empty database from it, which is quicker than running years of migrations, and `db:migrate` goes on from there. It doesn't know partitions, policies, domains and composite types, and stops instead of leaving one out. Then use `pg_dump --schema-only`.

`db:schema` prints the tables, columns, indexes and constraints, to read.

In code: `vein.tables()?`, `vein.table_exists("books")?`, `vein.columns("books")?`, `vein.indexes("books")?` and `vein.constraints("books")?`. `vein.dump_schema()?` and `vein.load_schema(text)?` are what the commands run.

## SQLite and PostgreSQL

Tests run on an in-memory SQLite: `sql.sqlite.MemoryWith(migrations: vein.for_sqlite(shop.migrations()))`. Each type becomes the closest one there is, and what only PostgreSQL has, such as extensions, is left out. For SQL that only PostgreSQL understands, use `vein.execute_postgres`. `vein.only(.Sqlite, [..])` holds changes for one of the two databases.

Blood's SQLite never uses an index with a `where` to answer a query. If an app on SQLite needs a fast query, give it an index without one.

To test on PostgreSQL itself, open it with `sql.pg.Open` in the test, as [`vein_pg`](../vein_pg) does.

## Rules

- **Never change a migration that has run.** Its checksum is recorded, so `db:migrate` stops if it finds a difference. Add another one.
- **Keep the order.** New migrations go at the end, above `// vein:migrations`.
