# Getting started

You'll build a small blog API with posts and comments, test it, and change its schema. [Install Blood and Vein](../README.md#install) first.

## 1. Create the project

```sh
vein new blog
cd blog
blood pkg lock
```

`vein new` writes the project. `blood pkg lock` downloads Vein and its dependencies and records their exact versions in `package.lock`. Commit that file.

```text
blog/
  AGENTS.md            notes for AI coding agents
  package.blood        dependencies, and what each is allowed to access
  main.blood           connects the database, controllers and middleware
  routes.blood         the route table
  db/migrations.blood  schema changes, oldest first
  tests/fakes.blood    what tests use in place of the real clock and log
```

`vein g` creates `models/` and `controllers/` when you need them.

## 2. Add posts

```sh
vein g scaffold post title:str body:str 'subtitle:str?' published:bool
```

Quote fields that end in `?`, or your shell will treat them as a file pattern. The `?` makes the field optional.

This writes the model, a migration, a controller with the REST actions, and a test. It also adds the routes. See them with:

```sh
blood run blog.main -- routes
```

```text
GET     /posts       posts#index
POST    /posts       posts#create
GET     /posts/{id}  posts#show
PATCH   /posts/{id}  posts#update
PUT     /posts/{id}  posts#update
DELETE  /posts/{id}  posts#destroy
```

## 3. Migrate and serve

```sh
blood run blog.main -- db:migrate
blood run blog.main
```

The database is a SQLite file, `blog.db`. The server listens on port 3000 until you press Ctrl-C. In a second terminal:

```sh
curl -X POST localhost:3000/posts -d '{"title":"Hello","body":"First post"}'
curl localhost:3000/posts
curl -X PATCH localhost:3000/posts/1 -d '{"published":true}'
curl -X DELETE localhost:3000/posts/1
```

If you send something wrong, the answer says what:

```console
$ curl -X POST localhost:3000/posts -d '{"title":"","published":"yes"}'
{"status":422,"title":"Unprocessable Content","detail":"Validation failed","errors":{"published":["must be true or false"],"title":["can't be blank"],"body":["can't be blank"]}}
```

A running server doesn't pick up code changes. After an edit, stop it and run it again.

## 4. Add comments that belong to a post

```sh
vein g scaffold comment post:references author:str body:str
blood run blog.main -- db:migrate
```

`post:references` adds a `post_id` column with a foreign key and an index, and the [association](associations.md) `Comment.post()`. A comment for a post that doesn't exist answers 409, and so does deleting a post that still has comments.

To put comments below their post, at `/posts/{post_id}/comments`, change `routes.blood`:

```blood
pub fn draw(mut r: vein.Routes) {
    r.resources("posts")
    r.nested("posts", "post_id") { mut r => r.resources("comments", only: ["index", "create"]) }
    // vein:routes
}
```

Then replace the contents of `controllers/comments.blood`, so that both actions stay inside the post:

```blood
/// Comments of one post.
namespace blog.comments

pub fn call(c: vein.Ctx) -> http.Response needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    let post = vein.find<blog.Post>(c.id("post_id")?)?
    match c.action {
        "index" => c.paginate(vein.children(post, blog.Comment.post())?)?,
        "create" => {
            let p = c.params("comment")?
            let draft = vein.build<blog.Comment>(mut p)?
            draft.post_id = post.id
            let comment = vein.create(draft)?
            c.created(comment, comment.id)
        },
        _ => fail c.no_action(),
    }
}
```

The post now comes from the path, so remove the `p.set("post_id", mut comment.post_id)` line from `models/comment.blood`. Otherwise a request body could set it too.

The test that came with the comments scaffold calls `/comments`, which no longer exists. Replace `tests/comments_tests.blood`:

```blood
/// Comments below their post.
namespace blog.comments

test "comments belong to their post" {
    provide { blog.Fakes, sql.sqlite.MemoryWith(migrations: vein.for_sqlite(blog.migrations())), blog.App, vein.Rack } {
        assert vein.request(.Post, "/posts", body: r#"{"title":"Hello","body":"First"}"#).status == 201
        assert vein.request(.Post, "/posts/1/comments", body: r#"{"author":"Ann","body":"Nice"}"#).status == 201
        assert vein.request(.Get, "/posts/1/comments").header("X-Total-Count") == .Some("1")
        assert vein.request(.Get, "/posts/2/comments").status == 404
    }
}
```

## 5. Validate more

Open `models/post.blood` and add to `validate`:

```blood
    fn validate(post: Post, mut errors: vein.Errors) {
        errors.presence("title", post.title)
        errors.length("title", post.title, max: 120)
        errors.presence("body", post.body)
    }
```

[Validations](validations.md) lists every check.

## 6. Test

```sh
blood check   # types, failures and permissions
blood test    # every test, each on its own in-memory database
blood lint
```

## 7. Change the schema

Add a column with a migration, then teach the model about it:

```sh
vein g migration add_views_to_posts 'views:int?'
```

That writes `vein.add_column("posts", vein.column("views", .Int).optional())` in `db/migrations.blood`. Posts exist already, so the column needs a value for them: replace `.optional()` with `.default("0")`.

In `models/post.blood`, add `pub views: i64,` to the struct and `views: 0,` to `blank`. Leave it out of `assign`, and no request can change it. Then run `db:migrate` again. `db:rollback` undoes it.

## Next

- [Controllers](controllers.md): everything an action can read and answer
- [Associations](associations.md) and [Queries](queries.md): reading records that belong together, filters and scopes
- [ActiveRecord, section by section](activerecord.md): what each Rails feature is called here
- [Configuration and deployment](deployment.md): build one program and run it on a server
- [`apps/store`](../apps/store): a larger example, with access tokens and a transaction
