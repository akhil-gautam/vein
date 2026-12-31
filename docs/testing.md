# Testing

Tests send requests straight to your app, with no server, no sockets and no database to set up.

```blood
/// The posts API.
namespace blog.posts

test "a post needs a title" {
    provide { std.sys.Clock.Test, std.sys.Random.Fixed, std.Log.Null, sql.sqlite.MemoryWith(migrations: blog.migrations()), blog.App, vein.Rack } {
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
| `std.sys.Clock.Test` | A clock that doesn't depend on the real time |
| `std.sys.Random.Fixed` | The same random numbers on every run |
| `std.Log.Null` | Drops the logs |
| `sql.sqlite.MemoryWith(migrations: blog.migrations())` | A new in-memory database, already migrated |
| `blog.App, vein.Rack` | Your app |

Every test gets a new database, so tests can't affect each other, and there's nothing to clean up. Add middleware after `vein.Rack` if you're testing it. If your `App` takes parameters, pass test values: `store.App("s3cret")`.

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

For setup you repeat, write a function and name what it uses:

```blood
fn add_post(title: str) -> http.Response needs { http.App } {
    vein.request(.Post, "/posts", body: "{\"title\":\"$title\",\"body\":\"Hi\"}")
}
```

## Checking that something fails

```blood
let refused = try { let _ = store.place(bad)?; false } catch { vein.Error.Invalid { .. } => true, _ => ? }
assert refused
```
