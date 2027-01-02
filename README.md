<h1>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/vein-logo-dark.svg">
  <img src="assets/vein-logo-light.svg" height="72" alt="Vein">
</picture>
</h1>

A Rails-like framework for JSON REST APIs, written in [Blood](https://github.com/anomalyco/blood).

You get resourceful routes, models with associations, validations and callbacks, migrations that undo themselves, generators and request tests. Your app compiles to one native program that uses every CPU, restarts what crashes, and stores its data in SQLite or PostgreSQL.

```sh
vein new shop
cd shop
blood pkg lock
vein g scaffold product name:str price:int 'notes:str?'
blood run shop.main -- db:migrate
blood run shop.main
```

```console
$ curl -X POST localhost:3000/products -d '{"name":"Lamp","price":40}'
{"id":1,"name":"Lamp","price":40,"notes":null,"created_at":"2026-12-31T17:20:54.400106Z","updated_at":"2026-12-31T17:20:54.400106Z"}

$ curl -X POST localhost:3000/products -d '{"name":"","price":"free"}'
{"status":422,"title":"Unprocessable Content","detail":"Validation failed","errors":{"price":["must be an integer"],"name":["can't be blank"]}}
```

> **Vein is experimental.** Blood is pre-alpha and changes without backward compatibility, and Vein is new. Read [Limits](#limits) before you rely on it.

## Install

Vein runs on macOS (Apple silicon) and Linux (x86-64 and arm64). You need git, and a C compiler: on macOS the Xcode Command Line Tools (`xcode-select --install`), on Linux Clang 18 or newer.

1. Install Blood:

   ```sh
   curl -fsSL https://blood-lang.org/install.sh | sh
   ```

2. Install the `vein` command:

   ```sh
   curl -fsSL https://raw.githubusercontent.com/akhil-gautam/vein/main/install.sh | sh
   ```

3. Put both on your `PATH`. For zsh:

   ```sh
   echo 'export PATH="$HOME/.blood/bin:$HOME/.vein/bin:$PATH"' >> ~/.zshrc
   source ~/.zshrc
   ```

To build `vein` from source instead, see [CONTRIBUTING.md](CONTRIBUTING.md).

## What it looks like

Routes:

```blood
pub fn draw(mut r: vein.Routes) {
    r.namespace("/api/v1") { mut r =>
        r.resources("products")
        r.post("/products/{id}/archive", "products#archive")
        r.nested("products", "product_id") { mut r =>
            r.resources("orders", only: ["index", "create"])
        }
    }
}
```

A model says which attributes a request may set, and what makes a record valid:

```blood
impl vein.Model for Product {
    fn assign(mut product: Product, mut p: vein.Params) {
        p.set("name", mut product.name)
        p.set("price_cents", mut product.price_cents)
    }

    fn validate(product: Product, mut errors: vein.Errors) {
        errors.length("name", product.name, min: 2, max: 80)
        errors.range("price_cents", product.price_cents, min: 1)
    }
    // ...
}
```

A controller action:

```blood
priv fn create(c: vein.Ctx) -> http.Response needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    let p = c.params("product")?
    let product = vein.create(vein.build<store.Product>(mut p)?)?
    c.created(product, product.id)
}
```

Blood tracks failures and side effects in types. The signature above says that `create` uses the database and the clock, and how it can fail. Vein turns those failures into the right HTTP response.

## Documentation

| Guide | What it covers |
|---|---|
| [Getting started](docs/getting-started.md) | From nothing to a tested API with two related resources |
| [Command line](docs/cli.md) | `vein new`, the generators, and an app's own commands |
| [Routing](docs/routing.md) | Resources, namespaces, nested and single routes |
| [Controllers](docs/controllers.md) | Parameters, responses, pagination, sorting, access tokens |
| [Models](docs/models.md) | Creating, reading, updating, deleting, callbacks, transactions, locking |
| [Validations](docs/validations.md) | Checks, uniqueness and messages |
| [Associations](docs/associations.md) | `belongs_to`, `has_many`, through, polymorphic, loading many at once |
| [Queries](docs/queries.md) | Filtering, sorting, grouping, batches, scopes and raw SQL |
| [Migrations](docs/migrations.md) | Changing the schema, and undoing it |
| [Column types](docs/types.md) | Dates, decimals, UUIDs, JSON, arrays, ranges, enums, full-text search |
| [Background jobs](docs/jobs.md) | Pulse: jobs in your database, retries, queues, repeating jobs |
| [Mail](docs/mail.md) | Capillary: mails that look right everywhere, previews, SMTP, SES, Resend, SendGrid, Postmark and Mailgun |
| [Files](docs/storage.md) | Uploads, S3 and Google Cloud Storage, thumbnails, previews, direct uploads |
| [Encryption and passwords](docs/encryption.md) | Encrypted columns, hashed passwords, tokens |
| [Several databases](docs/databases.md) | Replicas, a second database, shards |
| [Errors](docs/errors.md) | What each failure answers, and what gets logged |
| [Middleware](docs/middleware.md) | Request logs, CORS and your own layers |
| [Testing](docs/testing.md) | Request tests with no sockets and no setup |
| [Configuration and deployment](docs/deployment.md) | Environment variables, building, databases, running in production |
| [Performance](docs/performance.md) | Measurements, and what to check before a busy day |
| [Vein for Rails developers](docs/rails.md) | A side-by-side reference |
| [ActiveRecord, section by section](docs/activerecord.md) | Where each feature in the Rails guides is, or that it's missing |
| [Active Storage, section by section](docs/activestorage.md) | The same for files |
| [Action Mailer, section by section](docs/actionmailer.md) | The same for mail |
| [How Vein works](docs/architecture.md) | A request from socket to response |

**For AI agents:** [docs/agents.md](docs/agents.md) is the complete API in one file, and [llms.txt](llms.txt) is the index. Every project from `vein new` has an `AGENTS.md` that points to the reference for its version. If you're working on Vein itself, read [AGENTS.md](AGENTS.md).

There are three example apps: [`apps/blog`](apps/blog) is exactly what the generators write, and [`apps/store`](apps/store) adds a versioned API, access tokens, nested resources, a transaction, middleware and order mails in two languages. [`apps/album`](apps/album) keeps photos on a disk or in S3, and shows them in several sizes.

## Limits

- **Pre-alpha language.** Each Vein release works with one Blood version. This one needs 0.0.30.
- **JSON only.** There are no views, forms, sessions, cookies or assets. Only mails have HTML.
- **A crash costs more than one request.** A mistake such as reading past the end of a list ends the server process. Vein replaces it within milliseconds, but the other requests in that process are lost.
- **No TLS.** Put Caddy, nginx or a load balancer in front.
- **Unaudited parts.** Blood's PostgreSQL client and its link to the AWS-LC cryptography library are pre-alpha. Keep the database on a private network.
- **SQLite and PostgreSQL only.**
- **PostgreSQL has everything.** SQLite, which the tests run on, has no arrays, ranges or full-text search.
- **Not included:** mailers, user accounts and code reloading.

## Logo

[Download the logo](assets/README.md) for articles, talks and "Built with Vein" links.

## License

[MIT](LICENSE)
