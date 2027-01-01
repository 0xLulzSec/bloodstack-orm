# Security Policy

`bloodstack-orm` (`bloodstack_orm`) — SQLite ORM for Blood: query builder, model layer, schema builder, migrations, relations, and transactions, with bound parameters only.

This package follows the
[Bloodstack umbrella security policy](https://github.com/0xLulzSec/bloodstack/blob/main/SECURITY.md).
Where this file is stricter, this file wins for this package.

Blood is early pre-alpha, and this package inherits that reality.
This package uses no TLS, and no cryptography of its own beyond
what the vendored SQLite build contains; nothing here is audited or
certified.
Do not treat a green test or lint result from this package as a
security audit of your own code.

## Reporting a vulnerability

**Do not open a public issue for a security vulnerability.**

Report it privately by email to
<anonymous@rebirth666.com>, or through GitHub private
vulnerability reporting for this repository:
<https://github.com/0xLulzSec/bloodstack-orm/security/advisories/new>

A useful report includes:

- the package name and exact version, and the Blood toolchain version
  (`blood --version`);
- the affected component and the security property that fails;
- a minimal reproduction: code, configuration, and steps;
- the impact you observed, and the conditions needed to trigger it.

Please do not include real credentials, tokens, or private data from
third parties. Redact secrets and use synthetic values.

## Responsible disclosure

- Coordinated-disclosure window: **90 days** from the private report,
  or until a fix is released, whichever comes first. If a fix needs
  longer, maintainers will say so in the private thread and agree a
  new date with the reporter.
- Do not access, modify, or exfiltrate data that is not yours while
  testing. Test against your own installation and your own data.
- Do not run denial-of-service tests against infrastructure you do
  not own.
- Good-faith reporters are credited in the advisory and changelog,
  unless they ask not to be named.
- There is currently **no paid bug-bounty program**.

## What to expect from maintainers

Targets for an independently maintained project, not an SLA:

| Step | Target |
|---|---|
| Acknowledge a private report | within 7 days |
| Confirm or dispute the issue, with reasoning | within 14 days |
| Fix released, or a dated plan shared with the reporter | within 90 days |
| Public advisory with the fix | together with the fixed release |

## Supported versions

| Scope | Supported |
|---|---|
| This package | The **latest released version**, on the Blood toolchain version stated in its release notes. |
| Older releases | **Not supported.** Security fixes land in a new release; upgrade to the latest. |
| Unreleased branches and forks | Not supported. |
| Before the first tag | Only the current `main`; no version is labeled shipped. |
| Blood itself | Upstream — report toolchain vulnerabilities to the Blood project. |

## Declared surface

- Capabilities (`caps`): none (`caps: []`) — opening a database file is the caller's
  declared capability
- FFI / native bridges: declared FFI symbols only: the exact `sqlite3_*` list plus
  `memcpy`/`strlen` in `package.blood` (no wildcard), linked against
  the vendored official SQLite amalgamation pinned at 3.55.0 in
  `vendor/` (public domain; source archive hash and SBOM in
  `vendor/README.md` / `vendor/sbom.cdx.json`); no system
  `libsqlite3` is linked
- Dependencies: none (`deps: []`)
- External services / data leaving the machine: the SQLite driver
  talks only to a local database file the caller names. The
  PostgreSQL wire client (`postgres.blood`) contacts exactly the
  host/port in the caller's `PgConfig`, and only when the caller
  provides `std.sys.Net`/`std.sys.Dns`/`std.sys.Random` and grants
  `[.Net, .Random]`; the library root itself stays `caps: []`.
  **It has no TLS**: credentials and data cross the network in
  plaintext (SCRAM/MD5 protect the password itself, not the
  session), and cleartext password auth is refused unless the
  caller explicitly opts in. Use a trusted network or a tunnel.

Values reach SQLite and PostgreSQL as bound parameters (PostgreSQL
parameters travel in Bind, never spliced into the Parse SQL). The
`raw_query` escape hatch accepts developer-written statement
structure only: literals, quoted identifiers, comments,
multi-statement text, DDL/PRAGMA/ATTACH and unguarded
UPDATE/DELETE are refused, and every value binds to an anonymous
`?`. `ConnectionPool` is bounded (max_size/timeout/waiters) and
refuses foreign/stale lease release and close-with-leak.
Identifiers (tables,
columns, sort keys) must come from the caller's own schema/allowlist,
never from untrusted input spliced into SQL. A database file is
untrusted input: open only files whose provenance the caller accepts,
and keep the build's hardening flags (no extension loading,
`TRUSTED_SCHEMA=0`, `MAX_ATTACHED=0`) intact — weakening them in a
fork is outside this policy's declared surface. Debug output must
never be treated as safe to log with real row values.

Anything beyond this declared surface is a defect; report it as above.

## Scope

In scope: this package's code and its published release artifacts.
Out of scope: the Blood toolchain itself (report upstream),
third-party services this package merely connects to, and
vulnerabilities that require an attacker to already control the
machine, the deployment environment, or the application's own
secrets. When in doubt, report privately and let maintainers triage.
