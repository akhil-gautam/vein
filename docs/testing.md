# Testing

Tests send requests straight to your app, with no server, no sockets and no database to set up.

```blood
/// The posts API.
namespace blog.posts

test "a post needs a title" {
    provide { blog.Fakes, sql.sqlite.MemoryWith(migrations: vein.for_sqlite(blog.migrations())), blog.App, vein.Rack } {
        let res = vein.request(.Post, "/posts", body: r#"{"title":"","body":"Hi"}"#)
        assert res.status == 422
        assert vein.body_text(res).contains("can't be blank")
        assert vein.from<blog.Post>().count()? == 0
    }
}
```

Put tests in `tests/NAME_tests.blood`, and run them with `blood test`. Use `blood test -k title` to run only those whose name contains `title`.

## The `provide` line

Each test builds its own world:

| Layer | Why |
|---|---|
| `blog.Fakes` | A group of layers in `tests/fakes.blood`, with the next three |
| `std.sys.Clock.Test` | A clock that doesn't depend on the real time |
| `std.sys.Random.Fixed` | The same random numbers on every run |
| `std.Log.Null` | Drops the logs |
| `sql.sqlite.MemoryWith(migrations: vein.for_sqlite(blog.migrations()))` | A new in-memory database, already migrated |
| `blog.App, vein.Rack` | Your app |

Every test gets a new database, so tests can't affect each other, and there's nothing to clean up. Add middleware after `vein.Rack` if you're testing it. If your `App` takes parameters, pass test values: `store.App("s3cret")`.

For an app with [jobs](jobs.md#testing), also provide `blog.Work`. For [mails](mail.md#testing), provide `vein_mail.Post.Memory`, `blog.Letters(..)` and `vein_mail.MailJobs`, as the generated tests do. With [files](storage.md#testing), the generator adds their stand-ins to `Fakes`.

## Sending requests

```blood
vein.request(.Get, "/posts?page=2")
vein.request(.Post, "/posts", body: r#"{"title":"Hi","body":"There"}"#)
vein.request(.Delete, "/posts/1", headers: "Authorization: Bearer s3cret")
```

`r#"..."#` is a raw string, handy for JSON. To put a value in the body, use an ordinary string: `"{\"title\":\"$title\"}"`.

## Checking the response

```blood
assert res.status == 201
assert res.header("Location") == .Some("/posts/1")
assert vein.body_text(res).contains("Hello")

let post = std.json.decode<blog.Post>(vein.body_text(res))?
assert post.title == "Hello"
```

`?` works in a test: an unexpected failure fails the test.

## Setting up data

Models work inside the test too:

```blood
let post = vein.create(blog.Post { title: "Hello", body: "Hi", ..vein.Model.blank<blog.Post>() })?
assert vein.request(.Get, "/posts/${post.id}").status == 200
```

For many records, write them as JSON, by table and label. It's Rails' fixtures:

```blood
let _ = vein.load_fixtures(r#"{
    "authors": {"ann": {"name": "Ann", "email": "ann@example.com"}},
    "books": {"ink": {"author": "ann", "title": "Ink"}}
}"#)?
let ann = vein.find<Author>(vein.key(vein.fixture_id("ann")))?
```

`"author": "ann"` is the id of the record with that label. Ids come from the label, so they're always the same: `vein.fixture_id`, or `vein.fixture_uuid` for a table with UUIDs. Timestamps are filled in. They skip validations and callbacks, so a required column must be there. In a key of several columns, each column that you leave out gets the id of `label/column`, such as `vein.fixture_id("front/hall")`. A label refers to such a record too, if there's a foreign key: `"seat": "front"` fills in `seat_hall` and `seat_number`.

To keep them in a file, pass `std.sys.Fs.read_text("tests/fixtures.json")?`.

For setup you repeat, write a function and name what it uses:

```blood
fn add_post(title: str) -> http.Response needs { http.App } {
    vein.request(.Post, "/posts", body: "{\"title\":\"$title\",\"body\":\"Hi\"}")
}
```

## Testing on PostgreSQL

SQLite stands in for PostgreSQL well enough for most requests. For what only PostgreSQL does, such as arrays, ranges, full-text search and row locks, open a real one in the test. [`vein_pg/models_tests.blood`](../vein_pg/models_tests.blood) shows how. Tag those tests, so that you can leave them out where there's no PostgreSQL:

```blood
@tag("postgres")
test "two buyers can't take the last one" {
    // ...
}
```

```sh
blood test --skip-tag postgres
```

## Checking that something fails

```blood
let refused = try { let _ = store.place(bad)?; false } catch { vein.Error.Invalid { .. } => true, _ => ? }
assert refused
```
