# Configuration and deployment

## Settings

| Variable | Default | What it does |
|---|---|---|
| `PORT` | 3000 | The port to listen on |
| `HOST` | this machine only | `0.0.0.0` listens on every network interface |
| `DATABASE_PATH` | `<app>.db` in the current folder | The SQLite file |
| `DATABASE_URL` | none | For an app on PostgreSQL: `postgres://user:password@host/name` |
| `DATABASE_CA` | the system's certificates | For an app on PostgreSQL: a PEM file with the authority that signed the database's certificate |
| `PROCESSES` | one per 4 CPUs and at least 2 on Linux, 1 elsewhere | How many server processes run. See [Processes and workers](#processes-and-workers) |
| `JOB_THREADS` | 3 | How many threads of each process run [background jobs](jobs.md). `0` for none |
| `MAIL_URL` | none, so mails wait | [How mails leave](mail.md#how-mails-leave), such as `smtp://user:password@host` |
| `MAIL_FROM` | `from@example.com` | Who mails are from: `Shop <hello@shop.example>` |
| `APP_HOST` | `http://localhost:3000` | Where links in mails lead: `https://shop.example` |
| `MAIL_PREVIEWS` | none | `true` shows all mails at `/vein/mails`, to everyone who can reach the app. Only for development |
| `STORAGE_SECRET` | made up, and kept in `storage/.secret` | Signs the links to [files](storage.md). Several machines need the same one: `openssl rand -hex 32` |
| `STORAGE_PATH` | `storage` in the current folder | Where the disk service keeps files |
| `WORKERS` | the CPUs divided by the processes | How many requests each process handles at the same time |

Change the defaults in `main.blood`:

```blood
vein.run(migrations(), vein.Config { port: 4000, public: true })
```

| Field | Default | |
|---|---|---|
| `port` | 3000 | |
| `public` | `false` | |
| `max_connections` | 50,000 | Open connections per process. More wait to be accepted |
| `max_body` | 1 MiB | A larger request body answers 413 |
| `idle_ms` | 60,000 | How long a request may take to arrive, and an idle connection may stay open |
| `drain_ms` | 5,000 | How long requests in progress may take to finish on shutdown |

`PORT` still wins over `port`. `public: true` does the same as `HOST=0.0.0.0`.

For your own settings, call `vein.env("NAME", "default")` in `main` and [pass them to the app](controllers.md#settings-in-controllers). An empty variable counts as unset.

## Build

```sh
blood build shop.main --release --lto full -o bin/shop
```

`--release` makes it fast. `--lto full` takes about a tenth off the time your code runs, for a slower build.

The result is a native program that includes SQLite and your migrations. The server doesn't need Blood or Vein installed. Build on the same kind of system you deploy to: a program built on macOS doesn't run on Linux.

## Release

1. Copy the program to the server.
2. Run `./shop db:migrate`.
3. Restart the server.

It refuses to start while a migration is pending, so a forgotten step 2 shows up right away.

On SIGTERM or Ctrl-C, the server stops accepting connections, gives the requests in progress up to 5 seconds, and exits.

To release without a restart, put the new program at the same path and send SIGHUP: `kill -HUP <pid>`. The server replaces its processes one at a time, and keeps an old one if its replacement doesn't start. A client may find its open connection closed, and should send that request again. In our test, no request that was cut off this way had been carried out.

### systemd

```ini
[Unit]
Description=shop API
After=network.target

[Service]
User=shop
WorkingDirectory=/srv/shop
Environment=PORT=3000
Environment=DATABASE_PATH=/srv/shop/data/shop.db
ExecStartPre=/srv/shop/shop db:migrate
ExecStart=/srv/shop/shop
ExecReload=/bin/kill -HUP $MAINPID
Restart=on-failure
LimitNOFILE=200000

[Install]
WantedBy=multi-user.target
```

Keep secrets out of this file: put them in one that only root can read, and point to it with `EnvironmentFile=`.

`LimitNOFILE` is how many connections and files may be open. The usual default of 1,024 is far too low for a busy server.

### HTTPS

Vein speaks plain HTTP, so put a proxy in front and leave `HOST` unset, so that only the proxy can reach the app. With [Caddy](https://caddyserver.com), which gets certificates by itself, this is the whole configuration:

```text
api.example.com {
    reverse_proxy 127.0.0.1:3000
}
```

The proxy is also the place for rate limits and compression.

## Background jobs, mail and files

- **Jobs** run in the server's processes. To give them their own, start a second service with `shop jobs`, and set `JOB_THREADS=0` for the first. [More about that](jobs.md#in-processes-of-their-own).
- **Mail** needs `MAIL_URL`, `MAIL_FROM` and `APP_HOST`, and [records in your DNS](mail.md#arriving-in-the-inbox). Processes that run only jobs need them too.
- **Files** on a disk are in the folder `storage`. Back it up together with the database, and keep it between releases. Several machines need a bucket instead: [Where files are kept](storage.md#where-files-are-kept).
- **Uploads** may be as large as `max_upload` in `storage.blood`. A proxy has a limit of its own, such as nginx's `client_max_body_size`.

## Health checks

`GET /up` answers 200 while the process runs. It doesn't touch the database.

## Logs

Requests and errors go to stderr: JSON lines when a program collects them, plain text on a terminal. [Request log](middleware.md#request-log) shows the format.

## Processes and workers

`shop server` is a supervisor. It handles no requests itself: it starts `PROCESSES` server processes, restarts any that dies, and passes on shutdown signals. Each process has `WORKERS` threads, and each thread handles one request at a time.

The processes are there for crashes. In Blood, a mistake such as reading past the end of a list ends the whole process, not only the request. The requests in that process are lost, the other processes carry on, and the supervisor starts a new one within milliseconds. Fix such a mistake soon anyway: a client that repeats the request can repeat the crash.

- **On Linux**, the kernel spreads connections over the processes. Have at least two.
- **On macOS** it doesn't, so the default is one process, and a crash means a moment without a server.
- **When actions wait**, for a slow query or another service, raise `WORKERS`. A waiting worker holds up the other requests on its connections. Up to 200 per process is fine.
- **`PROCESSES=0`** serves without a supervisor, for when something else restarts the program.

## The database

### PostgreSQL

Use it when more than one machine serves the app, or when many requests write at the same time. `vein new shop --postgres` creates an app that does. Its tests still run on in-memory SQLite.

```sh
export DATABASE_URL='postgres://shop:secret@db.example.com/shop'
```

- **Connections:** each worker has one, so the app opens up to `PROCESSES` × `WORKERS` per machine, plus one. Jobs add `JOB_THREADS` + 2 per process. Keep the total below PostgreSQL's `max_connections`. One per core of your machine is a good start: [more isn't faster](performance.md#vein-and-axum-on-postgresql).
- **`vein.PatientNet`** in `main.blood` saves four system calls for each question to the database. It doesn't check again whether a connection is alive if that answered in the last tenth of a second. You can remove it.
- **Encryption:** Vein uses TLS when the server offers it, and then always checks the certificate. For one signed by a private authority, as on Amazon RDS, download the authority's certificate and set `DATABASE_CA` to the file. Add `?sslmode=require` to refuse an unencrypted connection. For a server on the same machine without a valid certificate, use `?sslmode=disable`.
- **Slow queries:** end them with `?options=-c%20statement_timeout%3D5000`. Leave that out for `db:migrate`, since building an index can take longer.
- **PgBouncer:** in transaction mode, set `pool.stmt_cache = .Off` in `main.blood`, next to `pool.max_size`.
- **When it's down**, requests answer 503 at once, and the app reconnects by itself.
- **Errors:** Vein's log names the kind of failure. PostgreSQL's own log has the details.

The cryptography is AWS-LC, Amazon's version of BoringSSL. The Blood code that connects to it, and Blood's PostgreSQL client, are pre-alpha and haven't been audited. Keep the database on a private network.

### SQLite

SQLite keeps everything in one file, plus `-wal` and `-shm` files next to it while the app runs. Foreign keys are enforced.

- Put it on a local disk, not a network drive.
- **Back it up** with SQLite's own tool: `sqlite3 shop.db ".backup shop-backup.db"`. Copying the file while the app runs can give you a broken copy.
- Run the app on one machine per database.
- Any number of requests can read at the same time, but only one can write. Keep transactions short.

## Performance

[Performance](performance.md) has measurements, and what to check before a busy day.
