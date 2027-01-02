# Command line

There are two sets of commands. `vein` writes code. Your app's own program serves requests and migrates the database.

## `vein`

### `vein new APP [--postgres]`

Creates a project in the folder `APP`, on SQLite or, with `--postgres`, on [PostgreSQL](deployment.md#postgresql). The name must be `snake_case`. Run it outside any other Blood project: it refuses to nest one inside another.

### `vein g scaffold NAME [FIELD ...] [--uuid]`

Writes a full REST resource. Run it, like every generator, in the project's top folder.

```sh
vein g scaffold post title:str 'subtitle:str?' author:references
```

A field is `name:type`. See [Field types](#field-types). With `--uuid`, records get a random UUID as their id in place of a number.

| File | Change |
|---|---|
| `models/post.blood` | created: the `Post` struct and its `vein.Model` |
| `db/migrations.blood` | a `create_posts` migration added |
| `controllers/posts.blood` | created: `index`, `show`, `create`, `update`, `destroy` |
| `tests/posts_tests.blood` | created: a request test |
| `routes.blood` | `r.resources("posts")` added |
| `main.blood` | the controller added to the dispatch |

### `vein g model NAME [FIELD ...] [--uuid]`

Only the model and its migration.

### `vein g controller NAME [ACTION ...]`

A controller with one `GET` route per action. `vein g controller pages about contact` draws `GET /pages/about` and `GET /pages/contact`. The name is used as you write it, with no plural.

### `vein g job NAME [FIELD ...]`

A [background job](jobs.md) with its test, and a line in `jobs.blood`. The first one also adds the package `vein_pulse`, its tables and the threads that run jobs. `vein g jobs` does only that.

### `vein g storage`

Adds [file storage](storage.md): the package `vein_storage`, its tables, routes and jobs, and `storage.blood` with the settings. A field of type `attachment` does it too.

### `vein g mail NAME [FIELD ...]`

A [mail](mail.md) in `mails/`, with a preview, a test and a line in `mails.blood`. The first one also adds the package `vein_mail`, and jobs if the app has none. `vein g mails` does only that.

With more than one name, the first is the model they're about, as in Rails: `vein g mail user welcome reset_password` makes `user_welcome` and `user_reset_password`, each with a `user_id`.

After the first job, mail or file, run `blood pkg lock` and `db:migrate`, as the command says.

### `vein g migration NAME ...`

```sh
vein g migration add_slug_to_posts 'slug:str?:unique'
vein g migration remove_slug_from_posts 'slug:str?'
vein g migration fill_in_slugs "UPDATE posts SET slug = lower(title)" "SELECT 1"
```

The name says which table to add the fields to, or remove them from. Otherwise, give the SQL, and then the SQL that undoes it. See [Migrations](migrations.md).

### `vein version`, `vein help`

### Field types

| Type | Also written | Blood | SQL |
|---|---|---|---|
| `str` | `string`, `text` | `str` | `TEXT` |
| `int` | `integer`, `i64` | `i64` | `BIGINT` |
| `float` | `f64` | `f64` | `DOUBLE PRECISION` |
| `bool` | `boolean` | `bool` | `BOOLEAN` |
| `decimal` | `numeric` | `vein.Decimal` | `NUMERIC(20, 4)` |
| `date`, `time` | | `vein.Date`, `vein.Time` | `DATE`, `TIME` |
| `datetime` | `timestamp` | `vein.DateTime` | `TIMESTAMPTZ` |
| `uuid` | | `vein.Uuid` | `UUID` |
| `json` | `jsonb` | `vein.Json` | `JSONB` |
| `binary` | | `vein.Binary` | `BYTEA` |
| `enum(draft,live)` | | an enum named after the model and field | a PostgreSQL enum |
| `references` | `belongs_to` | `i64`, or `vein.Uuid` if the parent has one | the same, with a foreign key and an index |
| `attachment`, `attachments` | | [one file, or several](storage.md), named in the model | no column |

- **An array:** `'tags:str[]'` is a `vein.Array<str>`, and `TEXT[]`.
- **Unique or indexed:** `email:str:unique` adds a unique index and the model's `unique()` rule, and `sku:str:index` an index.
- End a type with `?` to make it optional: `Option<str>` in Blood, and a column that allows `NULL`. Quote it for your shell: `'subtitle:str?'`.
- `author:references` creates `author_id`, pointing at the `authors` table. Create that table first.
- Required `str` fields get a presence check.
- Every table gets `id`, `created_at` and `updated_at`, with an index on `created_at`.

### Names

`post`, `BlogPost` and `blog_post` all work. Vein uses `BlogPost` for the struct, `blog_post` for the file and `blog_posts` for the table and URLs.

Plurals follow the regular English rules (`category` to `categories`, `box` to `boxes`). Vein doesn't know irregular ones: `person` becomes `persons`. Names that Blood or the generated code already uses, such as `type` or `option`, are refused.

### Safe to run

A generator plans every change before it writes any. If one part can't be done, for example because a file exists, it changes nothing.

It finds where to add code by the comments that start with `// vein:`, such as `// vein:routes`. You can move them, but keep them. When you have changed a line that it would change too, it says `by hand` and prints what to write there.

There's no `destroy` command. To undo a generator, use Git.

## Your app

```sh
blood run shop.main -- COMMAND
```

After `blood build shop.main -o bin/shop`, use `bin/shop COMMAND`.

| Command | What it does |
|---|---|
| `server` | Serves the API. This is the default. It refuses to start while migrations are pending |
| `routes` | Prints the route table |
| `jobs`, `jobs:status`, `jobs:failed` and more | [Background jobs](jobs.md#watching-them), in an app that has them |
| `db:migrate` | Runs pending migrations |
| `db:rollback [STEPS]`, `db:redo [STEPS]` | Undoes the last migrations. `redo` then runs them again |
| `db:up VERSION`, `db:down VERSION` | Runs or undoes one migration |
| `db:prepare` | Migrates, and seeds a database that was empty |
| `db:seed` | Runs [your seed function](migrations.md#first-data) |
| `db:status` | Lists every migration as `up` or `down` |
| `db:version` | Prints the last migration's version |
| `db:schema` | Prints the tables, columns, indexes and constraints |
| `db:dump [FILE]`, `db:load FILE` | [Writes the schema as SQL](migrations.md#the-schema-as-it-is), and creates it from such a file |

They exit with 0 on success, 1 on failure and 2 for an unknown command. Settings come from [environment variables](deployment.md#settings).

## `blood`

| Command | What it does |
|---|---|
| `blood pkg lock` | Resolves dependencies into `package.lock` |
| `blood check` | Checks types, failures and permissions |
| `blood test [-k TEXT]` | Runs tests, or those whose name contains `TEXT` |
| `blood lint` | Suggests improvements |
| `blood show vein.Ctx.render` | Shows the source of any function or type |
| `blood guide` | Explains the language |
