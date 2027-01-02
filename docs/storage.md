# Files

People upload photos, invoices and videos. Vein's `vein_storage` does what Active Storage does in Rails: it keeps files on a disk, in S3 or in Google Cloud Storage, ties them to your records, and makes thumbnails and previews. [Active Storage, section by section](activestorage.md) compares the two.

```sh
vein g scaffold user name:str avatar:attachment photos:attachments
blood pkg lock
blood run shop.main -- db:migrate
blood run shop.main
```

```sh
curl localhost:3000/users -F 'user[name]=Ada' -F 'user[avatar]=@me.png'
```

```json
{"id":1,"name":"Ada","avatar":"/storage/blobs/redirect/eyJ2I.../me.png","photos":[]}
```

The first file field sets everything up. In an app that you already have, `vein g storage` does only that. It also adds [Pulse](jobs.md), which deletes old files and finds out the size of new ones in the background.

There are three tables: `storage_blobs` has a row for each file, `storage_attachments` ties it to a record, and `storage_variants` remembers what was made of an image. The user's table gets no column.

## What a model may have

```blood
impl vein_storage.HasFiles for User {
    fn files() -> Vec<vein_storage.Slot> {
        [
            vein_storage.one("avatar", types: ["image/*"], max_size: .Some(5_000_000)),
            vein_storage.many("images", max_files: .Some(20), service: "amazon"),
        ]
    }
}
```

`one` is Rails' `has_one_attached`, and `many` is `has_many_attached`. A file that breaks a rule answers 422, and isn't stored.

Files go with their record only if the model says so. The generator writes this line:

```blood
// not checked: part of the model
fn before_destroy(user: User) -> vein.Effects { vein.Effects.of(vein_storage.gone(user)) }
```

## Files in a request

`input` reads the fields and the files, from a form or from JSON:

```blood
pub fn create(c: vein.Ctx) -> http.Response
    needs { vein_storage.Files, vein_storage.Settings, sql.Db, std.sys.Clock }
    fails { vein.Error, sql.Error }
{
    let input = vein_storage.input(c, ["avatar", "images"], "user")?
    let user = vein_storage.create(vein.build<User>(mut input.params)?, input.files)?
    c.created(vein_storage.json(user)?, user.id)
}
```

Only the names you list are attached, whatever the client sends. A form sends files. JSON has the signed ids of [direct uploads](#direct-uploads), and `null` deletes a file: `{"avatar": null}`.

- **`create` and `update`** save the record and its files together, or neither. They store a file before the record, and delete it again if that can't be saved.
- **`update`** replaces the file of a `one`, and adds to a `many`.
- `vein.build` checks the record before the files are looked at. So a client that gets both wrong first hears about the record.

For a form without a model:

```blood
pub fn import(c: vein.Ctx) -> http.Response needs { vein_storage.Settings } fails { vein.Error } {
    let form = vein_storage.form(c)?
    let .Some(sheet) = form.file("sheet") else { fail vein.Error.BadRequest { detail: "Send a file called sheet" } }
    c.render(200, "${sheet.filename} has ${sheet.bytes.len()} bytes")
}
```

An uploaded file is in memory as a whole until it's stored. The limit is `max_upload`, 10 MiB unless you change it in `storage.blood`, and `main.blood` passes it on to `vein.run`. Send larger files [directly](#direct-uploads).

## Attaching from code

```blood
let avatar = vein_storage.attach(user, "avatar", vein_storage.file("me.png", bytes.clone()))?
let more = vein_storage.attach_all(user, "images", [vein_storage.file("a.png", bytes.clone()), vein_storage.file("b.png", bytes.clone())])?
let only = vein_storage.replace(user, "images", [more[0].signed_id()])?
```

- **`attach`** and **`attach_all`** add to a `many`, and replace what a `one` had.
- **`replace`** makes these the only files, as assigning does in Rails. Pass the signed ids of those to keep.
- **`vein_storage.open_file(path)?`** reads a file of this machine.

A file has more settings:

```blood
let report = vein_storage.File {
    filename: "report.csv", bytes: std.bytes.of_str("a,b"), content_type: "text/csv", identify: false, key: "reports/2027-01.csv",
}
let _ = vein_storage.attach(user, "images", report)?
```

Vein recognizes the type from the first bytes, and doesn't believe the sender. `identify: false` takes `content_type` as it is. `key` is the name in the service, for a bucket that other programs use. Without it the name is random.

The record's `updated_at` changes when its files do.

## Links

```blood
let link = vein_storage.url(user, "avatar")?
let saved = vein_storage.url(user, "avatar", download: true)?
let short = vein_storage.url(user, "avatar", seconds: 60)?
let all = vein_storage.urls(user, "images")?
let straight = blob.service_url()?
```

`url` leads to your app, which redirects to the service. The link works for ever, and the address behind it for five minutes. So you can store the link, or send it in an email.

**Everyone who has a link can open it.** Nobody can guess one or change it, but it asks for no login. Use `seconds` for one that ends, or [check yourself](#with-a-login).

`json` and `json_all` write a record with the links to its files:

```blood
c.render(200, vein_storage.json(user)?)
```

```blood
let found = c.page_of(vein.from<User>().order("id"))?
found.render(vein_storage.json_all(found.items)?)
```

### Through the app, and with a CDN

With `proxy: true`, the app sends the file itself, and lets caches keep it for a year. Put a CDN in front and name it, and the app sends each file only once:

```blood
pub fn storage() -> vein_storage.Config needs { std.sys.Env } {
    vein_storage.Config { secret: vein.env("STORAGE_SECRET", ""), proxy: true, host: "https://cdn.example.com" }
}
```

For one link, write `blob.url(proxy: .Some(true))`. One with `seconds` is only cached until it ends.

Browsers can ask for a part of a file, so videos can be skipped through. One request gets one part. A file over 100 MiB (`max_download`) is only sent in parts.

### With a login

Answer with the file from a controller of your own, after you've looked who is asking:

```blood
pub fn contract(c: vein.Ctx, token: str) -> http.Response
    needs { vein_storage.Files, vein_storage.Settings, sql.Db }
    fails { vein.Error, sql.Error }
{
    c.require_token(token)?
    let user = vein.find<User>(c.id()?)?
    let .Some(file) = vein_storage.attached(user, "avatar")? else { fail vein.Error.NotFound { detail: "There's no contract" } }
    vein_storage.send(c, file, download: true)?
}
```

To have no open links at all, leave `vein_storage.draw(mut r)` out of `routes.blood`. Files on the disk are then only reachable this way.

### What a browser may show

Images and PDF files open in the browser, and everything else is downloaded. HTML and SVG could run a script on your site, so they're sent as plain bytes. `inline_types` and `binary_types` in the `Config` are the two lists.

## Images

```blood
let thumb = vein_storage.Transform { resize: .Fill { w: 200, h: 200 }, format: .Webp }
let link = blob.url(transform: .Some(thumb))
let made = vein_storage.variant(blob, thumb)?
```

The link makes the image when somebody first opens it. `variant` makes it now. Either way it's kept, and made only once.

Name the ones you use often:

```blood
impl vein_storage.HasFiles for User {
    fn files() -> Vec<vein_storage.Slot> {
        [vein_storage.one("avatar", variants: [
            vein_storage.Named { name: "thumb", transform: vein_storage.Transform { resize: .Fill { w: 100, h: 100 } }, ahead: true },
        ])]
    }
}
```

```blood
let link = vein_storage.url(user, "avatar", transform: .Some(vein_storage.named<User>("avatar", "thumb")?))?
```

With `ahead`, a job makes it as soon as the file is attached. It's Rails' `preprocessed`.

| Setting | What it does |
|---|---|
| `resize: .Limit { w, h }` | Smaller until it fits, never larger |
| `.Fit` | As large as fits |
| `.Fill` | Exactly this size, cutting off the edges |
| `.Pad` | Exactly this size, with bars in the `background` color |
| `.Cover` | As small as covers this size |
| `crop` | Cuts out an area first |
| `rotate`, `flip`, `grayscale` | `rotate` takes 90, 180 or 270 |
| `format` | `.Jpeg`, `.Png`, `.Webp` or `.Gif` |
| `quality` | Of a JPEG, 82 unless you say otherwise |

Photos from a phone are turned upright, and lose their metadata, such as where they were taken.

- **No ImageMagick or libvips.** JPEG, PNG, GIF, WebP, BMP and TIFF are read by Blood itself. HEIC, AVIF, Photoshop and icon files need [`ffmpeg`](#videos-sounds-and-pdf-files).
- **Photos from an iPhone** are HEIC files made of tiles, and only `ffmpeg` 8 or newer puts those together. With an older one, as in Debian 13 and Ubuntu 24.04, install `heif-convert` too: `apt install libheif-examples libheif-plugin-libde265`. The second package is the decoder, which `--no-install-recommends` in a Dockerfile would leave out. Without it, such a photo has no variants.
- **WebP is lossless,** so a photo is smaller as a JPEG.
- **Animations** become their first picture.
- **Memory:** an image takes four bytes per pixel. One over 32 million pixels (`max_pixels`) is refused.

## Videos, sounds and PDF files

Install `ffmpeg`, and `poppler` for PDF files, and they get previews: an image of the first picture or page.

```sh
brew install ffmpeg poppler                           # macOS
apt install ffmpeg poppler-utils libheif-examples libheif-plugin-libde265     # Debian 13, Ubuntu 24.04
```

```blood
// not checked: needs a video and ffmpeg
let poster = video.url(transform: .Some(vein_storage.Transform { resize: .Limit { w: 640, h: 360 } }))
```

A PDF page is drawn with one pixel for each point, as in Rails, and a page of more than `max_pixels` smaller than that.

Without the programs, such a link answers 422, and the rest works. `vein_storage.is_representable(blob.content_type)` says whether a type can have an image at all.

`Programs.Installed(60)` in `main.blood` gives each program 60 seconds. `Programs.None` never starts one.

### Other kinds of files

For a preview of something else, such as a Word document, write a layer around the one you have:

```blood
pub layer Office: vein_storage.Programs needs { vein_storage.Programs } {
    fn run(program: str, args: [str]) -> Option<Vec<u8>> fails { vein_storage.Problem } { vein_storage.Programs.run(program, args)? }
    fn previews(content_type: str) -> bool { content_type == "application/msword" }
    fn preview(_content_type: str, path: str) -> Option<Vec<u8>> fails { vein_storage.Problem } {
        vein_storage.Programs.run("my-word-to-png", [path.clone(), "{output}"])?
    }
}
```

List it after `vein_storage.Programs.Installed(60)`. It returns a PNG or a JPEG. `analyzes` and `analyze` do the same for facts about a file, which come back as `meta().found`. The type may be only what the sender claimed, so give such files to programs that can cope with broken ones.

## What is known about a file

A job looks at each new file:

```blood
let meta = blob.meta()
let size = (meta.width, meta.height)
```

| File | `meta()` has |
|---|---|
| Image | `width`, `height` |
| Video | `width`, `height`, `duration`, `angle`, `display_aspect_ratio`, `audio`, `video` |
| Sound | `duration`, `bit_rate` |

`analyzed` says whether it has happened. Videos and sounds need `ffprobe`, which comes with `ffmpeg`. Your own values go in `File.custom`, and come back as `meta().custom`.

## Reading files

```blood
let content = blob.download()?
let start = blob.download_part(0, 1000)?
let size = blob.open { path => std.sys.Fs.read(path)?.len() }?
```

`open` writes a temporary file for a program that needs a path, and deletes it afterwards.

## Finding records by their files

```blood
let with = vein_storage.having(vein.from<User>(), "avatar").all()?
let without = vein_storage.lacking(vein.from<User>(), "avatar").count()?
let videos = vein_storage.having_file(vein.from<User>(), "images", sql"storage_blobs.content_type LIKE 'video/%'").all()?
```

For a list, load the files of all records at once: two queries, and not two for each record.

```blood
let avatars = vein_storage.load(users, "avatar")?
for u in users {
    let link = if avatars.one(u)? is .Some(b) { b.url() } else { "/nobody.png" }
}
```

`vein_storage.Blob` and `vein_storage.Attachment` are ordinary models, for any other query. An attachment knows its record by the table's name. So when you rename the table, also run `UPDATE storage_attachments SET record_type = 'people' WHERE record_type = 'users'`.

## Deleting

```blood
vein_storage.purge_later(user, "avatar")?
vein_storage.purge(user, "images")?
```

- **`purge_later`** leaves the files to a job. Use it in a request.
- **`purge`** deletes them now. With `.Some(blob)` as a third argument, either deletes just that one.
- **`detach`** takes them off the record and keeps them, until you call `blob.purge()`.

A file that another record has too stays. Once a day, a job deletes uploads that nobody attached within two days. It's the `repeats` line in `jobs.blood`.

## Where files are kept

Each place is a layer with a name in `main.blood`. `service` in `storage.blood` says where new files go, and an attachment can name another. Every file remembers its own, so you can change it at any time.

### A disk

`vein_storage.Disk("local", "storage")` is what the generator writes. It suits one machine. Back the folder up, and on several machines use one of the others.

### S3, R2, MinIO and others

Three changes. In `package.blood`, add what talks to the service:

```blood
// not checked: part of package.blood
Dep { name: "crypto", source: .Blood }
Dep { name: "crypto.awslc", source: .Blood, allow_ffi: true, caps: [.Random] }
Dep { name: "tls", source: .Blood, caps: [.Fs] }
Dep { name: "tls.awslc", source: .Blood, allow_ffi: true, caps: [.Fs, .Random] }
```

An app on PostgreSQL has those already. In `main.blood`, provide them, and the bucket after the disk:

```blood
// not checked: part of main.blood
provide { http.Client.Host, crypto.awslc.Sys, crypto.awslc.Live, tls.awslc.Sys, tls.awslc.Live } {
    // ...
    vein_storage.Files.None, vein_storage.Disk("local", "storage"),
    vein_storage.S3("amazon", vein_storage.bucket("my-photos")),
```

`http.Client.Host` takes the place of `std.sys.Host, std.tasks.PoolTasks`. In `storage.blood`, set `service: "amazon"`. [`apps/album`](../apps/album) is a complete app that does this.

`bucket` reads `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`, `AWS_REGION` and `AWS_ENDPOINT_URL`. Or write it out:

```blood
let photos = vein_storage.Bucket {
    name: "photos", access_key_id: vein.env("R2_KEY", ""), secret_access_key: vein.env("R2_SECRET", ""),
    region_name: "auto", endpoint: "https://my-account.r2.cloudflarestorage.com",
}
```

`http.Client.Host` only talks to public addresses, and only with HTTPS. For a MinIO or SeaweedFS on your own network, put this in its place, with the last two lines after `tls.awslc.Live`:

```blood
// not checked: part of main.blood
std.sys.Host, std.tasks.PoolTasks,
// ...
http.DnsLookup,
http.Client.Reactor(http.ClientReactorConfig { allow_http: true, allow_private_ips: true }),
```

A `Bucket` also takes `encryption` (`AES256` or `aws:kms`), `cache_control`, `timeout_seconds`, `retries`, `path_style` and [`public`](#public-buckets). The key needs the permissions `s3:GetObject`, `s3:PutObject` and `s3:DeleteObject`.

### Google Cloud Storage

The same three changes, with this layer:

```blood
// not checked: part of main.blood
vein_storage.Gcs("google", vein_storage.GcsBucket { name: "my-photos", credentials: vein.env("GCS_CREDENTIALS", "") }),
```

`credentials` is the text of a service account's JSON key, not its path. The account needs the role Storage Object User.

Vein's tests check the signatures against the published rules, but no one has tried it on Google's own servers yet. Try an upload, a link and a deletion before you rely on it.

### Public buckets

With `public: true`, links behind the redirect are plain addresses that never end. The bucket itself has to let everyone read.

### Two at once, and moving

`vein_storage.Mirror("both", "amazon", ["google"])` stores each file in both, and reads from the first. Put it after the layers it names.

To move from one service to another:

1. Make `Mirror("both", "amazon", ["google"])` the service for new files.
2. Point the old ones at it: `UPDATE storage_blobs SET service = 'both' WHERE service = 'amazon'`.
3. Call `vein_storage.mirror_all("both")?`. It queues a job for each file that copies it if it's missing.
4. When the queue `storage` is empty, `UPDATE storage_blobs SET service = 'google'`, and change the service.

### One of your own

Write a layer for the service `vein_storage.Files` that answers to its name and passes other names on. [`vein_storage/disk.blood`](../vein_storage/disk.blood) is the shortest example.

## Direct uploads

A large file shouldn't go through your app. The client asks for an address, sends the file there, and attaches it with its signed id. The request and the answer are the same JSON as Rails'.

Let people upload only after a login, with an action of your own:

```blood
pub fn upload(c: vein.Ctx, token: str) -> http.Response
    needs { vein_storage.Files, vein_storage.Settings, sql.Db, std.sys.Clock }
    fails { vein.Error, sql.Error }
{
    c.require_token(token)?
    vein_storage.direct_upload(c)?
}
```

`vein_storage.draw(mut r, direct: true)` adds `POST /storage/direct_uploads` without a login. Then **anyone can store files at your cost**.

In the browser:

```js
// checksum: the MD5 of the file in Base64, such as from the spark-md5 package
const blob = { filename: file.name, content_type: file.type, byte_size: file.size, checksum }
const made = await (await fetch("/storage/direct_uploads", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ blob }),
})).json()
await fetch(made.direct_upload.url, { method: "PUT", headers: made.direct_upload.headers, body: file })
await fetch("/users/1", {
  method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ avatar: made.signed_id }),
})
```

Or use Rails' own library, [`@rails/activestorage`](https://www.npmjs.com/package/@rails/activestorage), which also shows progress. It works as it does in Rails, with `data-direct-upload-url="/storage/direct_uploads"` on a form's file input, or from a script:

```js
import { DirectUpload } from "@rails/activestorage"

new DirectUpload(file, "/storage/direct_uploads").create((error, blob) => {
  if (!error) save(blob.signed_id)
})
```

If you send the file yourself, send the headers exactly as they came: they're signed. For a type that could run a script, such as HTML, `Content-Type` says plain bytes. The service refuses a file with another checksum. When the file is attached, Vein reads its first bytes to see what it really is, and applies the model's rules.

On a disk, the file still goes through the app, so `max_upload` is the limit.

### CORS

A browser asks the bucket whether your site may send files. For S3, under Permissions:

```json
[{
  "AllowedOrigins": ["https://www.example.com"],
  "AllowedMethods": ["PUT"],
  "AllowedHeaders": ["Content-Type", "Content-MD5", "Content-Disposition", "Cache-Control"],
  "MaxAgeSeconds": 3600
}]
```

For Google, in a file for `gcloud storage buckets update gs://my-photos --cors-file=cors.json`:

```json
[{
  "origin": ["https://www.example.com"],
  "method": ["PUT"],
  "responseHeader": ["Content-Type", "Content-MD5", "Content-Disposition", "Cache-Control", "x-goog-content-length-range"],
  "maxAgeSeconds": 3600
}]
```

With files on a disk, only a page on another origin than your API needs something:

- [`vein.Cors`](middleware.md#cors) with `allow_headers: "Content-Type"`, or `"Content-Type, X-Requested-With"` for Rails' library.
- `host` in `storage.blood`, such as `https://api.example.com`. Without it, the address of an upload has no host, and the browser sends the file to the page's own server.

## Settings

All are fields of the `Config` in `storage.blood`.

| Field | Default | |
|---|---|---|
| `secret` | made up, and kept in `storage/.secret` | Signs the links. **Several machines need the same one.** With a new one, old links stop working |
| `service` | `local` | Where new files go |
| `prefix` | `/storage` | Where the routes are. Give `draw` the same |
| `host` | none | In front of every link |
| `proxy` | `false` | [Through the app](#through-the-app-and-with-a-cdn) |
| `link_seconds` | 300 | How long an address of the service works |
| `max_upload` | 10 MiB | The largest file through the app |
| `max_direct_upload` | 5 GiB | The largest direct one |
| `max_download` | 100 MiB | The most the app sends at once |
| `types` | all | The types allowed where the model names none |
| `max_pixels` | 32 million | The largest image that is resized |
| `analyze` | `true` | Finds out sizes and lengths |
| `inline_types`, `binary_types` | | [What a browser may show](#what-a-browser-may-show) |

When a service can't be reached, a request answers 503, and the cause is only in the log.

The jobs are in the queue `storage`. Resizing takes a CPU, so you may want to give it [threads of its own](jobs.md#queues-and-threads).

## Testing

`vein_storage.Fakes` keeps files in memory and starts no programs. The generator puts it in `tests/fakes.blood`, along with `std.sys.MemFs`, so each test begins without files and leaves none behind.

```blood
// not checked: part of a test
let form = vein_storage.form_request([("user[name]", "Ada")], [("user[avatar]", vein_storage.file("me.png", picture()))])
let res = vein.request(.Post, "/users", headers: form.headers, bytes: form.bytes)
assert res.status == 201
```

For records from [fixtures](testing.md), attach the files in the test, after `load_fixtures`:

```blood
let ada = vein.find<User>(vein.key(user.id))?
let _ = vein_storage.attach(ada, "avatar", vein_storage.file("me.png", bytes.clone()))?
```
