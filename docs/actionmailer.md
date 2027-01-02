# Action Mailer, section by section

What each section of the [Rails guide](https://guides.rubyonrails.org/action_mailer_basics.html) about Action Mailer, and the options of [`ActionMailer::Base`](https://api.rubyonrails.org/classes/ActionMailer/Base.html), become in Vein. [Mail](mail.md) explains each with examples.

- **Yes** means that Vein has it.
- **Differently** means that you get the same result another way, which the row names.
- **No** means that it's missing.

## Writing mails

| Rails | | Vein |
|---|---|---|
| `rails g mailer User welcome reset_password` | Yes | `vein g mail user welcome reset_password`, with previews and tests |
| `ApplicationMailer` | Yes | `mails.blood` |
| `default from:`, `reply_to:`, headers, and defaults by lambda | Yes | `defaults`, which gets the letter and can look at it |
| `default to:` by lambda | Differently | `to` in the function that writes the mail |
| `mail(to:, cc:, bcc:, subject:)` | Yes | Fields of `vein_mail.Mail` |
| `headers["X-.."]` | Yes | `headers` |
| `:return_path` | No | The address of `from` is used |
| `with(user:)`, `params` | Differently | The fields of the struct. They're checked when the app is compiled |
| Instance variables in views | Differently | Ordinary variables, because the content is written in Blood |
| `email_address_with_name` | Yes | `vein_mail.address(email, name: name)` |
| Subject from I18n | Yes | `vein.Catalog.text`, for any text, not by naming convention |

## Content

| Rails | | Vein |
|---|---|---|
| HTML and text in one mail | Yes | Always. The text is made from the HTML, unless you write it |
| `parts_order` | Differently | Text first, as the standard says |
| `attachments["a.pdf"]`, with type | Yes | `vein_mail.attach` |
| Content that is encoded already | No | Vein encodes it |
| `attachments.inline`, `.url` | Yes | `vein_mail.inline`, `.url()` |
| Layouts, one per mailer or mail | Yes | The theme, or [HTML of your own](mail.md#html-of-your-own) |
| Ready-made parts, CSS moved into elements, dark mode (gems in Rails) | Yes | [How mails look](mail.md#how-mails-look) |
| `template_path`, `template_name`, `prepend_view_path` | Differently | Call another function |
| `body:` and `content_type:` without a template | Yes | `text`, or `html` |
| Other character sets than UTF-8 | No | |
| `default_url_options`, `asset_host` | Differently | `APP_HOST`, which `mails.blood` gets as `host` |
| View helpers | Differently | Blood functions |
| `cache` in views | No | Mails are made in the background, one per reader |

## Sending

| Rails | | Vein |
|---|---|---|
| `deliver_later`, with `wait:`, `wait_until:` | Yes | `vein_mail.later`, with `after`, `at` |
| `queue:`, `priority:`, `deliver_later_queue_name` | Yes | `settings` of the letter |
| `deliver_later` in a transaction | Yes | The job is part of the transaction |
| `deliver_all_later` | Yes | `vein_mail.later_all`, for many of one kind |
| `deliver_now` | Yes | `vein_mail.now` |
| `message` | Yes | `vein_mail.draft` |
| `delivery_job` | Differently | Call `vein_mail.now` in a job of your own |
| `before_action`, `after_action` | Differently | Code before and after your `match` in `write` |
| `before_deliver`, `throw :abort` | Yes | `before_send`, which can return `false` |
| `around_deliver` | Differently | A layer around `Post`, as in [An account per customer](mail.md#an-account-per-customer) |
| `after_deliver` | Yes | `after_send` |
| `delivery_method_options` | Yes | [An account per customer](mail.md#an-account-per-customer) |
| Interceptors | Yes | `before_send`, and `vein_mail.redirect` |
| Observers | Yes | `after_send` |
| `rescue_from` | Differently | [What happens when it fails](mail.md#what-happens-when-it-fails), and `refused` |

## Settings

| Rails | | Vein |
|---|---|---|
| `delivery_method`: `:smtp`, `:sendmail`, `:file`, `:test` | Yes | `MAIL_URL`, and `vein_mail.Post.Memory` |
| A class of your own | Yes | [Another service](mail.md#another-service) |
| SES, Resend, SendGrid, Mailgun and Postmark (gems in Rails) | Yes | [How mails leave](mail.md#how-mails-leave). Not tried with real accounts yet |
| `address`, `port`, `user_name`, `password`, `tls`, timeouts | Yes | `vein_mail.Server`. One timeout for both |
| `domain` | Yes | `hello`, otherwise the sender's domain |
| `authentication`: `:plain`, `:login` | Yes | Whichever the server offers |
| `:cram_md5` | No | It's outdated |
| `enable_starttls`, `enable_starttls_auto` | Differently | Always needed. `smtp+plain://` is for a server on your machine |
| `openssl_verify_mode: :none` | No | On purpose |
| `sendmail_settings`: `location` | Yes | `sendmail:/path/to/program` |
| `sendmail_settings`: `arguments` | No | `-i -f SENDER -- RECIPIENTS` |
| `perform_deliveries = false` | Yes | `MAIL_URL=folder:mails`, or `before_send` |
| `raise_delivery_errors` | Differently | `now` always fails if the mail does |
| `logger` | Differently | Each job is logged, with its error, which can name an address. What a mail says is never logged |

## Previewing and testing

| Rails | | Vein |
|---|---|---|
| Previews at `/rails/mailers` | Yes | `/vein/mails`, with `MAIL_PREVIEWS=true`. It also has finished examples |
| They update when a view changes | No | Start the server again |
| `preview_paths` | Differently | `samples` in `mails.blood` |
| Preview interceptors | Differently | `e.is_preview` in `write` |
| `ActionMailer::Base.deliveries` | Yes | `vein_mail.Outbox.sent()` |
| `assert_emails`, `assert_enqueued_emails` | Differently | `sent().len()`, and `vein_pulse.waiting<vein_mail.Delivery>()` |
| `assert_part`, `assert_dom_email` | Differently | `mail.text` and `mail.html` of what was sent |

## Receiving

| Rails | | Vein |
|---|---|---|
| Action Mailbox | No | Planned as a package of its own |
