# ActiveRecord, section by section

What each section of the [Rails guides](https://guides.rubyonrails.org) about ActiveRecord becomes in Vein on PostgreSQL. The examples behind the links run against a real PostgreSQL in Vein's tests.

- **Yes** means that Vein has it.
- **Differently** means that you get the same result another way, which the row names.
- **No** means that it's missing.

The two rows that say **No** are about HTML, which Vein doesn't serve. Blood has no metaprogramming and no reflection at run time, so nothing appears by naming convention: you write or generate each function.

## Basics

| Rails | | Vein |
|---|---|---|
| Models, naming and schema conventions | Yes | [Models](models.md). Generators pluralise the table's name, and `@sql.Table(name: ..)` sets any other |
| Namespaced models | Yes | Blood namespaces |
| Overriding the table's name and primary key | Yes | [Other keys](models.md#other-keys) |
| Create, read, update, delete | Yes | [Creating](models.md#creating), [Reading](models.md#reading), [Updating](models.md#updating), [Deleting](models.md#deleting) |
| `attributes`, `attribute_names` | Differently | Struct fields. `sql.Row.columns<Book>()` gives the names |
| `assign_attributes`, mass assignment | Yes | [`assign`](models.md#what-a-request-may-set) |
| `alias_attribute` | Differently | A function |
| Dirty tracking: `changed`, `changes` | Yes | `vein.changed(before, after)?`, `vein.changes(before, after)?`. You hold both versions |
| `saved_changes`, `attribute_previously_was` | Differently | The same two functions, after the write |
| Serialization, `as_json(only: ..)` | Yes | [JSON](models.md#json) |
| The attributes API and custom types | Yes | [Your own](types.md#your-own) |
| `has_secure_password`, `has_secure_token` | Yes | [Passwords](encryption.md#passwords), [Tokens](encryption.md#tokens) |
| Translation of messages (I18n) | Yes | [Other languages](validations.md#other-languages) |
| `human_attribute_name` | Yes | `errors.full_messages()` |
| `to_param`, `to_key`, `to_partial_path`, lint tests | Differently | `vein.id_of(record)?`. The others serve HTML |

## Migrations

| Rails | | Vein |
|---|---|---|
| Generating: create, add and remove columns, references | Yes | [Adding one](migrations.md#adding-one) |
| `create_table`, `create_join_table` | Yes | [Tables](migrations.md#tables) |
| `change_table`, also `bulk: true` | Yes | [`vein.change_together`](migrations.md#several-changes-to-one-table) |
| `add_column`, `change_column`, `change_column_default`, `change_column_null`, `rename_column`, `remove_column` | Yes | [Changes](migrations.md#changes) |
| Column modifiers: `null`, `default`, `limit`, `precision`, `scale`, `comment`, `collation`, `array` | Yes | `.optional()`, `.default(..)`, `.Varchar(n)`, `.Decimal { .. }`, `.comment(..)`, `.collate(..)`, `vein.array_of(..)` |
| Foreign keys: `on_delete`, `on_update`, `deferrable`, `validate: false` | Yes | [Foreign keys and rules](migrations.md#foreign-keys-and-rules) |
| Composite primary keys | Yes | `vein.create_table_keyed` |
| `execute` | Yes | `vein.execute(up, down)` |
| `change`, `up` and `down`, `reversible` | Yes | Each change undoes itself. `vein.execute` takes both directions |
| `IrreversibleMigration` | Yes | `vein.execute(up)` without `down` |
| `revert` | Yes | `vein.reverting(..)` |
| `disable_ddl_transaction!`, `algorithm: :concurrently` | Yes | [Tables in heavy use](migrations.md#tables-in-heavy-use) |
| `db:migrate`, `rollback`, `redo`, `up`, `down`, `status`, `version`, `seed`, `prepare` | Yes | [Running them](migrations.md#running-them) |
| `db:create`, `db:drop`, `db:setup`, `db:reset` | Differently | `createdb` and `dropdb`, then `db:prepare` |
| `structure.sql`, `db:schema:dump`, `db:schema:load` | Yes | [`db:dump` and `db:load`](migrations.md#the-schema-as-it-is) |
| `schema.rb` | Differently | The same file, in SQL |
| Data migrations | Yes | [Changing data](migrations.md#changing-data) |
| Migration versions (`Migration[8.2]`) | Differently | The same line always writes the same SQL |
| Execution strategies | Yes | [`migrating`](migrations.md#what-it-says-and-runs) in your `App` |
| `say_with_time`, `suppress_messages`, `VERBOSE` | Differently | Each migration says how long it took. `VERBOSE=false` is silent |
| Migrations from engines | Differently | A package exports a list of migrations, and you append it to yours |
| UUID primary keys | Yes | `vein.uuid_id()`, `vein g model --uuid` |

## Validations

| Rails | | Vein |
|---|---|---|
| `presence`, `absence`, `length`, `numericality`, `inclusion`, `exclusion`, `comparison`, `acceptance`, `confirmation` | Yes | [Checks](validations.md#checks) |
| `format` | Differently | `errors.email`, or `errors.check` with any condition |
| `uniqueness`, with `scope`, `conditions`, `case_sensitive` | Yes | [Uniqueness](validations.md#uniqueness) |
| `validates_associated` | Yes | `errors.nested` |
| `validates_with`, `validates_each`, custom validators | Differently | A function that takes `mut errors: vein.Errors` |
| `allow_nil`, `allow_blank`, `if`, `unless`, `with_options` | Differently | [An `if`](validations.md#optional-fields-and-conditions) |
| `on: :create`, `on: :update` | Yes | `validate_new`, `validate_saved` |
| Custom contexts | Differently | A function |
| `message` | Yes | `errors.check`, `errors.add`, and `message` of `vein.unique` |
| `valid?`, `errors[]`, `add`, `:base`, `size`, `clear` | Yes | [Without saving](validations.md#without-saving) |
| `errors.where`, `of_kind?`, `full_messages`, error types | Yes | [Kinds of errors](validations.md#kinds-of-errors) |
| Skipping validations | Yes | [Skipping them](validations.md#skipping-them) |

## Callbacks

| Rails | | Vein |
|---|---|---|
| `before_validation`, `before_save`, `before_create`, `before_update` | Yes | [Callbacks](models.md#callbacks) |
| `after_create`, `after_update`, `after_save`, `before_destroy`, `after_destroy` | Yes | The same. They return SQL that runs with the write |
| `after_validation`, `around_*`, `after_find`, `after_initialize`, `after_touch` | Differently | Call a function where you do that |
| `after_commit`, `after_rollback`, `after_all_transactions_commit` | Differently | Code after `vein.create` or after the transaction. `vein.notify` is sent on commit only |
| Conditional callbacks | Differently | An `if` in the function |
| `throw :abort` | Differently | An error in `validate`, or `vein.Dependent.restrict` |
| Skipping and suppressing callbacks | Yes | `insert_all`, `update_column`, `update_all`, `delete` and `delete_all` run none |
| Association callbacks, callback objects | Differently | The link's own model has callbacks |

## Associations

| Rails | | Vein |
|---|---|---|
| `belongs_to`, `has_one`, `has_many` | Yes | [Associations](associations.md) |
| `has_many :through`, `has_one :through` | Yes | [Through another table](associations.md#through-another-table) |
| `has_and_belongs_to_many` | Differently | The same, with a model for the link |
| Polymorphic | Yes | [Belonging to one of several](associations.md#belonging-to-one-of-several) |
| Self joins | Yes | [A table that points to itself](associations.md#a-table-that-points-to-itself) |
| Composite keys | Yes | [Other columns](associations.md#other-columns) |
| Methods such as `build_author`, `books <<`, `book_ids=` | Differently | [The table](associations.md#associations) has each one. `set_topics` replaces a whole set |
| `class_name`, `foreign_key`, `primary_key`, `join_table` | Yes | Arguments and types |
| `dependent` | Yes | [When the parent goes](associations.md#when-the-parent-goes). `:destroy` is a call to `vein.destroy_all` |
| `counter_cache`, `touch`, `reset_counters` | Yes | [Counting and touching the parent](associations.md#counting-and-touching-the-parent) |
| `optional`, `required` | Yes | `Option<i64>` or `i64` |
| `validate`, `autosave` | Differently | `errors.nested`, and [one function](associations.md#a-record-with-its-children-in-one-request) that saves both |
| `inverse_of` | Differently | Nothing is cached, so nothing can disagree |
| `deprecated: true` | Differently | The compiler finds every use, or [log them](associations.md#one-that-you-want-to-get-rid-of) |
| Scopes and extensions of an association | Yes | [Functions](associations.md#scopes-of-an-association) |
| A limit per owner when loading many | Yes | [Many at once](associations.md#many-at-once) |
| Caching and `reload` | Differently | You hold what you loaded |
| `accepts_nested_attributes_for` | Differently | [One function](associations.md#a-record-with-its-children-in-one-request) |
| Single-table inheritance | Yes | [Several models in one table](models.md#several-models-in-one-table) |
| Delegated types | Differently | Two tables and a polymorphic association |

## Queries

| Rails | | Vein |
|---|---|---|
| `find`, `find_by`, `take`, `first`, `last`, `sole` | Yes | [Finding](queries.md#finding) |
| `find_each`, `find_in_batches`, `in_batches` | Yes | [Large tables](queries.md#large-tables) |
| `where` with values, ranges, lists, `NULL` and SQL | Yes | [Filtering](queries.md#filtering) |
| `where.not`, `or`, `and`, `invert_where` | Yes | `where_not`, `or`, another `where`, `invert` |
| `order`, `reorder`, `reverse_order`, `in_order_of`, `limit`, `offset`, `distinct` | Yes | [Sorting and slicing](queries.md#sorting-and-slicing) |
| `select`, `reselect`, `pluck`, `pick`, `ids` | Yes | [Only some columns](queries.md#only-some-columns) |
| `group`, `regroup`, `having` | Yes | The same |
| `unscope`, `only`, `except`, `rewhere`, `unscoped` | Yes | [Changing a query](queries.md#filtering) |
| `none`, `merge`, `from`, `with`, `with_recursive`, `annotate` | Yes | `from` is `from_query` |
| `optimizer_hints` | Yes | `.optimizer_hint("IndexScan(books)")` |
| `extending` | Differently | A function that takes the query |
| `readonly` | Differently | `sql.ReadOnly`. A record writes nothing until you call `vein.update` |
| `lock`, `with_lock`, `lock_version` | Yes | [Locking](models.md#locking) |
| `joins`, `left_outer_joins`, `where.associated`, `where.missing` | Yes | [Joining](associations.md#joining) |
| `includes`, `preload`, `eager_load` | Yes | [Many at once](associations.md#many-at-once) |
| `strict_loading` | Differently | Always so: nothing loads by itself |
| Scopes, `default_scope` | Yes | [Scopes](queries.md#scopes) |
| `Model.scoping { .. }` | Differently | Pass the query along |
| `find_or_create_by`, `create_or_find_by`, `find_or_initialize_by` | Yes | [Creating](models.md#creating) |
| `find_by_sql`, `select_all` | Yes | [SQL](queries.md#sql) |
| `exists?`, `any?`, `many?`, `count`, `sum`, `average`, `minimum`, `maximum` | Yes | [Counting and adding up](queries.md#counting-and-adding-up) |
| `explain`, with `analyze` | Yes | [What the database does](queries.md#what-the-database-does) |
| `load_async` | Differently | `sql`'s batch sends several queries in one trip, as `c.paginate` does |

## PostgreSQL

| Rails | | Vein |
|---|---|---|
| `bytea`, arrays, `hstore`, `json`, `jsonb`, ranges, enums, UUID, intervals, timestamps | Yes | [Column types](types.md) |
| Composite, bit string, network, geometric, `money`, `ltree`, XML types | Differently | `str`, in PostgreSQL's own text form |
| Generated columns | Yes | `.generated(..)` and [`generated`](models.md#columns-the-database-fills-in) |
| Deferrable foreign keys, unique and exclusion constraints | Yes | [Foreign keys and rules](migrations.md#foreign-keys-and-rules) |
| Full-text search | Yes | [Full-text search](types.md#full-text-search) |
| Views and materialized views | Yes | [Views](types.md#views) |
| Partial, expression, `INCLUDE`, GIN, GiST and BRIN indexes, `NULLS NOT DISTINCT` | Yes | [Indexes](migrations.md#indexes) |
| `insert_all`, `upsert_all` | Yes | [Many rows at once](models.md#many-rows-at-once) |
| Advisory locks | Yes | [Locking](models.md#locking) |
| `NOTIFY` | Yes | `vein.notify` |
| `LISTEN` | Yes | [Listening](databases.md#listening), with Blood's `pg` |
| Table partitioning, inheritance, table options | Yes | [Partitions and table options](migrations.md#partitions-and-table-options) |
| Structure dumps | Yes | `db:dump`, or `pg_dump` for partitions and policies |

## Composite keys

| Rails | | Vein |
|---|---|---|
| `primary_key: [:shop_id, :id]`, `find([1, 2])` | Yes | [Other keys](models.md#other-keys) |
| `where` on several keys at once | Yes | [`where_in_keys`](associations.md#other-columns) |
| Associations between such models | Yes | [Other columns](associations.md#other-columns) |
| Composite ids in URLs | Yes | [`c.keys` and `vein.url_key`](models.md#other-keys) |
| Fixtures | Yes | [Fixtures](testing.md#setting-up-data) |
| Forms | No | HTML isn't part of Vein |

## Encryption

| Rails | | Vein |
|---|---|---|
| `encrypts`, deterministic or not | Yes | [Encrypted columns](encryption.md#encrypted-columns) |
| Querying, uniqueness, ignoring case | Yes | [Looking a value up](encryption.md#looking-a-value-up) |
| Filtering from logs | Yes | Always |
| Previous keys, rotation | Yes | [Changing the key](encryption.md#changing-the-key) |
| Unencrypted data | Yes | [Encrypting a column that has rows](encryption.md#encrypting-a-column-that-has-rows) |
| A key per attribute | Yes | Another `vein.Cipher` |
| Encryption contexts, protected mode | Differently | Use the cipher or don't: nothing decrypts by itself |
| Derived keys, envelope encryption, compression | Yes | [Other ways to make a cipher](encryption.md#other-ways-to-make-a-cipher) |
| Custom key providers, key references | Differently | Make a cipher with the key, from wherever you keep it. Each of its keys is tried |
| Action Text | No | HTML isn't part of Vein |

## Several databases

| Rails | | Vein |
|---|---|---|
| A second database, and models in it | Yes | [A second database](databases.md#a-second-database) |
| A replica, `connected_to(role: :reading)`, `prevent_writes` | Yes | [Reading from a replica](databases.md#reading-from-a-replica) |
| Migrations for each | Differently | `vein.migrate(list)?`, with that database provided |
| `connected_to(shard: ..)` | Differently | [Shards](databases.md#shards) |
| Automatic role switching, reading your own writes | Yes | [Switching by itself](databases.md#switching-by-itself) |
| Automatic shard switching | Yes | [Shards](databases.md#shards) |
| Associations across databases (`disable_joins`) | Differently | `where_in` with the keys |
| Schema cache | Differently | The struct lists the columns when it's compiled |

## Transactions and tests

| Rails | | Vein |
|---|---|---|
| `transaction`, nested with `requires_new`, isolation levels | Yes | [Transactions](models.md#transactions) |
| Transactional tests | Differently | Each test has an in-memory database of its own. See [Testing](testing.md) |
| Fixtures | Yes | [Setting up data](testing.md#setting-up-data) |
