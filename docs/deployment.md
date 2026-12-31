# Configuration and deployment

## Settings

| Variable | Default | What it does |
|---|---|---|
| `PORT` | 3000 | The port to listen on |
| `HOST` | this machine only | `0.0.0.0` listens on every network interface |
| `DATABASE_PATH` | `<app>.db` in the current folder | The SQLite file |

Change the defaults in `main.blood`:

```blood
vein.run(migrations(), vein.Config { port: 4000, public: true })
```

`PORT` still wins over `port`. `public: true` does the same as `HOST=0.0.0.0`.

For your own settings, call `vein.env("NAME", "default")` in `main` and [pass them to the app](controllers.md#settings-in-controllers). An empty variable counts as unset.

## Build

```sh
blood build shop.main -o bin/shop
```

The result is a native program that includes SQLite and your migrations. The server doesn't need Blood or Vein installed. Build on the same kind of system you deploy to: a program built on macOS doesn't run on Linux.

## Release

1. Copy the program to the server.
2. Run `./shop db:migrate`.
3. Restart the server.

It refuses to start while a migration is pending, so a forgotten step 2 shows up right away.

On SIGTERM or Ctrl-C, the server stops accepting connections, gives the requests in progress up to 5 seconds, and exits.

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
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

Keep secrets out of this file: put them in one that only root can read, and point to it with `EnvironmentFile=`.

### HTTPS

Vein speaks plain HTTP, so put a proxy in front and leave `HOST` unset, so that only the proxy can reach the app. With [Caddy](https://caddyserver.com), which gets certificates by itself, this is the whole configuration:

```text
api.example.com {
    reverse_proxy 127.0.0.1:3000
}
```

The proxy is also the place for rate limits and compression.

## Health checks

`GET /up` answers 200 while the process runs. It doesn't touch the database.

## Logs

Requests and errors go to stderr. [Request log](middleware.md#request-log) shows the format.

## The database

SQLite keeps everything in one file, plus `-wal` and `-shm` files next to it while the app runs. Foreign keys are enforced.

- Put it on a local disk, not a network drive.
- **Back it up** with SQLite's own tool: `sqlite3 shop.db ".backup shop-backup.db"`. Copying the file while the app runs can give you a broken copy.
- Run one copy of the app per database.

## Performance

Actions run one at a time. That's quick for short queries on SQLite, but one slow action delays everyone, so:

- Add an index for every column you filter or sort by.
- Paginate lists.
- Don't call other services from an action.

| Server limit | Value |
|---|---|
| Request body | 1 MiB |
| Open connections | 10,000 |
| Time for a whole request to arrive | 60 seconds |
