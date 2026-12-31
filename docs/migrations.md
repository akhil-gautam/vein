# Migrations

A migration is one change to the schema, written in SQL. They live in `db/migrations.blood`, oldest first, and are compiled into your program.

```blood
pub fn migrations() -> Vec<sql.Migration> {
    [
        sql.Migration { version: 20270101000000, name: "create_posts", up: r##"
CREATE TABLE "posts" (
    id INTEGER PRIMARY KEY,
    "title" TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"## },
        // vein:migrations
    ]
}
```

## Adding one

`vein g scaffold` and `vein g model` add a migration that creates their table. For anything else:

```sh
vein g migration add_slug_to_posts 'ALTER TABLE posts ADD COLUMN slug TEXT'
```

You can also edit the new entry in the file before you run it. It may hold several statements, separated by `;`.

A migration doesn't change your model. After adding a column, edit `models/post.blood` as well:

1. Add the field to the struct. Use `Option<str>` if the column allows `NULL`.
2. Give it a value in `blank`.
3. Add it to `assign`, if a request may set it.
4. Add its rules to `validate`.

Adding a required column to a table that has rows needs a default: `ALTER TABLE posts ADD COLUMN views INTEGER NOT NULL DEFAULT 0`.

## Running them

```sh
blood run blog.main -- db:migrate
blood run blog.main -- db:status
```

Each migration runs in its own transaction, so one that fails leaves nothing behind. The table `schema_migrations` records what has run. The server refuses to start while any migration is pending.

Tests don't need this step: each test runs every migration on a new in-memory database.

## Rules

- **Never change a migration that has run.** Its checksum is recorded, so `db:migrate` stops with `MigrationMismatch` if it finds a difference. Add another migration instead.
- **There's no rollback.** To undo a change, add a migration that reverses it. In development, you can also delete the database file and migrate again.
- **SQL isn't checked until it runs.** `blood test` runs all your migrations, so it finds mistakes early.

## Useful SQL

```sql
-- No duplicates. A second one answers 409.
CREATE UNIQUE INDEX index_users_on_email ON users(email);

-- Delete the comments along with their post.
"post_id" INTEGER NOT NULL REFERENCES "posts"(id) ON DELETE CASCADE

-- A rule the database enforces. Breaking it answers 422.
"stars" INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5)
```
