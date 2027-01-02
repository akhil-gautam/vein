# Validations

`validate` runs before every `create`, `save` and `update`. Each check that fails adds a message under a field name, and the request answers [422 with all of them](errors.md).

```blood
impl vein.Model for Review {
    fn blank() -> Review { Review { id: 0, subject_type: "", subject_id: "", stars: 0 } }
    fn assign(mut review: Review, mut p: vein.Params) { p.set("stars", mut review.stars) }

    fn validate(review: Review, mut errors: vein.Errors) {
        errors.range("stars", review.stars, min: 1, max: 5)
        errors.inclusion("subject_type", review.subject_type, ["Author", "Book"])
    }
}
```

## Checks

| Check | Message | Rails |
|---|---|---|
| `errors.presence("title", x)` | can't be blank | `presence` |
| `errors.required("author_id", x)` | can't be blank, for an `Option` | `presence`, `belongs_to` |
| `errors.absence("nickname", x)` | must be blank | `absence` |
| `errors.length("title", x, min: 2, max: 80)` | is too short (minimum is 2 characters), is too long (maximum is 80 characters) | `length` |
| `errors.range("stars", x, min: 1, max: 5)` | must be greater than or equal to 1, must be less than or equal to 5 | `numericality`, `inclusion: 1..5` |
| `errors.odd("n", x)`, `errors.even("n", x)` | must be odd, must be even | `numericality` |
| `errors.compare("ends_on", x, .Greater, y)` | must be greater than 2026-12-31 | `comparison` |
| `errors.inclusion("size", x, ["s", "m"])` | is not included in the list | `inclusion` |
| `errors.exclusion("slug", x, ["admin"])` | is reserved | `exclusion` |
| `errors.email("email", x)` | is not an email address | `format` |
| `errors.acceptance("terms", x)` | must be accepted | `acceptance` |
| `errors.confirmation("email", x, again)` | doesn't match email, under `email_confirmation` | `confirmation` |
| `errors.nested("address", x)` | the errors of another record, as `address.city` | `validates_associated` |
| `errors.check("sku", ok, "can't contain spaces")` | your own | custom methods, `format` |
| `errors.add("sku", "is discontinued")`, `errors.add_base("is closed")` | your own, always | `errors.add` |

`min` and `max` are both optional. `length` counts characters, not bytes. `email` only checks the shape: one `@` with text on both sides.

`compare` takes two values of any type with an order, and one of `.Less`, `.AtMost`, `.Equal`, `.Other`, `.AtLeast` and `.Greater`:

```blood
let errors = vein.Errors.new()
let limit = vein.Decimal.from_i64(1000)
errors.compare("price", ink.price, .AtMost, limit)
errors.check("title", !ink.title.contains("  "), "has two spaces in a row")
```

Whether a number is a number (`numericality`, `only_integer`) is already checked: a request with text for an `i64` answers 422 before `validate` runs.

## Optional fields and conditions

Look inside an optional field first. It's what `allow_nil` and `if:` are for in Rails:

```blood
if ink.released_on is .Some(day) {
    errors.compare("released_on", day, .AtMost, vein.Date.today())
}
```

`validate` itself can't read the clock or the database, so it always gives the same answer for the same record. Do such checks in the controller or in a function of your own, which fails with `vein.Error.Invalid { errors }`.

`validate_new` adds checks for a new record and `validate_saved` for one that was saved before: Rails' `on: :create` and `on: :update`. For a context of your own, such as publishing, write a function:

```blood
pub fn check_ready(book: Book) fails { vein.Error } {
    let errors = vein.Errors.new()
    errors.check("pages", book.pages > 0, "must be counted first")
    errors.required("released_on", book.released_on)
    if !errors.is_empty() { fail vein.Error.Invalid { errors } }
}
```

To share a rule between models, write a function that takes `mut errors: vein.Errors`.

## Uniqueness

```blood
fn unique() -> Vec<vein.Unique> {
    let email = vein.unique(["email"])
    email.ignore_case = true
    let slug = vein.unique(["slug", "blog_id"])
    slug.message = "is used by another post of this blog"
    slug.among = .Some(sql"discarded_at IS NULL")
    [email, slug]
}
```

It goes in `impl vein.Model`. Vein looks for a clash before it writes, and answers 422.

**Give the columns a unique index as well.** Two requests can both look first and find nothing. Then the index stops the second one, which answers 409.

## Without saving

```blood
vein.validate(ink)?                       // fails with Error.Invalid

let errors = vein.Errors.new()            // or look at the errors yourself
vein.Model.validate(ink, mut errors)
if errors.has("title") { std.sys.Stdio.eprintln("${errors.on("title")}") }
```

| Call | Gives | Rails |
|---|---|---|
| `errors.is_empty()` | Whether it's valid | `valid?` |
| `errors.len()` | How many messages | `errors.size` |
| `errors.has("title")` | Whether the field has any | `errors.include?` |
| `errors.on("title")` | Its messages | `errors[:title]` |
| `errors.clear()` | Nothing. It drops all | `errors.clear` |

## Skipping them

`vein.insert_all`, `upsert_all`, `update_column`, `increment`, `touch`, `toggle`, `query.update_all` and plain SQL don't validate. Rules that must always hold belong in the database too: `NOT NULL`, `CHECK`, a unique index, a foreign key. See [Migrations](migrations.md).

## Kinds of errors

Every message from a check has a kind: `blank`, `present`, `too_short`, `too_long`, `inclusion`, `exclusion`, `email`, `accepted`, `confirmation`, `odd`, `even`, `taken`, `type`, or a comparison such as `greater_than_or_equal_to`.

```blood
errors.presence("title", "")
assert errors.is_kind("title", "blank")                     // errors.of_kind?(:title, :blank)
errors.add_kind("code", "expired on Monday", kind: "expired", value: "Monday")
assert errors.full_messages() == ["Title can't be blank", "Code expired on Monday"]
```

## Other languages

Give each kind its text, for every language you have. `%{count}` is the value that the message mentions, and `title.blank` is for one field only:

```blood
fn messages() -> vein.Catalog {
    vein.Catalog.new()
        .add("de", [
            ("blank", "muss ausgefüllt werden"),
            ("too_short", "ist zu kurz (mindestens %{count} Zeichen)"),
            ("title.blank", "braucht einen Titel"),
        ])
        .add("fr", [("blank", "doit être rempli(e)")])
}
```

Provide `vein.Translated(messages())` in `main.blood`, between `App` and `vein.Rack`. Each 422 is then in the language that the request's `Accept-Language` prefers. What has no translation stays in English. To translate somewhere else, call `messages().translate(errors, "de")`. For any other text, such as [a mail's](mail.md#other-languages), there's `messages().text("de", "title")`.
