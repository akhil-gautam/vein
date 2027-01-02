# Background jobs

Sending an email or resizing a photo takes longer than a client should wait. A job does it after the response has gone out. Vein's job system is called **Pulse**, and works like Rails' Active Job with Solid Queue: jobs are rows in your database, so there's no Redis to run, and a job is stored only if the transaction around it commits.

```sh
vein g job send_welcome user_id:int
blood pkg lock
blood run shop.main -- db:migrate
```

The first job also adds the package, its tables and `jobs.blood`. From then on the server runs jobs, on three threads per process.

## Writing one

A job is a struct. Its fields are what it works with:

```blood
@derive(std.Json)
pub struct SendWelcome { pub user_id: i64 }

impl vein_pulse.Job for SendWelcome {
    fn name() -> str { "send_welcome" }
    fn settings(_job: SendWelcome) -> vein_pulse.Settings { vein_pulse.Settings { attempts: 5, wait: .Growing } }
}

fn send_welcome(run: vein_pulse.Run) needs { sql.Db } fails { vein_pulse.Failure, vein.Error, sql.Error } {
    let job = run.job<SendWelcome>()?
    let user = vein.find<User>(vein.key(job.user_id))?
    // send the email to user
}
```

`jobs.blood` picks the function, as `main.blood` does for controllers:

```blood
// not checked: part of jobs.blood
match run.name {
    "send_welcome" => send_welcome(run)?,
    // vein:jobs
    _ => fail run.unknown(),
}
```

- **Pass ids, not records.** The record may have changed by the time the job runs.
- **A job can run twice.** When a process is killed in the middle, or loses the database just as the job ends, the job starts again. Write it so that the second time does no harm: look whether the work is done, or use [steps](#long-jobs).
- **Keep the name.** Rows that wait in the database have it.

## Starting one

```blood
let _ = vein_pulse.later(Welcome { user_id: user.id })?
let _ = vein_pulse.later(Welcome { user_id: user.id }, after: 3600)?
let _ = vein_pulse.later(Welcome { user_id: user.id }, queue: "mail", priority: .Some(-5))?
let _ = vein_pulse.later_all([Welcome { user_id: u.id } for u in users])?
vein_pulse.now(Welcome { user_id: user.id })?
```

- **`later`** returns the job's id. `after` is in seconds, and `at` takes a `vein.DateTime`.
- **`later_all`** stores many with few statements. For different kinds at once, use `vein_pulse.enqueue` with `vein_pulse.plan(job)`.
- **`now`** runs it here, without a row. Nothing is tried again.

In a transaction, the job exists only if the transaction commits. So a job never looks for a record that was rolled back:

```blood
sql.tx_write { mut tx =>
    provide { sql.InTx(tx.id()) } {
        let saved = vein.create(User { name: "Ada", ..vein.Model.blank<User>() })?
        let _ = vein_pulse.later(Welcome { user_id: saved.id })?
    }
}?
```

From a model's callback, which returns SQL:

```blood
impl vein.Model for User {
    fn blank() -> User { User { id: 0, name: "", created_at: vein.DateTime.blank(), updated_at: vein.DateTime.blank() } }
    fn assign(mut user: User, mut p: vein.Params) { p.set("name", mut user.name) }
    fn validate(_user: User, mut _errors: vein.Errors) { }
    fn after_create(user: User) -> vein.Effects { vein.Effects.of(vein_pulse.queries(Welcome { user_id: user.id })) }
}
```

## When it fails

A job that fails counts one attempt. By default there's only one, as in Rails. `attempts: 5` tries four more times:

| `wait` | Time between attempts |
|---|---|
| `.Seconds(30)` | 30 seconds |
| `.Growing` | 3 seconds, then 18, 83, 258 and so on |

To each, Pulse adds up to 15%, so that jobs which failed together don't all come back together. After the last attempt, the row stays as `failed`, until you [retry or discard it](#watching-them).

A job can decide for itself:

```blood
fn charge(run: vein_pulse.Run) fails { vein_pulse.Failure } {
    if run.attempt == 1 { fail vein_pulse.again("the bank is busy") }
    if run.attempt == 2 { fail vein_pulse.Failure.Retry { why: "still busy", attempts: .Some(10), seconds: .Some(600) } }
    if run.attempt == 3 { fail vein_pulse.Failure.Discard { why: "the order is gone" } }
    fail vein_pulse.Failure.Stop { why: "the card was refused" }
}
```

- **`again`** and **`Retry`** try once more, `Retry` with numbers of its own.
- **`Discard`** deletes the job: nobody needs to know.
- **`Stop`** keeps it as failed at once, without the attempts that are left.

To be told, write `failed(run, why)` or `discarded(run, why)` in the `Work` layer. They run after the job has been settled.

## Queues and threads

Each job has a queue, `default` if it doesn't say, and a priority. The lowest number runs first.

`JOB_THREADS` sets how many threads each process has for jobs. With `0`, it runs none. For a group of threads that only does certain queues, list pools in `main.blood`:

```blood
// not checked: part of main.blood
vein_pulse.Workers(.{
    threads: vein_pulse.threads(),
    pools: [
        vein_pulse.Pool { queues: ["urgent", "default"], threads: 4 },
        vein_pulse.Pool { queues: ["mail*"], threads: 1 },
    ],
}),
```

A pool empties its first queue before it looks at the next. `"*"` is every queue, and `"mail*"` all that start with `mail`.

### In processes of their own

Jobs share the server's CPUs. To keep them apart, run them elsewhere, on the same machine or another:

```sh
./shop jobs                  # runs jobs, and answers no requests
JOB_THREADS=0 ./shop         # answers requests, and runs no jobs
```

`PROCESSES` and `JOB_THREADS` work for both.

On SIGTERM, a process takes no more jobs and gives those that run the time in `drain_ms` to finish. Any that are still running then go back to the queue. With `PROCESSES=0` nobody would end the process, so it waits until they're done. If a process is killed, the others notice after a minute and take over its jobs. One without attempts left counts as failed.

**Connections:** on PostgreSQL each job thread needs one, plus two per process. The generator adds them to the pool: `pool.max_size += vein_pulse.connections()`. If you list pools, pass them: `vein_pulse.connections(pools)`.

### How fast it is

Jobs that do nothing, in one process on an Apple M5 with PostgreSQL 18 on the same machine, next to one worker of Solid Queue 1.7 on Ruby 4.0 and Rails 8.1. That Ruby was built without its compiler, YJIT. With it, Solid Queue would do better, and we haven't measured by how much:

| | Pulse | Solid Queue |
|---|---|---|
| Run with 3 threads | 19,000 a second | 800 |
| Run with 10 threads | 26,000 | 1,160 |
| Stored one by one | 21,000 | 1,470 |
| Stored with `later_all` | 190,000 | 11,500 |
| From storing to starting, usually | 50 ms | 60 ms |

Real jobs take longer than that, so your own work and the database decide. What these numbers say is that Pulse adds about 0.1 ms to each.

- **A long queue** costs little. With 200,000 more jobs waiting, 3 threads ran 14,000 to 20,000 a second, the least when the others were paused.
- **A limit** costs more: 4,300 a second when all jobs share one.
- **An idle pool** looks for work ten times a second. That's the 50 ms. `poll_ms` in a `Pool` changes it.
- **SQLite** has one writer at a time: about 1,800 to 2,500 jobs a second, and more threads don't help.

## Limits

To run only one import per shop at a time, in all processes together:

```blood
@derive(std.Json)
pub struct Import { pub shop_id: i64 }

impl vein_pulse.Job for Import {
    fn name() -> str { "import" }
    fn settings(job: Import) -> vein_pulse.Settings {
        vein_pulse.Settings { limit: .Some(vein_pulse.Limit { key: "import ${job.shop_id}", to: 1, otherwise: .Wait }) }
    }
}
```

With `.Drop`, a job isn't stored at all while `to` others with its key wait or run, and `later` returns `.None`. That includes those that wait for their time or for another attempt.

## Repeating jobs

List them in the `Work` layer:

```blood
pub fn repeats() -> Vec<vein_pulse.Repeat> {
    [
        vein_pulse.cron("30 9 * * mon-fri", Cleanup {}),
        vein_pulse.every(300, Cleanup {}),
    ]
}
```

- **The times are UTC.** The fields are minute, hour, day of the month, month and day of the week.
- Each time runs once, however many processes there are.
- If the app was down at that time, the job runs once when it's back.

## Long jobs

A release shouldn't have to wait for an hour's work. Split it into steps: what's done isn't done again, and a step remembers how far it got.

```blood
fn rename_all(mut run: vein_pulse.Run) needs { sql.Db } fails { vein_pulse.Failure, vein.Error, sql.Error } {
    run.step("rename") { mut step =>
        loop {
            let last = std.num.parse_i64(step.cursor()) ?? 0
            let users = vein.from<User>().where_gt("id", vein.key(last)).order("id").limit(100).all()?
            if users.is_empty() { break }
            // rename them
            step.advance("${users[users.len() - 1].id}")?
        }
    }?
    run.step("tell everyone") { mut _step => () }?
}
```

When the process is about to stop, `advance` ends the job, and it goes on from there in another process. That costs no attempt. It's Rails' `ActiveJob::Continuable`. A job without steps can ask `run.is_ending()?` now and then.

## Watching them

| Command | What it does |
|---|---|
| `jobs` | Runs jobs, without serving requests |
| `jobs:status` | Counts the jobs in each queue |
| `jobs:failed` | Lists failed jobs, the last 50 first |
| `jobs:retry ID`, `jobs:retry all` | Runs a failed job again |
| `jobs:discard ID`, `jobs:discard all` | Deletes a job, or all failed ones |
| `jobs:pause QUEUE`, `jobs:resume QUEUE` | Takes no more jobs from a queue, and goes on |
| `jobs:repeats` | Lists the repeating jobs |

The same from code, for a page of your own:

```blood
let counts = vein_pulse.counts()?
let failed = vein.from<vein_pulse.Entry>().where_eq("state", "failed").order("-id").limit(20).all()?
let again = vein_pulse.retry_failed()?
vein_pulse.pause("mail")?
vein_pulse.resume("mail")?
```

Finished jobs are deleted. Failures and the time each job took are in the log.

## Testing

`work_off` runs every job that's due, without threads, and returns how many ran:

```blood
let _ = vein_pulse.later(Welcome { user_id: user.id })?
assert vein_pulse.waiting<Welcome>()?.len() == 1
assert vein_pulse.work_off()? > 0
```

A test needs the `Work` layer among its layers. `vein g job` writes one.

## Active Job, section by section

| In the [Rails guide](https://guides.rubyonrails.org/active_job_basics.html) | | Pulse |
|---|---|---|
| Creating a job, `perform_later`, `perform_now` | Yes | `vein g job`, `later`, `now` |
| `set(wait:, wait_until:, queue:, priority:)` | Yes | `after`, `at`, `queue`, `priority` |
| `perform_all_later` | Yes | `later_all`, `enqueue` |
| Solid Queue: workers, threads, queue order, wildcards, pausing | Yes | [Queues and threads](#queues-and-threads) |
| Solid Queue: concurrency limits | Yes | [Limits](#limits) |
| Solid Queue: recurring tasks | Yes | [Repeating jobs](#repeating-jobs), in UTC |
| Transactional integrity, `enqueue_after_transaction_commit` | Yes | The jobs are in the same database |
| `queue_as` with a block, `queue_with_priority` | Yes | `settings` sees the job |
| `queue_name_prefix` | No | Write the whole name |
| `before_enqueue` with `throw :abort` | Yes | `before_enqueue` returns `false` |
| `before_perform`, `around_perform`, `after_perform` | Differently | Code in `perform`, or a layer around `Work` |
| `retry_on`, `discard_on`, `after_discard`, `rescue_from` | Yes | [When it fails](#when-it-fails) |
| Continuations | Yes | [Long jobs](#long-jobs) |
| GlobalID arguments | Differently | Pass the id |
| Supported argument types, serializers | Differently | Whatever `std.Json` can write |
| Other backends (Sidekiq, Resque) | No | |
| Mission Control, the dashboard | Differently | Commands and functions |
| `perform_enqueued_jobs`, `assert_enqueued_with` | Yes | `work_off`, `waiting` |
| Action Mailer, Action Text | No | Vein has neither |
