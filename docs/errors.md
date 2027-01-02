# Errors

An action stops by failing, and Vein answers with the matching status:

```blood
if product.stock < order.quantity {
    fail vein.Error.Conflict { detail: "Only ${product.stock} left" }
}
```

Error bodies follow [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457), with the content type `application/problem+json`:

```json
{"status":409,"title":"Conflict","detail":"Only 1 left"}
```

## Failures you raise

| Failure | Status |
|---|---|
| `vein.Error.BadRequest { detail }` | 400 |
| `vein.Error.Unauthorized { detail }` | 401, with `WWW-Authenticate: Bearer` |
| `vein.Error.Forbidden { detail }` | 403 |
| `vein.Error.NotFound { detail }` | 404 |
| `vein.Error.Conflict { detail }` | 409 |
| `vein.Error.Invalid { errors }` | 422 |

The client sees `detail`, so keep private information out of it. For any other status, return a response: `c.render(429, body)`.

## Invalid records

A 422 lists the messages by field. Wrong types and failed validations arrive together:

```json
{
  "status": 422,
  "title": "Unprocessable Content",
  "detail": "Validation failed",
  "errors": {
    "price": ["must be an integer"],
    "name": ["can't be blank"]
  }
}
```

To raise one yourself:

```blood
let errors = vein.Errors.new()
errors.add("code", "has expired")
fail vein.Error.Invalid { errors }
```

## Database failures

| Cause | Status |
|---|---|
| A value that a [`unique()` rule](validations.md#uniqueness) covers is taken | 422, with the field |
| A `UNIQUE` value already exists, without such a rule | 409 |
| A foreign key points at nothing, or the row is still in use | 409 |
| Another constraint failed, such as `CHECK` | 422 |
| Someone else saved the record first, with [`lock_version`](models.md#locking) | 409 |
| The database is busy, timed out or can't be reached | 503, with `Retry-After: 1` |
| `vein.Error.Unavailable { detail }`, also when the [file storage](storage.md) can't be reached | 503, with `Retry-After: 1` |
| Anything else, such as invalid SQL | 500 |

The response never says what went wrong inside the database. For 500 and 503, the log does, with the action's name.

## Failures Vein raises

| Cause | Status |
|---|---|
| The body isn't JSON, or isn't an object | 400 |
| A bad `page`, `per_page`, `sort` or `after`, or a page [too far on](controllers.md#lists) | 400 |
| No route matches the path, or the id can't be one of that model | 404 |
| The path exists, but not for this method | 405, with `Allow` |
| The body is larger than 1 MiB | 413 |
| A route names a controller or action that nothing handles | 500, and the name is logged |

The server refuses a 413 before your app sees the request, so its body isn't problem+json.

## Handling a failure yourself

`catch` picks out the failures you name and passes on the rest with `_ => ?`:

```blood
let post = try { vein.find<blog.Post>(id)? } catch {
    vein.Error.NotFound { .. } => return c.render(200, "nothing yet"),
    _ => ?,
}
```
