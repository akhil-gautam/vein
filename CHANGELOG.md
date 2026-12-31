# Changelog

Vein follows [Semantic Versioning](https://semver.org). Until 1.0, a minor version may break your code.

## 0.1.0 - 2026-12-31

The first release, for Blood 0.0.28.

- **Routing:** `resources`, `namespace`, `nested` and single routes, with a `/up` health check.
- **Controllers:** typed path and query parameters, JSON responses, pagination, sorting and bearer tokens.
- **Models:** permitted attributes, validations, automatic timestamps, and create, save, find and destroy.
- **Queries:** chainable filters, order, limit and offset, on SQLite.
- **Errors:** RFC 9457 `application/problem+json` for every failure, with database causes only in the log.
- **Middleware:** request log and CORS.
- **Commands:** `server`, `routes`, `db:migrate` and `db:status`.
- **`vein`:** `new`, and `g scaffold`, `model`, `controller` and `migration`.
- **Testing:** `vein.request`, with no sockets and an in-memory database.
