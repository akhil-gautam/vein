# Associations

An association is a function that says which column points where:

```blood
/// The author of a book, in `books.author_id`.
pub fn book_author() -> vein.BelongsTo<Book, Author> { vein.belongs_to("author_id") }
```

Vein's generators write it as `Book.author()`, in `models/book.blood`, for a field `author:references`. That one function serves both directions: Rails' `belongs_to :author` on the book, and `has_many :books` on the author.

```blood
let author = vein.parent(ink, Book.author())?                            // ink.author: an Option<Author>
let books = vein.children(ann, Book.author())?.order("title").all()?     // ann.books.order(:title)
let first = vein.child(ann, Book.author())?                              // has_one: an Option<Book>
```

Nothing loads by itself. You always see where a query runs.

| Rails | Vein |
|---|---|
| `book.author` | `vein.parent(book, Book.author())?` |
| `author.books` | `vein.children(author, Book.author())?`, a [query](queries.md) to refine |
| `author.book`, with `has_one` | `vein.child(author, Book.author())?` |
| `author.books.count`, `.empty?` | `.count()?`, `!….exists()?` |
| `author.books.find(id)` | `.where_eq("id", id).first_or_fail()?` |
| `author.books.create!(..)` | `book.author_id = .Some(author.id)`, then `vein.create(book)?` |
| `author.books.build(..)` | the same without `create` |
| `book.author = other` | `edited.author_id = .Some(other.id)`, then `vein.update(book, edited)?` |
| `author.books.delete(book)` | `edited.author_id = .None`, then `vein.update(book, edited)?` |
| `author.books.destroy_all` | `vein.destroy_all(vein.children(author, Book.author())?)?` |
| `book.reload_author` | call `vein.parent` again. Nothing is cached |

In the migration, `vein.references("author_id", "authors")` makes the column, its foreign key and its index.

## Many at once

Asking for the author of each of 25 books takes 25 queries. This takes one, whatever the number of books. It's Rails' `includes`:

```blood
let authors = vein.load_parents(books, Book.author())?
for book in books {
    if authors.of(book) is .Some(author) { std.sys.Stdio.eprintln("${book.title} by ${author.name}") }
}
```

And the other way round. The last argument filters and sorts the children:

```blood
let theirs = vein.load_children(people, Book.author(), vein.from<Book>().order("-created_at"))?
for author in people { std.sys.Stdio.eprintln("${author.name}: ${theirs.of(author).len()} books") }
```

For only the first few of each, add how many. The database picks them, so the others are never sent:

```blood
let newest = vein.load_children(people, Book.author(), vein.from<Book>().order("-created_at"), 3)?
```

To go deeper (`includes(books: :reviews)`), load the next level the same way, with the records you have.

## Through another table

A book has many topics and a topic has many books. A third model, `Label`, links them, with one `belongs_to` for each side:

```blood
pub fn label_book() -> vein.BelongsTo<Label, Book> { vein.belongs_to("book_id") }

pub fn label_topic() -> vein.BelongsTo<Label, Topic> { vein.belongs_to("topic_id") }
```

Go down with `children_of` and up with `parents_of`. Both give a query:

```blood
// book.topics
let labels = vein.children(ink, Label.book())?
let topics = vein.parents_of(labels, Label.topic()).order("name").all()?

// topic.books
let books = vein.parents_of(vein.children(art, Label.topic())?, Label.book()).all()?

// author.labels, through the author's books
let all = vein.children_of(vein.children(ann, Book.author())?, Label.book()).count()?
```

It's what `has_many :through`, `has_one :through` and `has_and_belongs_to_many` do in Rails. Vein always has a model for the link, so you can add columns to it later. `vein.create_join_table` [makes its table](migrations.md#tables-that-link-two-others).

To replace the whole set, as `book.topics = [..]` does:

```blood
fn set_topics(book: Book, wanted: [i64]) needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    let labels = vein.children(book, Label.book())?
    sql.tx_write { mut tx =>
        provide { sql.InTx(tx.id()) } {
            let _ = labels.clone().where_not_in("topic_id", wanted).delete_all()?
            let there: Vec<i64> = labels.pluck("topic_id")?
            for id in wanted {
                if !there.contains(id) { let _ = vein.create(Label { id: 0, book_id: book.id, topic_id: id })? }
            }
        }
    }?
}
```

## Belonging to one of several

A review is about an author or a book. Rails calls it `polymorphic: true`. The table has `subject_type` and `subject_id`, and the model one function for each kind:

```blood
pub fn review_author() -> vein.BelongsTo<Review, Author> { vein.belongs_to_any("subject", "Author") }

pub fn review_book() -> vein.BelongsTo<Review, Book> { vein.belongs_to_any("subject", "Book") }
```

The second argument is what `subject_type` holds. All other functions take it like any association:

```blood
let about_ink = vein.children(ink, Review.book())?.order("-stars").all()?
let review = vein.create(Review { id: 0, subject_type: "Book", subject_id: "${ink.id}", stars: 5 })?
let book = vein.parent(review, Review.book())?        // .None if the review is about an author
```

`subject_id` is `text` here, because authors have numbers and books have UUIDs. If all keys are of one type, use that type. The database can't check such a column with a foreign key.

## A table that points to itself

```blood
pub fn person_boss() -> vein.BelongsTo<Person, Person> { vein.belongs_to("boss_id") }
```

```blood
let boss = vein.parent(person, Person.boss())?
let team = vein.children(person, Person.boss())?.all()?
```

For a whole tree, see [Queries that build on queries](queries.md#queries-that-build-on-queries).

## Other columns

| Rails | Vein |
|---|---|
| `foreign_key: :writer_id` | `vein.belongs_to("writer_id")` |
| `primary_key: :code` | `vein.belongs_to<Book, Author>("author_code").references("code")` |
| `class_name:` | the types say it |
| `foreign_key: [:shop_id, :number]` | `.references("number").and_by("shop_id", "shop_id")` |

An order that is known by its shop and a number in that shop:

```blood
pub fn line_order() -> vein.BelongsTo<Line, Order> {
    vein.belongs_to<Line, Order>("order_number").references("number").and_by("shop_id", "shop_id")
}
```

To find rows by several columns together, use `where_in_keys`. This finds orders 7 and 9 of shop 1:

```blood
let pairs: Vec<Vec<vein.Key>> = [[vein.key(1i64), vein.key(7i64)], [vein.key(1i64), vein.key(9i64)]]
let found = vein.from<Order>().where_in_keys(["shop_id", "number"], pairs)?.all()?
```

## Joining

```blood
// Books by authors called Ann.
let hers = vein.from<Book>().joins(Book.author()).where_eq("authors.name", "Ann").all()?

// Authors with a book under 5, each once.
let cheap = vein.from<Author>().joins_children(Book.author()).where_lt("books.price", 5i64).distinct().all()?

// Authors with any book, and with none: where.associated and where.missing.
let busy = vein.from<Author>().with_children(Book.author()).all()?
let idle = vein.from<Author>().without_children(Book.author()).all()?
```

`left_joins` and `left_joins_children` keep rows that have nothing on the other side. For any other join, `.join(sql"JOIN ...")` takes SQL.

## Counting and touching the parent

A model says in `upkeep` what its parents keep up to date about it, in the same transaction as each write:

```blood
fn upkeep() -> Vec<vein.Upkeep> {
    [
        vein.Upkeep.count(Book.author(), "books_count"),   // counter_cache: true
        vein.Upkeep.touch(Book.author()),                  // touch: true
    ]
}
```

The count follows a book that moves to another author. After changing rows with SQL, put it right with `vein.reset_count(vein.key(ann.id), Book.author(), "books_count")?`.

## When the parent goes

A model says in `dependents` what happens to its children when it's destroyed:

```blood
fn dependents() -> Vec<vein.Dependent> {
    [vein.Dependent.restrict(Refund.order()), vein.Dependent.delete(Line.order())]
}
```

| Vein | Rails | What happens |
|---|---|---|
| `vein.Dependent.delete(a)` | `dependent: :delete_all` | Deletes them with one statement. Their callbacks don't run |
| `vein.Dependent.nullify(a)` | `dependent: :nullify` | Empties their foreign key |
| `vein.Dependent.restrict(a)` | `dependent: :restrict_with_error` | Refuses, with 409, while there are any |

For `dependent: :destroy`, with the children's own callbacks, call `vein.destroy_all` on them first, in the same transaction.

Or leave it to the database, which then does it for every program: `vein.references("author_id", "authors").on_delete(.Cascade)`. Without either, deleting a row that others point to answers 409.

## A record with its children in one request

Rails' `accepts_nested_attributes_for`. `p.list("books")` gives one `vein.Params` for each object in the list, and `p.object("address")` the one in a single object:

```blood
fn create_with_books(mut p: vein.Params) -> Author needs { sql.Db, std.sys.Clock } fails { vein.Error, sql.Error } {
    let wanted = vein.build<Author>(mut p)?
    let books: Vec<Book> = []
    for part in move p.list("books")? {
        let one = part
        books.push(vein.build<Book>(mut one)?)
    }
    sql.tx_write { mut tx =>
        provide { sql.InTx(tx.id()) } {
            let author = vein.create(wanted)?
            for book in books {
                let mine = book.clone()
                mine.author_id = .Some(author.id)
                let _ = vein.create(mine)?
            }
            author
        }
    }?
}
```

## Scopes of an association

A function that takes the owner:

```blood
pub fn in_print(author: Author) -> vein.Relation<Book> fails { sql.Error } {
    vein.children(author, Book.author())?.where_eq("status", Status.InPrint)
}
```

## One that you want to get rid of

Rails marks an association with `deprecated: true`, to find out who still uses it. In Vein, delete it, and the compiler shows every use. If you can't change them all at once, keep it in a function that writes to the log:

```blood
/// Deprecated: use `in_print`.
fn all_books(author: Author) -> vein.Relation<Book> needs { std.Log } fails { sql.Error } {
    std.Log.warn("all_books is deprecated: use in_print")
    vein.children(author, Book.author())?
}
```
