# Several databases

Every model function takes its database from the `sql.Db` that's provided around it. So you choose a database by choosing a layer, for as long as a block lasts.

## Reading from a replica

Open the replica for the requests or functions that only read:

```blood
fn report(config: sql.pg.PoolConfig) -> i64
    needs { std.sys.Net, std.sys.Dns, std.sys.Poll, std.sys.Clock, std.sys.Random, std.sys.TlsRoots, crypto.Crypto, tls.Tls }
    fails { sql.Error }
{
    provide { sql.pg.Open(config), sql.ReadOnly } {
        vein.from<Author>().count()?
    }
}
```

`sql.ReadOnly` refuses to write, which is Rails' `while_preventing_writes`. Opening a pool takes time, so open it once in `main.blood` and keep it for as long as the program runs.

### Switching by itself

Rails' `DatabaseSelector` sends `GET` requests to the replica, and everything else to the primary. In Vein, the `App` does it:

```blood
// not checked here: vein_pg/replica_tests.blood has the whole app
pub layer App(primary: sql.pg.Pool, replica: sql.pg.Pool): vein.Application
    needs { std.sys.Net, std.sys.Dns, std.sys.Poll, std.sys.Clock, std.sys.Random, std.sys.TlsRoots, crypto.Crypto, tls.Tls }
{
    fn routes(mut r: vein.Routes) { draw(mut r) }

    fn call(c: vein.Ctx) -> http.Response fails { vein.Error, sql.Error } {
        if c.may_read_replica() {
            provide { sql.pg.Pooled(replica), sql.ReadOnly } { dispatch(c)? }
        } else {
            provide { sql.pg.Pooled(primary) } { dispatch(c)? }
        }
    }
}
```

`dispatch` is the `match` on `c.controller`, moved into a function of its own.

A replica is a moment behind, so a client might not see what it just saved. Provide `vein.ReadYourWrites(2)` after `vein.Rack`: for 2 seconds after a write, a cookie makes `may_read_replica` false for that client. One that drops cookies always reads from the replica.

## A second database

Give its tables models and migrations of their own, and open it around the code that uses it:

```blood
fn copy_author(author: Author, archive: sql.pg.Pool)
    needs { std.sys.Net, std.sys.Dns, std.sys.Poll, std.sys.Clock, std.sys.Random, std.sys.TlsRoots, crypto.Crypto, tls.Tls }
    fails { vein.Error, sql.Error }
{
    provide { sql.pg.Pooled(archive) } {
        let _ = vein.create(author)?
    }
}
```

`sql.pg.Pool.open(config)?` opens a pool once, and `sql.pg.Pooled` borrows it for a block. `vein.migrate(list)?` migrates whichever database is provided.

A transaction covers one database, and so does a join. To load an association across two, read the keys from one and use `where_in` on the other.

## Shards

Keep one pool per shard, and pick it in `call`, as above. Everything inside the block then uses that shard, which is what `connected_to(shard: ..)` and Rails' `ShardSelector` do:

```blood
// not checked here
let tenant = c.request.header("X-Tenant") ?? ""
if tenant.starts_with("eu-") {
    provide { sql.pg.Pooled(europe) } { dispatch(c)? }
} else {
    provide { sql.pg.Pooled(america) } { dispatch(c)? }
}
```

Take the tenant from something that you checked, such as an access token, and not from a header that anybody can send.

## Listening

A callback or a transaction sends a notification with [`vein.notify`](models.md#callbacks), and PostgreSQL delivers it when the transaction commits. Blood's `pg` library, which every app on PostgreSQL already has, receives them on a connection of its own:

```blood
fn wait_for_orders(config: pg.Config)
    needs { std.sys.Net, std.sys.Dns, std.sys.Poll, std.sys.Clock, std.sys.Random, std.sys.TlsRoots, std.sys.Stdio, crypto.Crypto, tls.Tls }
    fails { pg.Error }
{
    let c = pg.connect(config)?
    defer c.close()
    c.listen("orders")?
    while true {
        while c.poll_notification()? is .Some(n) { std.sys.Stdio.eprintln("order ${n.payload}") }
        std.time.sleep(std.time.millis(20))
    }
}
```

Run it as a program of its own, or as a command: check `vein.command()` in `main` before `vein.run`. PostgreSQL doesn't keep notifications for a listener that's away, so after connecting, first look in the table for what you missed.
