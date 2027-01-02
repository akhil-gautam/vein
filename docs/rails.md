# Vein for Rails developers

The ideas carry over. The main difference is that Blood is compiled: mistakes show up in `blood check` rather than at runtime, and there's no metaprogramming, so nothing appears by naming convention alone.

This page has what you look up most. [ActiveRecord, section by section](activerecord.md) goes through the Rails guides and says where each feature is, or that it's missing.

## Commands

| Rails | Vein |
|---|---|
| `gem install rails` | [the install script](../README.md#install) |
| `rails new shop --api` | `vein new shop` |
| `bundle install` | `blood pkg lock` |
| `rails g scaffold post title:string` | `vein g scaffold post title:str` |
| `rails g model`, `controller`, `migration` | `vein g model`, `controller`, `migration` |
| `rails server` | `blood run shop.main` |
| `rails routes` | `blood run shop.main -- routes` |
| `rails db:migrate` | `blood run shop.main -- db:migrate` |
| `rails db:migrate:status` | `blood run shop.main -- db:status` |
| `rails test` | `blood test` |
| `rubocop` | `blood lint` |
| `rails db:rollback`, `db:seed`, `db:prepare` | `blood run shop.main -- db:rollback`, `db:seed`, `db:prepare` |
| `rails db:create`, `db:drop` | PostgreSQL's `createdb`, `dropdb` |
| `rails console`, `rails destroy` | none |

## Files

| Rails | Vein |
|---|---|
| `Gemfile`, `Gemfile.lock` | `package.blood`, `package.lock` |
| `config/routes.rb` | `routes.blood` |
| `config/application.rb`, `config/database.yml` | `main.blood` |
| `app/models/post.rb` | `models/post.blood` |
| `app/controllers/posts_controller.rb` | `controllers/posts.blood` |
| `db/migrate/*.rb` | `db/migrations.blood` |
| `db/seeds.rb` | `seed` in `main.blood` |
| `db/schema.rb` | none. `db:schema` prints it |
| `test/` | `tests/` |

## Routes

| Rails | Vein |
|---|---|
| `resources :posts` | `r.resources("posts")` |
| `resources :posts, only: [:index]` | `r.resources("posts", only: ["index"])` |
| `namespace :api` | `r.namespace("/api") { mut r => ... }` |
| nested `resources` | `r.nested("posts", "post_id") { mut r => ... }` |
| `get "/about", to: "pages#about"` | `r.get("/about", "pages#about")` |
| `root "home#index"` | `r.get("/", "home#index")` |

## Controllers

| Rails | Vein |
|---|---|
| `params[:id]` | `c.id()?` |
| `params[:q]` from the query string | `c.query("q")` |
| `params.require(:post).permit(:title)` | `c.params("post")?`, with `assign` in the model |
| `render json: post` | `c.render(200, post)` |
| `render json: post, status: :created, location: post` | `c.created(post, post.id)` |
| `head :no_content` | `c.no_content()` |
| `before_action :authenticate` | a call before the `match` in `call` |
| `authenticate_or_request_with_http_token` | `c.require_token(secret)?` |
| `rescue_from ActiveRecord::RecordNotFound` | built in: answers 404 |
| kaminari, pagy | `c.paginate(rows)?` |
| pagy's keyset pagination | `c.paginate_by_id(rows)?` |
| Puma's workers and threads | `PROCESSES` and `WORKERS` |
| serializers | a struct with `@derive(std.Json)` |

## Models

| Rails | Vein |
|---|---|
| `Post.new(title: "Hi")` | `Post { title: "Hi", ..vein.Model.blank<Post>() }` |
| `Post.create!(...)` | `vein.create(post)?` |
| `post.update!(...)` | change a copy, then `vein.update(post, edited)?` |
| `post.destroy!` | `vein.destroy_record(post)?` |
| `Post.find(7)` | `vein.find<Post>(vein.key(7i64))?` |
| `Post.find_by(slug: "hi")` | `vein.find_by<Post, str>("slug", "hi")?` |
| `Post.where(published: true)` | `vein.from<Post>().where_eq("published", true)` |
| `Post.where("views > ?", n)` | `vein.from<Post>().where(sql"views > $n")` |
| `.order(created_at: :desc)` | `.order("-created_at")` |
| `.limit(10).offset(20)` | the same |
| `.count`, `.exists?`, `.first` | `.count()?`, `.exists()?`, `.first()?` |
| `scope :live, -> { ... }` | a function that returns `vein.Relation<Post>` |
| `validates :title, presence: true` | `errors.presence("title", post.title)` |
| `validates :title, length: { maximum: 80 }` | `errors.length("title", post.title, max: 80)` |
| `validates :stars, inclusion: 1..5` | `errors.range("stars", review.stars, min: 1, max: 5)` |
| `validates :email, uniqueness: true` | `fn unique()` in the model, and a unique index |
| `belongs_to :author` | `fn Post.author() -> vein.BelongsTo<Post, Author>` |
| `post.author` | `vein.parent(post, Post.author())?` |
| `author.posts` | `vein.children(author, Post.author())?` |
| `Post.includes(:author)` | `vein.load_parents(posts, Post.author())?` |
| `has_many :through`, polymorphic | [the same functions](associations.md) |
| `enum :status, [...]` | [an enum](types.md#enums) |
| `encrypts`, `has_secure_password` | [`vein.Encrypted`, `vein.Password`](encryption.md) |
| `transaction do ... end` | [`sql.tx_write` with `sql.InTx`](models.md#transactions) |
| `before_save`, `after_create` and so on | [the same names](models.md#callbacks) |

## Jobs, mail and files

| Rails | Vein |
|---|---|
| `WelcomeJob.perform_later(user.id)` | [`vein_pulse.later(Welcome { user_id: user.id })?`](jobs.md) |
| `.set(wait: 1.hour)` | `after: 3600` |
| `retry_on`, `discard_on` | `attempts` and `wait` in `settings`, or fail with a `vein_pulse.Failure` |
| `config/recurring.yml` | `vein_pulse.cron("0 3 * * *", Cleanup {})` in `repeats` |
| `bin/jobs` | `shop jobs`. The server runs jobs too |
| `UserMailer.welcome(user).deliver_later` | [`vein_mail.later(UserWelcome { user_id: user.id })?`](mail.md). [Action Mailer, section by section](actionmailer.md) has the rest |
| `/rails/mailers` | `/vein/mails`, with `MAIL_PREVIEWS=true` |
| `has_one_attached :avatar` | [`vein_storage.one("avatar")`](storage.md) in `files` |
| `user.avatar.attach(file)` | `vein_storage.attach(user, "avatar", file)?` |
| `url_for(user.avatar)` | `vein_storage.url(user, "avatar")?` |
| `user.avatar.variant(resize_to_fill: [200, 200])` | `blob.url(transform: .Some(vein_storage.Transform { resize: .Fill { w: 200, h: 200 } }))` |
| `user.avatar.purge_later` | `vein_storage.purge_later(user, "avatar")?` |

## Things that will surprise you

- **`?` means "this can fail".** Put it after every call that can, or the program doesn't compile. It passes the failure up, like an exception you can see.
- **Nothing loads by itself.** You write where each query runs, so an N+1 is always visible.
- **`create`, `update` and `save` return the record.** They don't change the one you pass in.
- **A new controller needs a line in `main.blood`.** The generators add it.
- **A new column needs a new field.** The migration alone doesn't change the model.
- **The server doesn't reload.** Restart it after a change.
- **Ruby's optional arguments** look like this: `errors.length("title", post.title, max: 80)`.
