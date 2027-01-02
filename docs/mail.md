# Mail

Vein's mail is called **Capillary**, after the smallest vessels, which deliver to every cell. It does what Action Mailer does in Rails, and comes with parts that look right in mail programs. Mails go out through [background jobs](jobs.md), so nobody waits for them, and one is sent only if the transaction around it commits.

```sh
vein g mail welcome user_id:int
blood pkg lock
blood run shop.main -- db:migrate
MAIL_URL=folder:mails MAIL_PREVIEWS=true blood run shop.main
```

Open http://localhost:3000/vein/mails to see it. The first mail also adds the package, [Pulse](jobs.md) if the app has no jobs yet, and `mails.blood`. Coming from Rails? [Action Mailer, section by section](actionmailer.md) says where everything is.

## Writing one

A mail is a struct with what it's about, and a function that writes it:

```blood
@derive(std.Json)
pub struct Greeting { pub user_id: i64 }

impl vein_mail.Letter for Greeting { fn name() -> str { "greeting" } }

fn greeting(e: vein_mail.Envelope, host: str) -> vein_mail.Mail needs { sql.Db } fails { vein_mail.Undelivered, vein.Error, sql.Error } {
    let letter = e.letter<Greeting>()?
    let user = vein.find<User>(vein.key(letter.user_id))?
    vein_mail.Mail {
        to: [vein_mail.address("ada@example.org", name: user.name.clone())],
        subject: "Welcome, ${user.name}",
        preview: "Your account is ready",
        body: [
            .Heading("Hello ${user.name}"),
            .Text("Your account is ready."),
            .Button("Open it", "$host/account"),
        ],
    }
}
```

`mails.blood` picks the function, as `main.blood` does for controllers, and says what all mails have in common:

```blood
// not checked: part of mails.blood
fn write(e: vein_mail.Envelope) -> vein_mail.Mail fails { vein_mail.Undelivered, vein.Error, sql.Error } {
    match e.name {
        "greeting" => greeting(e, host)?,
        // vein:mails
        _ => fail e.unknown(),
    }
}

fn defaults(_e: vein_mail.Envelope) -> vein_mail.Defaults {
    vein_mail.Defaults {
        from: vein_mail.parse_address(from),
        theme: vein_mail.Theme { name: "Shop", url: host.clone(), accent: "#0a6e5c", footer: [.Small("Shop, 1 Light Street")] },
    }
}
```

- **Pass ids, not records.** The function looks them up when the mail is made. If one is gone by then, the mail is dropped, because nobody needs it any more.
- **Keep the name.** Mails that wait in the database have it.
- **Links need the host.** A mail has no request to take it from, so `main.blood` reads `APP_HOST` and passes it on.
- **A mistake is found before sending.** An address that can't be one, or a mail without recipients, fails with a message that says which.

Besides `to`, `subject`, `preview` and `body`, a `Mail` has `from`, `cc`, `bcc`, `reply_to`, `attachments`, `headers`, `theme`, `text`, `html`, `css` and `unsubscribe`. What it leaves out comes from `defaults`.

## Sending

```blood
let _ = vein_mail.later(Welcome { user_id: user.id })?
let _ = vein_mail.later(Welcome { user_id: user.id }, after: 3600)?
let _ = vein_mail.later(Welcome { user_id: user.id }, locale: "de")?
let _ = vein_mail.later_all([Welcome { user_id: u.id } for u in users])?
```

- **`later`** returns the job's id. `after` is in seconds, and `at` takes a `vein.DateTime`.
- **`later_all`** stores many with few statements. Send a newsletter this way, one mail per reader.
- **`now`** sends at once and returns what the server said. It can take seconds, so a request better uses `later`.

In a transaction, `later` counts only if the transaction commits. So nobody gets a mail about an order that was rolled back:

```blood
sql.tx_write { mut tx =>
    provide { sql.InTx(tx.id()) } {
        let saved = vein.create(User { name: "Ada", ..vein.Model.blank<User>() })?
        let _ = vein_mail.later(Welcome { user_id: saved.id })?
    }
}?
```

### What happens when it fails

| What went wrong | What Vein does |
|---|---|
| The server is away, busy, or refuses the password | Tries again, later each time: 10 times in about four hours |
| The server will never take it, as with an address that doesn't exist | Keeps it as a [failed job](jobs.md#watching-them) and calls `refused` in `mails.blood` |
| The server takes it for some recipients, and never will for others | Counts it as sent, and calls `refused` for each of the others |
| The record it's about is gone | Drops it |
| The app's process was killed | Another one sends it |

A mail has the same `Message-ID` each time it's tried. If a process dies in the moment after the server took the mail and before that was noted, it's sent twice. No mail system can rule that out.

Each kind of mail can have its own settings. A password reset shouldn't wait behind a newsletter:

```blood
@derive(std.Json)
pub struct Reset { pub user_id: i64 }

impl vein_mail.Letter for Reset {
    fn name() -> str { "reset" }
    fn settings(_letter: Reset) -> vein_mail.Settings { vein_mail.Settings { priority: -10, attempts: 5 } }
}
```

All mails are in the queue `mail`. You can [pause it, or give it threads of its own](jobs.md).

## How mails leave

Set `MAIL_URL`:

| `MAIL_URL` | Sends with |
|---|---|
| `smtp://user:password@smtp.example.com:587` | Your mail server. TLS begins with `STARTTLS` |
| `smtps://user:password@smtp.example.com:465` | The same, with TLS from the start |
| `ses://eu-west-1` | Amazon SES, with `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and, for temporary keys, `AWS_SESSION_TOKEN` |
| `resend://KEY` | Resend |
| `sendgrid://KEY`, `sendgrid+eu://KEY` | SendGrid |
| `postmark://TOKEN` | Postmark |
| `mailgun://user:password@us` or `@eu` | Mailgun, with the SMTP user of your domain there. Write the `@` in the user as `%40` |
| `sendmail:/usr/sbin/sendmail` | A program on this machine |
| `smtp+plain://localhost:1025` | A server without encryption, such as Mailpit in development |
| `folder:mails` | Nobody. Each mail becomes a file that mail programs open |

Without `MAIL_URL`, or with one that Vein doesn't understand, the server says so, and mails wait as jobs. They go out when there is one, unless that takes longer than their attempts last. `jobs:retry all` sends those too.

- **Encryption:** Vein speaks TLS 1.3 only. A server that's too old for that gets nothing: sending fails with a message, and never goes on unencrypted. SMTP at Gmail, Microsoft 365, Amazon SES, SendGrid, Mailgun and Resend accepted it in January 2027.
- **Gmail** needs an [app password](https://support.google.com/accounts/answer/185833): `smtp://you%40gmail.com:app-password@smtp.gmail.com:587`.
- **Speed:** up to four connections stay open for the next mail.

An app that only ever uses one way can name it in `main.blood` instead of `Deliver`, which makes the program smaller:

```blood
// not checked: layers in main.blood
vein_mail.Resend(vein_mail.Api { key: vein.env("RESEND_API_KEY", "") }),
```

`vein_mail.Smtp` takes a `Server`, with a timeout and the number of connections, and `vein_mail.Ses` a `SesAccess`, with a configuration set.

### Another service

A service takes one function. Fail with `Later` if trying again may help, with `Never` if not, and with `Partly` if only some recipients got it:

```blood
pub layer Pigeon: vein_mail.Post {
    fn send(ready: vein_mail.Ready) -> str fails { vein_mail.Undelivered } {
        // The whole mail, as a mail server would get it.
        let message = ready.source()
        if message.len() > 75 { fail vein_mail.Undelivered.Never { why: "too heavy for a pigeon" } }
        "left with ${ready.recipients().len()} address(es)"
    }
}
```

### An account per customer

Provide another way around the one that's there:

```blood
pub layer PerShop: vein_mail.Post needs { vein_mail.Post, http.Client } {
    fn send(ready: vein_mail.Ready) -> str fails { vein_mail.Undelivered } {
        if ready.from.email.ends_with("@lamps.example") {
            return provide { vein_mail.Resend(vein_mail.Api { key: "the key of the lamp shop" }) } { vein_mail.Post.send(ready)? }
        }
        vein_mail.Post.send(ready)?
    }
}
```

In `main.blood`, it comes right after `vein_mail.Deliver(..)`.

## How mails look

`body` is a list of parts. Vein makes the HTML from it, with everything that Outlook, Gmail and Apple Mail want, and also the plain text that every good mail has:

```blood
let body: Vec<vein_mail.Part> = [
    .Heading("Thank you for your order"),
    .Text("We'll write again as soon as it's on its way."),
    .Table(vein_mail.Table { head: ["Item", "Price"], rows: [["Lamp", "€ 49.00"]], total: ["Total", "€ 49.00"], numbers: [1] }),
    .Columns([[.Text("Sent to"), .Small("1 Light Street")], [.Text("Paid with"), .Small("A card")]]),
    .Box([.Text("Your code:"), .Code("493 018")]),
    .Image(vein_mail.Image { src: "https://shop.example/lamp.png", alt: "The lamp", width: 300 }),
    .Markdown("Questions? **Just answer**, or read [the help](https://shop.example/help)."),
    .Divider,
    .Button("See the order", "https://shop.example/orders/1"),
]
```

| Part | |
|---|---|
| `Title`, `Heading`, `Subheading`, `Text`, `Small` | A line break stays one, and an empty line begins a paragraph. `Small` right above a `Text` is its label |
| `Markdown` | Only for what you write yourself. Put `vein_mail.escape_markdown(name)` around anything else |
| `Button(label, url)` | Only to `https:`, `http:`, `mailto:` and `tel:` |
| `Buttons` | Next to each other, such as to approve or reject. Only the first is filled |
| `Banner(title, line)` | On the accent colour: what the whole mail is about |
| `Badge(word, tone)` | `.Neutral`, `.Info`, `.Good`, `.Warning` or `.Bad`. The word has to say it too |
| `Code` | To copy, such as a code to sign in with |
| `Image` | An address, or [an SVG itself](#artwork-and-colour). Needs an `alt`. Give it a `width`, or Outlook shows it in full size |
| `Table` | `numbers` lists the columns that are aligned at the end. The first is 0. In a cell, the lines after the first are small |
| `Facts` | Labels and what belongs to them |
| `Stats` | Key figures next to each other, at most four, with how they changed |
| `Bars` | A chart without an image. `full` is what a whole bar stands for, such as a limit |
| `Steps(names, reached)` | How far something has come. The first is 0 |
| `Columns` | Next to each other, and below each other on a phone |
| `Panel` | An area in [colours of its own](#artwork-and-colour), with artwork |
| `Box`, `Divider`, `Space` | |
| `Html` | [Your own](#html-of-your-own) |

Reports and notices look like this:

```blood
let report: Vec<vein_mail.Part> = [
    .Banner("€ 128,400 in sales", "21 to 27 December 2026"),
    .Stats([
        vein_mail.Stat { label: "Orders", value: "3,207", change: "+6.1%", tone: .Good },
        vein_mail.Stat { label: "Returns", value: "2.1%", change: "+0.3 pt", tone: .Bad },
    ]),
    .Bars(vein_mail.Bars { rows: [("Germany", 48_200, "€ 48,200"), ("France", 31_600, "€ 31,600")] }),
    .Badge("Needs a look", .Warning),
    .Facts([("Product", "Stoneware set"), ("Returned", "14 of 96")]),
    .Steps(["Reported", "In review", "Solved"], 1),
    .Buttons([("Open the report", "https://shop.example/reports/52"), ("Assign it", "https://shop.example/reports/52/assign")]),
]
```

Values are shown as they are, so a user called `<b>Eve</b>` can't change the mail.

### Artwork and colour

Gmail and Outlook don't show SVG. Vein draws it, and sends a PNG that's sharp on every screen. So wherever an image goes, the `logo` of the theme included, you can put the SVG itself. A `Panel` gives it a place, in colours of its own:

```blood
let sun = "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 600 200\"><rect width=\"600\" height=\"200\" fill=\"#4a0d78\"/><circle cx=\"300\" cy=\"200\" r=\"120\" fill=\"#ffb04a\"/></svg>"
let sale: Vec<vein_mail.Part> = [
    .Panel(vein_mail.Panel {
        color: "#4a0d78", button: "#ffb04a", centered: true,
        above: .Some(vein_mail.Image { src: sun, alt: "A sun behind the horizon" }),
        parts: [.Title("Up to 50% off"), .Text("Until Sunday."), .Button("Shop now", "https://shop.example/sale")],
    }),
    .Text("What's outside of a panel looks like all your mails."),
]
```

- **Directly in `body`,** a panel reaches the edges of the mail. Inside of `Columns` or a `Box`, it's a card.
- **Its text** is black or white, whichever is easier to read on `color`, unless you give an `ink`. It looks the same on a dark device.
- **An SVG can have** shapes, paths, strokes, linear gradients, transparency and `use`. Text, `style` sheets, blur, masks, dashes and radial gradients are left out. Write text as a `Title`, which can also be read without images.
- **Your code can make one,** such as a chart from a reader's own numbers: see [the year in review](../vein_mail/examples/year_in_review.blood).
- **Size:** a large drawing takes about 10 milliseconds and adds about 100 KB to each mail. For a long list of readers, draw it once with `vein_mail.draw`, put the file on your server, and use its address.

### Theme

The `Theme` in `defaults` is the look of all mails: `name` or `logo` at the top, `accent` for buttons and links, `background`, `card`, `text`, `muted`, `border`, `font`, `width`, `radius`, and `footer` at the end.

```blood
let theme = vein_mail.Theme {
    name: "Shop", logo: "https://shop.example/logo.png", url: "https://shop.example",
    accent: "#0a6e5c",
    dark: .Some(vein_mail.Dark { background: "#000000" }),
    footer: [.Small("Shop, 1 Light Street. You get this because you have an account.")],
}
```

- **The text on a button** is black or white, whichever is easier to read on `accent`.
- **Dark mode** works by itself. Links get as light as they need to be. `dark: .None` turns it off. Gmail picks dark colours of its own.
- **Languages:** `locale: "ar"` and others that run from right to left turn the layout around.
- **`centered: true`** puts everything in the middle.
- **One mail** with another look has its own `theme`.

### HTML of your own

Write CSS as for any page. Vein moves it into the elements, since many mail programs ignore `<style>`, and keeps media queries:

```blood
let mail = vein_mail.Mail {
    to: [vein_mail.address("ada@example.org")],
    subject: "Spring",
    html: .Some(html"<h1>Hello ${user.name}</h1><p class=\"price\">9.50</p>"),
    css: "h1 { color: #0a6e5c } .price { font-weight: bold } @media (max-width: 480px) { h1 { font-size: 20px } }",
}
```

`html"..."` is Blood's template. It escapes what you put in. The plain text is made from the page, unless you write `text`. To put your page into the app's layout, use the part `.Html(..)` in `body` instead. To put Vein's parts into your own layout, use `vein_mail.parts_html(parts, theme)`.

A mail with only `text` has no HTML at all.

## Files and images

```blood
let logo = vein_mail.inline("logo.png", bytes.clone())
let mail = vein_mail.Mail {
    to: [vein_mail.address("ada@example.org")],
    subject: "Your invoice",
    body: [.Html(html"<img src=\"${logo.url()}\" alt=\"Shop\">"), .Text("It's attached.")],
    attachments: [logo.clone(), vein_mail.attach("invoice.pdf", bytes.clone())],
}
```

`attach` is for a file to save, and `inline` for an image that the mail shows. The name's ending says what it is, or `content_type: "application/pdf"`. To send a [stored file](storage.md), read it first: `vein_mail.attach(blob.filename, blob.download()?)`.

Mail servers often refuse more than 10 to 25 MB. Send a link instead.

## Other languages

`later(.., locale: user.locale)` puts the reader's language into `e.locale`. Take texts from a `vein.Catalog`:

```blood
fn texts() -> vein.Catalog {
    vein.Catalog.new()
        .add("en", [("welcome.subject", "Welcome, %{name}")])
        .add("de", [("welcome.subject", "Willkommen, %{name}")])
}

fn subject(e: vein_mail.Envelope, name: str) -> str { texts().text(e.locale, "welcome.subject", [("name", name.clone())]) }
```

`de-AT` also finds `de`, and what has no translation is in the language you added first. Set `locale` in the theme too: programs that read mails aloud need it. [`apps/store`](../apps/store) sends its order mails in two languages.

## Before and after sending

`mails.blood` can have these functions, which see every mail:

```blood
// not checked: part of mails.blood
fn before_send(_e: vein_mail.Envelope, mut mail: vein_mail.Mail) -> bool {
    if !staging.is_empty() { vein_mail.redirect(mut mail, vein_mail.address(staging)) }
    true
}

fn after_send(e: vein_mail.Envelope, sent: vein_mail.Ready, answer: str) { .. }

fn refused(e: vein_mail.Envelope, why: str) { .. }
```

- **`before_send`** may change the mail. With `false`, it isn't sent.
- **`redirect`** sends it to one address only, and notes in a header who would have got it. So a test server never writes to customers.
- **`after_send`** gets the mail as it was sent, and what the server said.
- **`refused`** is for a mail that can't be delivered: mark the address, for example.

## Looking at mails

With `MAIL_PREVIEWS=true`, `/vein/mails` shows every mail of `samples` in `mails.blood`: as HTML, at the width of a phone, in the dark, as text and as source. It also warns of what's easy to miss, such as an image without a description, a link to `localhost`, or a mail so long that Gmail cuts it.

```blood
// not checked: part of mails.blood
fn samples() -> Vec<vein_mail.Envelope> {
    [vein_mail.sample(Greeting { user_id: 1 }), vein_mail.sample(Greeting { user_id: 1 }, locale: "de")]
}
```

Under them, the page has **examples with made-up data**, in your app's name and colours:

| Marketing | Shows |
|---|---|
| [Product launch](../vein_mail/examples/product_launch.blood) | An aurora over mountains, what's new, and a price |
| [Sale](../vein_mail/examples/sale.blood) | Bauhaus shapes, four products and a code |
| [Event invitation](../vein_mail/examples/event_invitation.blood) | A neon sunset, speakers and the programme |
| [Newsletter](../vein_mail/examples/newsletter.blood) | Hills cut from paper, and two stories |
| [Year in review](../vein_mail/examples/year_in_review.blood) | Numbers and charts, drawn for each reader |
| [Welcome](../vein_mail/examples/welcome.blood) | A small city, and three steps |

| Business | Shows |
|---|---|
| [Invoice](../vein_mail/examples/invoice.blood) | What was paid, for what, and how |
| [Order shipped](../vein_mail/examples/order_shipped.blood) | How far the parcel is, and what's in it |
| [Weekly report](../vein_mail/examples/weekly_report.blood) | Key figures, a chart and a table |
| [Approval request](../vein_mail/examples/approval_request.blood) | A purchase, the budget, and two buttons |
| [Security alert](../vein_mail/examples/security_alert.blood) | A sign-in from a new device |
| [Incident update](../vein_mail/examples/incident_update.blood) | What happened when, and what changes |
| [Business trip](../vein_mail/examples/trip.blood) | Flights, a hotel, and a file for the calendar |
| [Contract renewal](../vein_mail/examples/contract_renewal.blood) | Use so far, and an offer |

To use one, run `vein g mail invoice`, copy the `vein_mail.Mail { .. }` of the example into `mails/invoice.blood`, and take the values from your records. The marketing ones also need the drawings below the function. Each reader needs an address of their own in `unsubscribe`.

Your own mails are made like real ones, so the records have to exist. `e.is_preview` tells your function that it's only a preview. The pages ask nobody who they are: **never turn them on where others can reach the app**.

## Testing

`vein_mail.Post.Memory` keeps mails instead of sending them, and `vein_mail.Outbox` has them. The generator writes a test like this:

```blood
// not checked: part of tests/welcome_mail_tests.blood
test "welcome is sent" {
    provide { Fakes, sql.sqlite.MemoryWith(migrations: vein.for_sqlite(migrations())), vein_mail.Post.Memory, Letters("https://app.example", "from@example.com"), Work, vein_mail.MailJobs } {
        let _ = vein_mail.later(Welcome { user_id: 1 })?
        assert vein_pulse.work_off()? == 1
        let sent = vein_mail.Outbox.sent()
        assert sent.len() == 1 && sent[0].mail.subject == "Welcome"
        assert sent[0].mail.text.contains("https://app.example")
    }
}
```

`vein_mail.Outbox.sent_to("ada@example.org")` has those to one address. `vein_mail.draft(letter)?` makes a mail without sending it.

## Arriving in the inbox

- **SPF, DKIM and DMARC** are records in your domain's DNS. Gmail, Yahoo and Microsoft refuse or hide mail without them. SES, Resend, SendGrid, Mailgun and Postmark tell you what to enter, and sign for you.
- **With your own mail server**, Vein can sign: put `vein_mail.Dkim("shop.example", "vein", key)` right after `vein_mail.Deliver(..)`. `blood show vein_mail.Dkim` says how to make the key and the record. Most mail servers can also do it themselves.
- **Newsletters** need `unsubscribe`, an `https://` address that ends the subscription on a `POST`, without a login or a question. Mail programs show a button for it. Put a link in the mail too.

```blood
let mail = vein_mail.Mail {
    to: [vein_mail.address("ada@example.org")],
    subject: "News in January",
    body: [.Text("It's cold."), .Button("Unsubscribe", "https://shop.example/unsubscribe/x7Yq")],
    unsubscribe: "https://shop.example/unsubscribe/x7Yq",
}
```

## What's missing

- **Receiving mail**, which Action Mailbox does in Rails.
- **Reports** of a service about bounces and complaints. They come as web requests, which you can take with a controller.
- **Real programs and services:** the HTML follows the rules that Outlook and Gmail are known for, and the services were tested with stand-ins that check every request. In January 2027, one of the marketing examples went through the real Mailgun to Gmail, and looked right there. Send yourself a real one before you rely on it.
