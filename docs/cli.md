# Command line

There are two sets of commands. `vein` writes code. Your app's own program serves requests and migrates the database.

## `vein`

### `vein new APP`

Creates a project in the folder `APP`. The name must be `snake_case`. Run it outside any other Blood project: it refuses to nest one inside another.

### `vein g scaffold NAME [FIELD:TYPE ...]`

Writes a full REST resource. Run it, like every generator, in the project's top folder.

```sh
vein g scaffold post title:str 'subtitle:str?' author:references
```

| File | Change |
|---|---|
| `models/post.blood` | created: the `Post` struct and its `vein.Model` |
| `db/migrations.blood` | a `create_posts` migration added |
| `controllers/posts.blood` | created: `index`, `show`, `create`, `update`, `destroy` |
| `tests/posts_tests.blood` | created: a request test |
| `routes.blood` | `r.resources("posts")` added |
| `main.blood` | the controller added to the dispatch |

### `vein g model NAME [FIELD:TYPE ...]`

Only the model and its migration.

### `vein g controller NAME [ACTION ...]`

A controller with one `GET` route per action. `vein g controller pages about contact` draws `GET /pages/about` and `GET /pages/contact`. The name is used as you write it, with no plural.

### `vein g migration NAME "SQL"`

Adds a migration holding `SQL`. See [Migrations](migrations.md).

### `vein version`, `vein help`

### Field types

| Type | Also written | Blood | SQLite |
|---|---|---|---|
| `str` | `string`, `text` | `str` | `TEXT` |
| `int` | `integer`, `i64` | `i64` | `INTEGER` |
| `float` | `f64` | `f64` | `REAL` |
| `bool` | `boolean` | `bool` | `BOOLEAN` |
| `references` | `belongs_to` | `i64` | `INTEGER`, with a foreign key and an index |

- End a type with `?` to make it optional: `Option<str>` in Blood, and a column that allows `NULL`. Quote it for your shell: `'subtitle:str?'`.
- `author:references` creates `author_id`, pointing at the `authors` table. Create that table first.
- Required `str` fields get a presence check.
- Every table gets `id`, `created_at` and `updated_at`.

### Names

`post`, `BlogPost` and `blog_post` all work. Vein uses `BlogPost` for the struct, `blog_post` for the file and `blog_posts` for the table and URLs.

Plurals follow the regular English rules (`category` to `categories`, `box` to `boxes`). Vein doesn't know irregular ones: `person` becomes `persons`. Names that Blood or the generated code already uses, such as `type` or `option`, are refused.

### Safe to run

A generator plans every change before it writes any. If one part can't be done, for example because a file exists, it changes nothing.

It finds where to add code by the comments `// vein:routes`, `// vein:controllers` and `// vein:migrations`. You can move them, but keep them.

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
| `db:migrate` | Runs pending migrations |
| `db:status` | Lists every migration as `up` or `down` |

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
