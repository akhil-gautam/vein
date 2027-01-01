# Encryption and passwords

## Encrypted columns

Whoever gets hold of the database or a backup can't read an encrypted column. It's Rails' `encrypts`. Make a key with `openssl rand -hex 32`, and keep it in the environment, apart from the database.

The field is a `vein.Encrypted` and the column is `.Text`:

```blood
fn store(mut record: Sample, tax_id: str) needs { std.sys.Env, std.sys.Random } fails { vein.CipherError, std.os.Errno } {
    let cipher = vein.Cipher.new(vein.env("ENCRYPTION_KEY", ""))?
    record.secret = cipher.encrypt("samples.secret", tax_id)?
}
```

```blood
let sealed = cipher.encrypt("users.tax_id", "123-45-6789")?
let text = cipher.decrypt("users.tax_id", sealed)?
```

- It uses AES-256-GCM, which also notices when someone changes the stored text.
- The column's name is part of the seal, so a value copied to another column doesn't open there.
- In JSON and in logs it's `"[ENCRYPTED]"`, and a request can't set it. Set it in the controller.
- The stored text is a third longer than the original, plus about 45 characters. [It can be compressed](#other-ways-to-make-a-cipher).

### Other ways to make a cipher

```blood
let random = vein.Cipher.new("000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f")?
let derived = vein.Cipher.from_password("a long password of ours", "and its salt")?
let sealed = random.with_own_keys().compressing().encrypt("samples.secret", "a long text")?
```

- **`from_password`** derives the key from a password and a salt, as Rails does. It takes a tenth of a second, so make the cipher once, in `main`, and pass it to your `App`.
- **`with_own_keys`** gives each value a key of its own, encrypted with the cipher's. It's envelope encryption. When you change the cipher's key, `cipher.rewrap("samples.secret", value)?` encrypts only that small key again.
- **`compressing`** makes texts of 140 bytes and more smaller first. Leave it out if a stranger can choose part of a text and see how long the result is.

Any cipher with the right key reads all of them. For a key per tenant, or one from a key service, make a cipher with it.

### Looking a value up

The same text encrypts to something else each time, so you can't search for it. If you have to, use `encrypt_searchable`, Rails' `deterministic: true`. Whoever reads the database can then tell which rows are equal.

```blood
let sealed = cipher.encrypt_searchable("users.email", "ann@example.com")
let found = sql"SELECT count(*) FROM users WHERE email = $sealed".scalar<i64>()?
```

A unique index works on such a column. To ignore case, encrypt `email.lower()`.

### Changing the key

```blood
let cipher = vein.Cipher.new(vein.env("ENCRYPTION_KEY", ""))?.also_reads(vein.env("OLD_ENCRYPTION_KEY", ""))?
let forms = cipher.searchable_forms("users.email", "ann@example.com")
let found = vein.from<Sample>().where_in("secret", forms).first()?
```

It writes with the new key and reads with both. Encrypt the rows again in [batches](queries.md#large-tables), then drop the old key.

### Encrypting a column that has rows

`also_reads_plain` takes text that isn't encrypted yet as it is, which Rails calls `support_unencrypted_data`. Deploy with it, encrypt the rows, then take it out:

```blood
let moving = cipher.also_reads_plain()
let batches = vein.from<Sample>().batches(500)
while batches.next()? is .Some(rows) {
    for row in rows {
        if row.secret.is_sealed() { continue }
        let text = moving.decrypt("samples.secret", row.secret)?
        let _ = vein.update_column<Sample, vein.Encrypted>(vein.key(row.id), "secret", moving.encrypt("samples.secret", text)?)?
    }
}
```

## Passwords

The field is a `vein.Password`, and the column is `.Text`. It's Rails' `has_secure_password`.

```blood
fn sign_up(name: str, password: str) -> Person needs { sql.Db, std.sys.Clock, std.sys.Random } fails { vein.Error, sql.Error, std.os.Errno } {
    let errors = vein.Errors.new()
    errors.length("password", password, min: 12, max: 200)
    if !errors.is_empty() { fail vein.Error.Invalid { errors } }
    vein.create(Person { name: name.clone(), password: vein.Password.hash(password)?, ..vein.Model.blank<Person>() })?
}

fn sign_in(name: str, password: str) -> Person needs { sql.Db } fails { vein.Error, sql.Error } {
    let person = vein.find_by<Person, str>("name", name)?
    if person is .Some(p) && p.password.matches(password) { return p }
    fail vein.Error.Unauthorized { detail: "Wrong name or password" }
}
```

It stores a PBKDF2 hash (HMAC-SHA512, 210,000 rounds) with a salt of its own. In JSON and in logs it's `"[FILTERED]"`, and a request can't set it directly.

Hashing takes a good part of a second of CPU on purpose. Limit how often a client may try.

## Tokens

`vein.token()?` gives 32 random bytes as 43 characters that are safe in a URL: for an API key, or a link in an email. It's Rails' `has_secure_token`.
