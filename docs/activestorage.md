# Active Storage, section by section

What each section of the [Rails guide](https://guides.rubyonrails.org/active_storage_overview.html) about Active Storage becomes in Vein. [Files](storage.md) explains each with examples, which run in Vein's tests.

- **Yes** means that Vein has it.
- **Differently** means that you get the same result another way, which the row names.
- **No** means that it's missing.

## Setup

| Rails | | Vein |
|---|---|---|
| `active_storage:install`, the three tables | Yes | `vein g storage` |
| Models with UUIDs as keys | Yes | Nothing to set |
| `config/storage.yml`, a service per environment | Differently | Layers in `main.blood`, and `service` in `storage.blood`. Read it from the environment with `vein.env` |
| ImageMagick or libvips | Differently | Blood decodes and resizes by itself |
| `ffmpeg`, `poppler` or `muPDF` | Yes | `ffmpeg` and `poppler`, and `heif-convert` for an `ffmpeg` before version 8. Not `muPDF` |

## Services

| Rails | | Vein |
|---|---|---|
| Disk | Yes | [A disk](storage.md#a-disk) |
| S3, with `endpoint` for compatible ones | Yes | [S3](storage.md#s3-r2-minio-and-others). Tested with SeaweedFS 4.60 and a server of our own that checks every signature, not on Amazon itself |
| `http_read_timeout`, `retry_limit` | Yes | `timeout_seconds`, `retries` |
| `server_side_encryption`, `cache_control` | Yes | `encryption`, `cache_control` |
| Other upload options, such as ACLs or storage classes | No | Set them for the whole bucket |
| Keys from environment variables | Yes | `vein_storage.bucket("name")` |
| Keys from AWS profiles, instance profiles and task roles | No | |
| Google Cloud Storage with a service account's key | Yes | [Google](storage.md#google-cloud-storage). Not tried on Google itself yet |
| `iam: true`, `gsa_email` | No | It needs the key |
| Mirror | Yes | [Two at once](storage.md#two-at-once-and-moving) |
| `public: true` | Yes | [Public buckets](storage.md#public-buckets). Vein sets no ACLs, so the bucket's policy decides |
| Your own service | Yes | [One of your own](storage.md#one-of-your-own) |

## Attaching

| Rails | | Vein |
|---|---|---|
| `has_one_attached`, `has_many_attached` | Yes | [`one` and `many`](storage.md#what-a-model-may-have) |
| `rails g model User avatar:attachment` | Yes | `vein g scaffold user avatar:attachment images:attachments` |
| `attach`, `attached?` | Yes | `attach`, `is_attached` |
| `service:` for one attachment | Yes | `vein_storage.many("images", service: "amazon")` |
| Named variants, `preprocessed: true` | Yes | `variants`, `ahead: true` |
| `io`, `filename`, `content_type`, `identify`, `key`, `metadata` | Yes | [`File`](storage.md#attaching-from-code). `metadata` is `custom` |
| Assigning replaces the files of a `has_many_attached` | Differently | `update` adds. `replace` does what assigning does |
| Keeping some of them with `signed_id` | Yes | `replace` with signed ids |
| `user.avatar = nil` | Yes | `{"avatar": null}`, or `Source.Nothing` |
| Nothing is uploaded until the record is saved | Differently | Files are uploaded after the checks and before the record is saved, and deleted if that fails. So a saved record always has its files |
| Validating size and type (a gem in Rails) | Yes | `max_size`, `types`, `max_files` |
| Deleting the files with the record | Yes | The `before_destroy` that the generator writes |
| `touch_attachment_records` | Yes | Always |

## Querying and removing

| Rails | | Vein |
|---|---|---|
| `joins(:avatar_blob).where(..)` | Yes | [`having_file`](storage.md#finding-records-by-their-files) |
| `where.missing(:avatar_attachment)` | Yes | `lacking` |
| `with_attached_avatar` | Yes | `load` |
| `purge`, `purge_later`, `detach` | Yes | [Deleting](storage.md#deleting) |
| Purging unattached uploads | Yes | A daily job does it from the start |

## Serving

| Rails | | Vein |
|---|---|---|
| Redirect mode, for five minutes | Yes | [Links](storage.md#links), `link_seconds` |
| `disposition: "attachment"` | Yes | `download: true` |
| Forcing a download for types that could run scripts | Yes | `inline_types`, `binary_types` |
| Links outside of a request | Yes | `url` needs no request. Set `host` for a full address |
| `urls_expire_in`, `expires_in:` | Yes | `seconds` for a link |
| Proxy mode, for all files or one | Yes | `proxy` |
| A CDN | Yes | `host` |
| Authenticated controllers | Yes | [With a login](storage.md#with-a-login) |
| `draw_routes = false`, `routes_prefix` | Yes | Leave out `draw`, `prefix` |
| Ranges | Yes | One part per request. Rails can send several |
| Streaming from the service to the client | Differently | Each answer is in memory first, up to `max_download` |

## Reading, analyzing and images

| Rails | | Vein |
|---|---|---|
| `download`, `download_chunk`, `open` | Yes | `download`, `download_part`, `open` |
| `analyzed?`, size, duration, angle, bit rate and so on | Yes | [`meta()`](storage.md#what-is-known-about-a-file) |
| Your own analyzers and previewers | Yes | [A layer](storage.md#other-kinds-of-files) |
| `representable?`, `representation`, `variant`, `preview` | Yes | `is_representable`, and a link with `transform` for all three |
| Made when first asked for, or `.processed` now | Yes | `url(transform: ..)`, or `variant` |
| Variant records, `with_all_variant_records` | Yes | Always on. Links need no query |
| `resize_to_limit`, `_fit`, `_fill`, `_pad`, `_cover`, `rotate`, `crop`, `quality`, `format` | Yes | [Images](storage.md#images) |
| Every other operation of libvips or ImageMagick | No | Change the image with a program, and attach the result |
| Converting types browsers don't show to PNG | Yes | |
| Lossy WebP, writing AVIF, animated variants | No | |

## Direct uploads and testing

| Rails | | Vein |
|---|---|---|
| `direct_uploads`, the checksum, the signed id | Yes | [Direct uploads](storage.md#direct-uploads), with the same JSON |
| The JavaScript library and its events | Yes | Rails' own: [`@rails/activestorage`](storage.md#direct-uploads) 8.1 works unchanged, tested in Chrome with a disk and with S3 |
| `form.file_field .. direct_upload: true` | No | Vein writes no HTML |
| CORS for S3 and Google | Yes | [CORS](storage.md#cors) |
| A login of your own | Yes | Call `direct_upload` from your controller |
| `file_fixture_upload` | Yes | `form_request` |
| Discarding files after tests, one folder per process | Yes | `Fakes` keeps them in memory |
| `ActiveStorage::FixtureSet` | Differently | `attach` after `load_fixtures` |
