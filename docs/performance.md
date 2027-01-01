# Performance

## Before a busy day

1. **Index what you filter and sort by.** Vein indexes `created_at` and `references` columns. The rest is up to you, and nothing else matters as much. On a table with 1 million rows, sorting by a column without an index took PostgreSQL 1.6 seconds per request. With one, it took under a millisecond.
2. **Take stock in one statement.** Reading a number, checking it and saving the result sells the last item twice on PostgreSQL. See [Two requests at the same time](models.md#two-requests-at-the-same-time).
3. **Use `paginate_by_id` for long lists**, and `c.list` when nobody reads the total. The last page by id is as quick as the first. See [Lists](controllers.md#lists).
4. **Don't call other services from an action** if you can avoid it. If you can't, raise `WORKERS`.
5. **Let a CDN or proxy answer** what's the same for everyone: `c.render(200, products).with_header("Cache-Control", "public, max-age=5")`. Five seconds is enough to take most of the load of a product page.
6. **Run more than one machine**, on PostgreSQL, behind a load balancer that checks `/up`.
7. **Test with your own data** and a tool like [wrk](https://github.com/wg/wrk), from another machine.

## Vein and Axum on PostgreSQL

[Axum](https://github.com/tokio-rs/axum) is one of the fastest Rust frameworks. Both programs sent the same SQL to the same PostgreSQL 18, from a table with 1 million rows, and answered with the same JSON. Axum used tokio-postgres, deadpool and mimalloc. Both were built with full link-time optimization, and neither logged requests. 128 clients, everything on one Apple M5 laptop with 10 cores. Vein ran 10 workers. Medians of 7 rounds of 4 seconds that took turns, with no other program busy. This was on Blood 0.0.28. In a shorter comparison, 0.0.30 answered 3% more on the history and about as much on the others.

With 10 database connections, one per core:

| | Requests per second: Vein / Axum | Half took under, ms | 99% took under, ms |
|---|---|---|---|
| One record | **96,200** / 94,200 | 1.32 / 1.34 | 1.66 / **1.49** |
| A record's history, a short list | **62,100** / 58,700 | **2.05** / 2.16 | 2.53 / **2.47** |
| A page of 25 records | **15,700** / 14,600 | **8.11** / 8.67 | 9.76 / **9.53** |

With more connections than cores. Vein has one question at a time per worker, so it never used more than 10 of them:

| | 16 connections: Vein / Axum | 99%, ms | 30 connections: Vein / Axum | 99%, ms |
|---|---|---|---|---|
| One record | 96,100 / **97,000** | 1.66 / **1.53** | 96,200 / **97,400** | **1.70** / 1.93 |
| A record's history | 62,700 / **64,700** | **2.54** / 2.62 | 62,600 / **65,800** | **2.54** / 3.75 |
| A page of 25 records | **15,800** / 15,100 | **9.67** / 12.6 | **15,800** / 15,200 | **9.83** / 141 |

What this says:

- **With one connection per core, Vein answers 2 to 8% more requests.** That's a small lead, on one laptop. Axum's slowest 1% are 2 to 10% quicker.
- **With more connections, Axum is 3 to 5% ahead on the history** and 1% on the single record. Vein is 4 to 5% ahead on the page of 25. The laptop is fully busy on the history, so the CPU time of a whole request decides. Vein itself needs less than Axum (52 against 58 µs), but PostgreSQL needs about 10 µs more for each of Vein's queries. The likely reason is that a worker of Vein sleeps while its query runs, and PostgreSQL has to wake it for each answer, while Axum's threads are still busy with other requests.
- **More workers than cores don't fix that.** With 16 workers, Vein answered 1 to 2% more, but the slowest 1% of the history went from 3 to 90 ms.
- **Looking for the answer before going to sleep makes it worse.** A worker that looked for 15 µs first answered 7 to 9% less, and one that looked for 40 µs 11 to 19% less, because that time is missing elsewhere.
- **Axum's slowest requests get slower with 30 connections, and Vein's don't.** The database then has more to do at once than the laptop has cores.
- **Vein likes to have its cores to itself.** When another program took one of them, Vein's slowest requests got slower than Axum's: a connection stays with its worker, and waits while that worker does. Don't run other busy programs on the same machine.

So on PostgreSQL, set `PROCESSES` × `WORKERS` to the number of cores, unless your actions wait for other services.

## Measurements on SQLite


Requests per second on an Apple M5 laptop with 10 cores, over 128 connections, with the load generator on the same machine. Each number is the median of three runs. The app is [`apps/blog`](../apps/blog) on SQLite, and does the same work in each version. Axum ran without a request log, and Vein with one. These are from before the last changes to Vein 0.2.0.

| | Vein 0.1.0 | Vein 0.2.0 | Axum |
|---|---|---|---|
| `GET /up`, no database | 165,000 | 195,000 | 186,000 |
| `GET /posts/1`, one record | 41,000 | 177,000 | 185,000 |
| `GET /posts`, 25 records | 33,000 | 87,000 | 177,000 |

The slowest 1% of Vein's requests took 5 to 7 ms, and of Axum's 1 to 2 ms. Around 190,000 requests per second the laptop itself is the limit, so the first two rows don't show which is faster.

With 1 million rows and 10 workers, over 64 connections for PostgreSQL and 128 for SQLite:

| | PostgreSQL | SQLite |
|---|---|---|
| One record | 74,000 to 91,000 | |
| A page with `paginate_by_id` | 58,000 to 77,000 | |
| A page with `paginate`, newest first | 9,800 to 17,000 | 24,000 |

Other results:

- **Creating records:** 50,000 per second on PostgreSQL, 16,000 on SQLite. Each index makes writing slower, so add those you use and no more.
- **5,000 connections:** 174,000 requests per second, no timeouts, 18 MB of memory. Half the requests took under 23 ms, and 99% under 175 ms.
- **A crash:** the next request was answered after 24 ms.
- **A reload** with SIGHUP while 40 clients were creating records: every record answered with 201 was stored. About 40 requests met a closed connection, and none of those was stored.

These are from one laptop. Vein hasn't been measured on a Linux server yet, so measure on yours before you plan capacity.

## What Vein does

- Every CPU serves requests, and new connections go to the workers that have the fewest.
- A worker first answers whoever has waited longest. Without that, a few connections on each worker waited twice as long as the others, every time.
- It leaves out reads that would find nothing (`vein.PatientNet`): the one right after sending a query, and the check whether a connection is still alive if it answered in the last tenth of a second. That saves four system calls per query.
- The database parses each query once per connection, then reuses it.
- A list and its count go to PostgreSQL in one trip, and the count stops at 10,000 rows.
- The log is written in batches, so a request never waits for the disk or terminal behind it.
