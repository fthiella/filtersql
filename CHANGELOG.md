# Changelog

All notable changes to this project will be documented in this file.

## [1.3.5] - 2026-12-20

### Added
- **`max_limit`** (`Datasource` and `filtersql()`): server-side cap on the
  rows of a `select()`. A payload with no `limit` gets the default page
  instead of an unbounded query, and `limit.length` above the cap raises
  `ValidationError`. Rejected from the payload like the other server-side
  parameters.

### Fixed
- A non-string filter `operator` (`["="]`, `{}`) raised `TypeError:
  unhashable type`; it now raises `ValidationError`.
- A non-string `value_type` on a Postgres JSONB path raised
  `AttributeError`; it now raises `ValidationError`.

### Examples
- Refactored `cursor_pagination.py`, `datatables_example.py`, and
  `filtersql-form.js` around a shared declarative `schemas.py` with
  startup validation, per-source `scope_column`, server-side field
  validation, and name-based DataTables column mapping.

### Documentation
- README/SPECS: `filtersql(**d)` always raises `TypeError` since 1.3.4; the
  call that still binds client-supplied policy keys is
  `filtersql(payload, **d)`. Fixed a dead `blob/main` link.

## [1.3.4] - 2026-11-04

### Changed (breaking)
- **`payload` is positional-only.** `filtersql(payload, /, *, dbms, ...)`
  now enforces `payload` with `/`. Both `filtersql(payload={...})` and
  `filtersql(**client_dict)` — where `client_dict` contains a
  `"payload"` key plus policy keys — raise `TypeError`. This closes the
  last variant of the dictionary-merging bypass: in 1.3.3 the merge was
  already blocked for client dicts *without* a `"payload"` key, but a
  client dict that happened to include one still had its `scope`,
  `allowed_columns`, `dbms`, etc. silently bound to the server
  arguments. Payload is now the one argument that cannot be a keyword.
- **`**kwargs` are gone.** Payload fields must live inside the payload.
  `filtersql(payload, cursor=..., direction=..., filters=...)` now
  raises `TypeError`. 1.3.3 still accepted these as keyword arguments
  (see the upgrade checklist below); 1.3.4 does not, because removing
  `**kwargs` entirely is what closes the misspelled-policy bug that
  1.3.3 could only narrow.

### Fixed
- **Raw field validation hardening.** Columns and filters with
  `raw=True` bypassed the identifier type check and the empty-string
  check (the old code did `str(field)` unconditionally). A raw column
  `{"field": "", "raw": True}` produced `SELECT  ` (invalid SQL); a
  raw column `{"field": 123, "raw": True}` produced `SELECT 123` and
  succeeded by accident. Both columns and filters now validate the
  field via `_require_identifier_str` and reject an empty or
  whitespace-only string with `InvalidIdentifierError`, even when
  `raw=True`. A non-string field raises `InvalidIdentifierError: ...
  must be a string`, not `AttributeError`.
- **Non-string, falsy `field` reports the right problem.** A filter,
  order item, or column dict whose `field` was `None`, `0`, `[]` or
  `{}` used to be reported as "Filter is missing required 'field'
  key" — because the presence check was `not field`, which is true for
  any falsy value. The key-presence check is now `'field' not in x`,
  and the value check runs separately, so `{"field": 0}` reports
  `InvalidIdentifierError: Column field must be a string, got int.`
  A payload that actually omits the key still raises the
  `ValidationError` for a missing key.
- **`parseDatatableArgs` no longer raises on client input.**
  `columns[²][data]` (`str.isdigit()` is true for `²` but `int()`
  raises) and conflicting keys such as `a[0][b]` and `a[0][b][c]`
  in the same query string raised `ValueError` / `TypeError` out of
  the parser. Non-string keys are now skipped, conflicts are resolved
  first-wins, and unmatched keys are dropped without the stray
  `print()`. A `None` value is kept as a leaf rather than replaced by
  a dict when a longer key follows.
- **DataTables example: bad shapes return 400, not 500.** A client
  sending `columns[0][search]=x` or `order[0]=x` (a string where the
  example expected a dict) reached `.get()` on a non-dict and
  returned 500. Such entries are skipped. An `order` entry with no
  `column` is skipped too — it used to default to column 0 and sort
  by the first column silently. Negative column indexes are skipped.

### Tests
- New coverage for `raw=True` with an empty, whitespace-only, and
  non-string `field` in `columns` and in a filter, asserting
  `InvalidIdentifierError` and no invalid SQL emitted.
- New coverage for `filtersql(payload={...})` and for
  `filtersql(**client_dict)` raising `TypeError`, and for
  `filtersql(payload, cursor=...)` raising `TypeError` (the 1.3.3
  call shape).
- New coverage for `parseDatatableArgs` with non-digit column
  indexes, conflicting keys, and a `None` value followed by a longer
  key.

### Notes
- **Upgrade checklist (from 1.3.3):**
  - `filtersql(payload, cursor={...})`, `filtersql(payload,
    direction=...)`, `filtersql(payload, filters=...)` and the other
    payload fields now raise `TypeError`. Move them into the payload:
    `filtersql({**payload, "cursor": cursor}, dbms="pg")`.
    In 1.3.3 those keys were whitelisted through `**kwargs`; in 1.3.4
    they are not.
  - `filtersql(payload={...})` (payload as keyword) now raises
    `TypeError`. Use the positional form `filtersql({...})`.
  - If your DataTables backend passed `columns[i]` values that are not
    dicts, or an `order[i]` entry with no `column`, the example now
    skips them instead of silently sorting by column 0 or returning
    500. This is a data-quality improvement; if it hides a real
    sorting bug in your frontend, add the missing `column` index
    there.
- **Version history.** The fail-open bug this release fully closes
  was introduced in 1.3.2 and partially fixed in 1.3.3 the next day.
  1.3.4 completes the fix by making `payload` positional-only and
  dropping `**kwargs` entirely. The three releases should be treated
  as a single step: any version ≥ 1.3.4 is the correct target.
- **Not new in 1.3.4, but still a limit to know about:** unknown keys
  *inside the payload* are silently ignored. A misspelled policy key
  (`{"allowed_column": ...}`) is not detected; the correctly spelled
  one is rejected. Policy belongs in named arguments, never in the
  payload. See the README's "The rule" section.

## [1.3.3] - 2026-11-01

### Behavior changes
- Policy arguments of `filtersql()` are keyword-only and unknown keyword
  arguments raise `TypeError`. This is a deliberate fix for a fail-open
  bug, released as a patch because 1.3.2 was published a day earlier.
  Pass `dbms` and the other server settings by name.

### Fixed
- **`filtersql()` no longer ignores a misspelled policy argument.** Extra
  keyword arguments were merged into the payload and dropped, so
  `filtersql(payload, dbms="pg", allowed_column={...})` or `scopes=` ran
  the query with no allowlist / no scope. `**kwargs` now accepts only
  payload fields (`cursor`, `direction`, `filters`, ...); any other name
  raises `TypeError`. The policy arguments (`dbms`, `scope`, `allowed_*`,
  `raw_*`, `placeholder`, `fts_language`) are keyword-only, so `dbms` can
  no longer be passed positionally.
- **Non-string identifiers raise `InvalidIdentifierError`, not `TypeError`.**
  `order=[{"field": ["a"]}]` and, with `allowed_columns` set,
  `group_by=[{...}]` failed on an unhashable lookup. The message for a
  non-string identifier no longer says "cannot be empty".
- **`InvalidIdentifierError` now derives from `ValidationError`**, so
  `except ValidationError` (HTTP 400) covers bad identifiers too.
- **`parseDatatableArgs` no longer raises on client input.** `columns[²][data]`
  (`str.isdigit()` is true for `²`, `int()` fails) and conflicting keys such
  as `a[0][b]` + `a[0][b][c]` raised `ValueError`/`TypeError`. Conflicts are
  skipped (first value wins), unmatched keys are skipped without the stray
  `print()`.

## [1.3.2] - 2026-10-31

### Fixed
- **JSONB keys: backslash rejected on Postgres.** A JSONB key is spliced
  into the SQL text as a quoted literal (`"data"->>'key'`), not bound.
  Doubling the quote is enough when `standard_conforming_strings` is on
  (the default since PostgreSQL 9.1), but on a server with it off a key
  such as `x\' or 1=1 --` closes the literal and the rest is read as SQL.
  Doubling the backslash instead would silently change the key on the
  default setting, so a key containing a backslash is now rejected with
  `InvalidIdentifierError` on every dialect where backslash is not a
  defined escape character. The rejection applies to `allowed_columns`
  entries too: the allowlist constrains what a client can name, not
  whether a key can be rendered safely on the target server. A listed
  path with a backslash is still rejected. `fts_language` follows the
  same rule, but the check runs at construction time
  (`ConfigurationError`) rather than at use. MySQL is unchanged: it
  already doubled backslashes, so no rejection applies there.
- **`%` is doubled for pyformat drivers.** With a `%s` placeholder
  (psycopg2/3, PyMySQL, mysql-connector, and any custom placeholder that
  contains `%`) the driver reads every `%` in the SQL text as a format
  character. A column, alias, source or JSONB key containing `%` (for
  example `meta->>%s`, or a column named `a%b`) made the driver count an
  extra bind slot and fail with an error, turning one payload into a
  request-level failure. `%` is now emitted as `%%` in quoted
  identifiers and spliced literals when the placeholder contains `%`;
  `?`, `:{n}` and other placeholders are untouched. `debug()` shows the
  text with `%` restored. `raw` expressions and `raw_source` are the
  caller's SQL and are not rewritten: with a pyformat driver they must
  use `%%` for a literal percent sign.
- **Unknown operators get an accurate error.** An operator that does not
  exist for the dialect (`not_in`, `In`) was reported as "expects a
  single scalar value" whenever its value was a list or a dict, because
  the value was validated before the operator. The operator is now
  checked first and the error names the real problem:
  `Operator 'not_in' not valid for sqlite. Valid: [...]`. Operator names
  remain exact and case-sensitive. The FTS-on-an-unsupported-dialect
  check moved with it, so `fts` / `fts_query` fail with the same message
  as before.
- **`having()` validates its input.** Called directly, it raises
  `ValidationError` for a `filters` that is not a list, as `where()`
  does, and returns `("", [])` for `None` or an empty list.

### Documentation
- README rewritten around the server-side policy (section **The rule**):
  what filtersql guarantees, what it leaves to the caller
  (authorization, resource limits, raw SQL), and a deployment
  checklist. It also warns against `filtersql(**request.json)`, which
  turns the payload keys into named arguments and bypasses the
  server-side flag check.
- New example, `examples/langchain/`: a LangChain agent whose single tool
  takes filters (never SQL), with the allowlist and scope enforced
  server-side and rejections returned to the model as text.
- README and SPECS: `having()` on its own does not add `scope`
  (`select()` and `where()` do); `where()` numbers from `:1` on
  numbered placeholders; a custom placeholder without `{n}` is repeated
  as-is (`'$'` gives `$`, not `$1`; use `'${n}'`).

### Tests
- New coverage for backslash and NUL in JSONB keys and `fts_language`
  (Postgres, MySQL, SQLite), and for `%` in column names, aliases,
  sources and JSONB keys under `%s`, `?`, `:{n}` and custom placeholders,
  including a render through Python `%` formatting to mimic a pyformat
  driver.
- New coverage for the operator message: unknown operator with a scalar,
  list, dict and `None` value, in `where()` and `having()`.

### Notes
- Upgrade checklist:
  - If you use Postgres JSONB paths and a key contains a backslash,
    it is now rejected; list the path in `allowed_columns` if it is a
    fixed one, or rename the key.
  - If you use a `%s` driver and build `raw` expressions that contain a
    literal `%`, write it as `%%`.
- No other behaviour changes for well-formed payloads.

## [1.3.1] - 2026-10-24

### Added
- **NOT groups**: `{"not": <filter-or-list>}` is a new group key alongside
  `or` and `and`. A single dict is negated directly; a list is joined with
  `AND` and negated as a whole. A group dict that mixes keys (`{"or":
  [...], "field": "x"}`, `{"and": [...], "or": [...]}`) now raises
  `ValidationError` — previously the second key was silently ignored.
- **Oracle numbered binds**: Oracle's default placeholder is now `:{n}`
  (e.g. `:1`, `:2`, …) so a single statement can bind values positionally.
  Numbering is continuous across a compound statement: `update()` numbers
  SET values before WHERE values; `select()` numbers WHERE values before
  HAVING values. A custom `placeholder` may contain `{n}` at most once.
- **`returning` on SQLite and DuckDB**: `insert(returning=...)` now works
  on `sqlite` and `duckdb` in addition to `pg`. Still rejected on `mysql`
  and `oracle`.
- **`debug()` respects string literals**: placeholder substitution now
  skips text inside `'…'`, `"…"`, and `` `…` `` (with correct `''`
  doubling), so a string value that happens to contain the placeholder
  character (or a numbered bind like `:1`) is not confused with a real
  bind slot.

### Fixed
- **Oracle `:{n}` bind numbering is thread-safe.** `_bind_n` was an
  instance attribute, so a `Datasource` shared across threads (the
  module-level pattern the README recommends for web servers) produced
  corrupted bind numbers under concurrency: one thread's
  `_begin_binds()` reset the counter while another was still
  incrementing it, producing sequences like `:2, :3, …, :7` instead of
  `:1, :2, …, :6`. Moved to `threading.local`, reset by
  `_begin_binds()` at the top of every build. No API change.
- **`Datasource` remains picklable.** Adding `threading.local` for the
  bind counter would have broken `pickle.dumps(ds)` and
  `copy.deepcopy(ds)` with `TypeError: cannot pickle '_thread._local'
  object`. Implemented `__getstate__` / `__setstate__` to drop and
  recreate the thread-local storage on (de)serialization. Applies to
  every dialect, not just Oracle.
- **`_build_limit()` rejects `bool`**: `limit={'length': True}` used to
  be coerced to `1` by `int()`; `limit={'start': False}` to `0`. Both
  now raise `ValidationError`.
- **`_quote()` rejects malformed dotted identifiers**: `users..name`,
  `.users`, `users.`. Previously the empty segment was silently dropped
  and the identifier resolved to a plausible-looking but different
  string. (`a.b.c` was already rejected; unchanged.)
- **Column `alias` is validated as a bare identifier** via
  `_quote_write_target()`. An alias containing a dot (`table.alias`) or
  a JSONB operator (`data->>key`) is now rejected with
  `InvalidIdentifierError` instead of being quoted verbatim.
- **`Datasource` without `source` raises `ConfigurationError`** from
  `_resolve_source()` with a clear message. Previously surfaced as
  `InvalidIdentifierError` from `_quote`, whose wording ("cannot be
  empty") was easy to confuse with a field-name problem.
- **Filter value normalization lives in one place.**
  `_build_condition_sql` and `_build_condition` used to duplicate the
  rules for `in`/`notin`/`between`/`null` — the structural reason
  behind the 1.2.4 empty-list mismatch, where the two halves disagreed
  about whether a falsy value was "empty". Both now go through a single
  `_normalize_filter_value()`, which returns the value shape (`none` /
  `scalar` / `list` / `empty` / `between`) plus the values to bind.
  `_build_condition()` only needs the shape to decide how many
  placeholders to emit; it no longer reasons about operators.
  `between` still requires exactly two values (the check moved from
  `_build_condition` to `_normalize_filter_value`, behaviour
  unchanged). JSONB detection inside `_build_condition` now goes
  through `_parse_jsonb_path()` instead of `col.split('->>')`.
  `value_type` is stripped before validation, so `' numeric '` is
  accepted alongside `'numeric'`.
- **`direction` is validated even without a cursor.** `where()` gated
  the enum check on `cursor` being present, so `direction="sideways"`
  (or any other invalid value) with no cursor was silently a no-op on
  `ORDER BY`. A `direction` without a cursor is meaningful — it
  inverts the sort order for `prev` — so an invalid one must be
  rejected regardless of whether a cursor is provided. The check now
  runs unconditionally on `active_direction is not None`, before the
  keyset-pagination block.
- **`in` / `notin` / `between` reject non-scalar elements.** A payload
  like `{"field": "id", "operator": "in", "value": [{}]}` was compiled
  into `"id" in (?)` with `[{}]` bound. Parameterization prevents SQL
  injection, but the driver then fails with an opaque binding error
  (`can't adapt type 'dict'` on psycopg2, `InterfaceError` on sqlite3,
  `TypeError` on asyncpg). Nested lists, tuples, dicts, sets and
  frozensets inside `in`/`notin`/`between`, and a dict, set or
  frozenset as the value of `in`/`notin`, now raise `ValidationError`
  before any SQL is generated. The same rule applies symmetrically to
  scalar operators (`=`, `contains`, `regexp`, `fts`, …): container
  values are rejected at build time. Valid scalar values (`str`, `int`,
  `float`, `bool`, `bytes`, `date`, `Decimal`, `UUID`) are unchanged.
- **`cursor` values must be scalars.** `None`, lists, tuples, dicts and
  sets as a cursor value now raise `ValidationError`. SQL
  three-valued logic makes `col > NULL` never match, so a `None`
  cursor value used to build a valid query that silently returned
  zero rows. Use a `null`/`notnull` filter to test for NULL.
- **`limit.start` / `limit.length` reject non-integral numbers.** A
  value such as `{"length": 2.9}` was silently truncated to `2` by the
  `int(raw_length)` coercion in `_build_limit()`. Booleans were already
  rejected (since a prior fix); this closes the remaining silent
  truncation. Non-integral `float`, `Decimal`, and `Fraction` now raise
  `ValidationError` with the offending value in the message.
  Integer-valued numerics (`3.0`, `Decimal('3')`, `Fraction(3, 1)`) are
  accepted as their int equivalent, and strings that `int()` parses
  (`"10"`) continue to work — both are real use cases (computed limits,
  `request.args.get`). The validation lives in a new helper,
  `_coerce_limit_int`, applied symmetrically to `start` and `length`.
- **`OverflowError` caught in `_coerce_limit_int`.** `int(float('inf'))`
  and `int(Decimal('Infinity'))` raise `OverflowError`, not `ValueError`,
  and used to escape the try/except. Now caught with the same
  `ValidationError` message. `Decimal('NaN')` (`decimal.InvalidOperation`,
  an `ArithmeticError`) is caught the same way.
- **`limit={}` no longer disables the LIMIT clause.** A falsy-dict check
  in `select()` (`if active_limit:`) treated `{}` like "no limit",
  emitting no LIMIT and returning every row. Only `None` means "no
  limit"; `{}` now applies the built-in defaults (`start=0`,
  `length=DEFAULT_PAGE_LENGTH`), same as an explicit `limit={}` in a
  frontend payload.
- **`order` rejects duplicate fields.** `order=[{"field": "id"},
  {"field": "id"}]` used to compile into `ORDER BY "id" asc, "id"
  desc`, where the second key was inert. Worse, in keyset pagination
  the duplicate would produce two bind entries for the same column,
  because `_build_where` builds `cursor_items` from the raw `order`
  list, not from the deduped `order_map`. Both are now rejected with
  `ValidationError` at `_validate_order` time.
- **`columns=0` / `columns=False` / `columns=""` rejected.** The
  expression `columns = columns or []` silently converted any falsy
  non-`None` value to an empty list, which then meant `SELECT *`. Only
  `None` is treated as "no columns". (`filters`, `group_by`, `having`,
  `order` already used `is not None` first; no change there.)

### Tests
- New coverage for `not` groups (single dict, list form, nested with
  `or`/`not`/`and`, invalid type, hybrid rejection, allowlist
  enforcement inside `not`, raw filters inside `not`).
- New coverage for Oracle numbered binds across `select` and `update`,
  including a `debug()` case with a string value that contains literal
  `:1` and `:2` markers, and a concurrency test that builds the same
  query from multiple threads and asserts a single well-formed SQL.
- New coverage for `pickle`/`copy` round-trip of a configured
  `Datasource`, including an Oracle instance with `_numbered=True`.
- New coverage for `limit` bool and non-integral rejection, malformed
  dotted identifiers, alias validation, `returning` on
  `sqlite`/`duckdb`, and `Datasource` without `source`.
- New coverage for duplicate `order` fields, `direction` validation
  without a cursor, non-scalar and `None` cursor values, non-scalar
  elements in `in`/`notin`/`between`, non-integral and non-finite
  `limit` values, `limit={}`, and falsy non-`None` `columns`.

### Notes
- No breaking changes for well-formed payloads. Two behaviour changes
  affect callers, both tighten validation of previously-accepted
  inputs:
  - `dbms='oracle'` callers who did not set a custom `placeholder`
    now see `:1`, `:2`, … instead of `?`. Callers who set
    `placeholder='?'` explicitly are unaffected. Same driver, same
    values; only the marker syntax changes.
  - Payloads that pass `None` as a `cursor` value, pass the same field
    twice in `order`, or pass container values where a scalar is
    expected now raise `ValidationError` instead of being silently
    accepted or crash at the driver.
- `allowed_columns` / `allowed_sources` (introduced in 1.3.0) now
  recurse into `not` groups, same as `or` / `and`.
- The `Datasource` remains stateless across queries. The only mutable
  state is the per-thread bind counter used by Oracle's `:{n}`
  placeholder; it lives in `threading.local` and is reset at the start
  of every build.
- Upgrade checklist:
  - If you use Oracle, make sure nothing assumes `?` placeholders.
  - Check that no code passes `None`, lists or dicts as `cursor`
    values, or the same field twice in `order`. Both used to be
    accepted and now raise `ValidationError`.
  - If you call `pickle.dumps(ds)` or `copy.deepcopy(ds)`, verify the
    result still round-trips; the `_local` attribute is dropped from
    the pickled form and recreated on unpickling.

## [1.3.0] - 2026-10-12

### Added
- **`allowed_columns` and `allowed_sources`**: server-side, exact-match
  allowlists. With `allowed_columns` set, every column a client can name -
  `columns`, `filters`/`having` (nested groups included), `order`,
  `group_by`, `cursor`, `returning`, and the keys of `values` and `id` - must
  be listed verbatim, or `ValidationError` is raised. Nothing is normalized:
  case, whitespace, qualification and Unicode look-alikes are all different
  strings. While active, `SELECT *` and `raw` columns/filters are refused.
  `scope` columns are injected after the check and do not need to be listed,
  so a client that may not name `tenant_id` can neither filter on nor set it.
  `allowed_sources` is the same check on `source`, for every action. `None`
  (the default) keeps the previous behaviour; an empty collection allows
  nothing. Both are rejected from the `filtersql()` payload like the other
  server-side parameters.

### Removed (breaking)
- **The `reverse_in` operator.** It took several column names packed into one
  comma-separated `field` string, which cannot be checked against an
  exact-match allowlist, and it was the injection surface of the 1.2.1 CVE.
  Using it now raises `ValidationError: Operator 'reverse_in' not valid`. If
  you need "value is in one of these columns", build it as an `or` group of
  `=` filters, one per column.

### Changed (breaking)
- **Filters reject `None`.** `col = NULL` is never true in SQL, so
  `{"operator": "=", "value": null}` used to build a query that silently
  matched nothing. Every operator except `null`/`notnull` now raises
  `ValidationError` for a `None` or missing `value`, and for a `None` element
  inside the array of `in`, `notin` or `between` (`IN (NULL)` does not match
  NULL rows either). Writing NULL is unchanged: `insert()`/`update()` still
  accept `None` in `values`.

- **Wildcard patterns are now bound as part of the value.** Operators
  `contains`/`starts_with`/`ends_with` and their `i*`/`not_*` variants
  used to build the pattern in the SQL text (`col like '%' || %s || '%'`),
  which required per-dialect workarounds (`chr(37)` on Pg, `char(37)` on
  MySQL, `'%'` on SQLite/Oracle) and broke pymysql/mysqlclient, which
  interpret literal `%` in the SQL as a format specifier. The wildcard
  markers are now wrapped around the bound value: the SQL is plain
  `col like %s`, and the driver binds `'%foo%'`. There is no `%` (or `*`)
  anywhere in the generated SQL for these operators anymore.

  **Impact on callers:** the `values` list returned by `select()` /
  `where()` for these operators is different. `{'operator': 'icontains',
  'value': 'Smith'}` now returns `['%Smith%']`, not `['Smith']`. Anything
  that re-reads, logs, or replays the `values` list should be updated.
  The executed result set is identical.

### Tests
- New `TestAllowlists` and `TestNoneRejectedInFilters`. The allowlist suite
  was mutation-checked: removing any one non-redundant check from `sql.py`
  makes at least one test fail.
- `test_reverse_in*` now assert that the operator is rejected;
  `test_debug_replaces_none_with_null` builds its `None` through `insert()`.

### Notes
- Upgrade checklist:
  - Search your payload builders for `reverse_in` and for `value: None`
    on non-null operators.
  - Check that nothing downstream assumes `values == input` for
    `contains` / `starts_with` / `ends_with` (and their `i*` / `not_*`
    variants) — the bound value now includes the `%` markers.
  
## [1.2.8] - 2026-10-02

### Changed
- **`_quote()` now rejects leading/trailing whitespace instead of silently
  stripping it** - this applies to `select()`'s `columns`/`filters`/`order`/
  `group_by`, not just the write-target identifiers already covered by
  `_validate_bare_identifier` since 1.2.7. A field such as `'  status '`
  previously resolved silently to `"status"`; it now raises
  `InvalidIdentifierError`. Whitespace *around* a `.` schema separator or
  a `->`/`->>` JSONB operator is still cosmetic and trimmed (e.g.
  `'m . first_name'` still works) - only leading/trailing whitespace on
  the identifier as a whole is rejected. This is a breaking change for
  any caller relying on the old silent-strip behavior, most likely
  payloads assembled from loosely-validated frontend input.
- Centralized Pg JSONB path parsing into a single `_parse_jsonb_path`
  helper, used by both `_quote()` and `_build_condition` (previously
  duplicated, with separate, slightly different splitting logic in each).
  As a side effect, a field whose key portion itself contains a literal
  `->`/`->>` substring (e.g. `attrs->>'a->>b'`) no longer has the part
  after the first occurrence silently dropped - the old code's
  `col.split('->>')` discarded everything past index 1. The new code
  preserves all of it, reinterpreted as chained JSONB extractions. Note
  that this remains an inherent ambiguity of the `field` string syntax:
  there is still no way to express a literal `->>` as part of a JSONB
  key name. Not security-relevant (values stay correctly escaped either
  way) - this is a correctness/data-loss fix, not a vulnerability fix.

### Security
- `MAX_IN_LIST` (1000): `in`/`notin` now reject value lists larger than
  this, raising `ValidationError` instead of building an arbitrarily
  large `IN (...)` clause.
- `MAX_LIMIT_LENGTH` (10,000): `limit.length` above this now raises
  `ValidationError`.
- `MAX_FILTER_DEPTH` (32): nested `and`/`or` filter groups deeper than
  this now raise `ValidationError` instead of recursing unbounded.

### Added
- `filtersql()` now requires `dbms` explicitly and raises
  `ConfigurationError` if it's missing. Previously a missing `dbms`
  silently defaulted to `'Pg'`, which could generate Postgres-specific
  SQL (e.g. `chr(37)`-based wildcard escaping) against a different
  target database without any warning. This is a breaking change for
  any caller relying on the implicit `'Pg'` default.

### Fixed
- Updated two pre-existing tests (`test_schema_field_in_insert`,
  `test_schema_field_in_update_id`) that asserted on generated SQL
  which, on inspection, was never actually valid on any dialect -
  `insert into "t" ("m"."first_name") ...` and
  `... where "m"."id" = ?` both fail at execution (verified against
  real SQLite and via sqlglot for Postgres), since neither insert() nor
  update() ever declares the alias `m` for the target table. Both now
  correctly assert `InvalidIdentifierError`, consistent with the
  write-target qualification restriction added in 1.2.7.

### Notes
- Upgrade recommended for anyone passing filter/column fields sourced
  from loosely-validated input (frontends, LLM output) where accidental
  leading/trailing whitespace was previously tolerated silently.

## [1.2.7] - 2026-09-24

### Security
- **Scope bypass via identifier normalization.**
  `insert()` and `update()` accepted column keys such as `"tenant_id "`
  (trailing whitespace) or `"users.tenant_id"` (qualified) that
  `_quote()` normalizes to the same physical column as a
  `scope`-enforced key, but that the collision check - which compared
  raw strings - did not recognize. On MySQL, `SET users.tenant_id = ...`
  is accepted and silently updated the scope column; on SQLite, trailing
  whitespace was stripped by `_quote()` and the same effect occurred.
  Both allowed a client to overwrite the column that determines its own
  tenant.

  Write-target keys now reject the leading/trailing whitespace,
  qualification, quoting, and JSONB-path syntaxes that were being
  normalized away, and the scope-collision check compares keys by
  Unicode NFC + casefold on both sides. This closes the bypass by
  construction: rather than trying to detect every dialect-specific
  spelling of "the same column", the spellings that would require
  detection are rejected, and the remaining comparison has no
  normalization gap.

### Added
- Write-target keys (`values` in `insert`/`update`, `id` in
  `update`/`delete`) now accept the full set of characters that are
  legal in a quoted SQL identifier: spaces between characters
  (`"qta totale"`), non-ASCII letters (`"quantità"`, `"città"`), and
  symbols that are not structurally significant (`"n° fattura"`).
  Previously these were rejected by an overly strict `\w+` check.

### Fixed
- `where()` now validates its `order` argument the same way `select()`
  does. Previously a malformed `order` passed directly to `where()`
  raised `TypeError`/`KeyError` from inside `_build_where` instead of
  a `ValidationError`.
- `_build_limit()` now rejects `length <= 0`, aligning with the
  `"minimum": 1` declared in the SPECS JSON Schema. Previously `length=0`
  produced `LIMIT 0, 0`.
- `filtersql()` now validates that `payload` is a dict and that `action`
  is a string before calling `.lower()`. Previously `filtersql(payload=[1,2,3])`
  raised `AttributeError`, and `filtersql({"action": 1})` raised
  `AttributeError` on the `.lower()` call.
- `Datasource.__init__()` now validates that `scope` is a dict and that
  each key is a bare identifier. Previously a malformed scope key
  (e.g. `"tenant_id "`) was accepted at construction and failed later
  at the first query.

### Breaking Changes
- Write-target keys must be valid Unicode identifiers in NFC form.
  Leading or trailing whitespace, qualified names (`users.id`),
  quoted names, backslashes, and JSONB paths (`data->>x`) are
  rejected with `InvalidIdentifierError`. `id` no longer accepts
  JSONB paths; use `filters` in `select()` for non-key filtering.

### Notes
- No other behavior changed. The `scope` feature continues to work as
  before for plain identifiers.
- Upgrade recommended for all multi-tenant deployments. If you use
  `scope`, this release closes a path that let a client reassign its
  own records to another tenant.

## [1.2.6] - 2026-09-20

### Security
- **Scope bypass in `insert()`, `update()`, and `delete()`.**
  A client could pass a scoped field name (e.g. `tenant_id`) inside
  `values` (for insert/update) or `id` (for delete) and bypass the
  server-side tenant boundary. In `update()`, this allowed moving a
  record out of its own scope. All three methods now raise
  `ValidationError` when a scoped field collides with user input.

### Fixed
- `_safe_sql_literal()` now rejects null bytes instead of letting the
  driver crash with an opaque error.
- `_build_filter_group()` skips empty `{'or': []}` / `{'and': []}`
  groups — including nested groups whose children are all empty —
  instead of emitting an invalid `()` clause.
- `delete()` validates that `id` is a dict (was `AttributeError`).
- `where()` validates that `filters` is a list.
- `select()` validates that `order` items are dicts with a `field` key,
  and that `limit` is a dict.
- `_build_limit()` handles `None`, non-integer, and negative values.
- `_invert_order()` and `_cursor_operator()` now accept `'ASC'`/`'DESC'`.
- `filtersql()` blacklist extended: `fts_language` is now rejected when
  supplied via the payload, alongside `dbms`, `placeholder`, `scope`,
  and `allow_raw_*`. All server-side configuration follows the same rule
  - kwarg only, never payload.

### Notes
- No breaking changes to documented behavior.
- Upgrade recommended for all multi-tenant deployments and for anyone
  using `filtersql()` with untrusted input.

## [1.2.5] - 2026-09-19

### Fixed
- **`debug()` substituted values that contain the placeholder character.**
  With `placeholder='?'`, a value such as `"what?"` would cause the next
  iteration of the substitution loop to replace the `?` *inside the
  already-formatted value* instead of the next real placeholder. `debug()`
  now splits the query on the placeholder once, recomposes with the
  formatted values, and returns the query unchanged if the placeholder
  count doesn't match `len(values)`.
- **`select()` had a dead validation branch for non-list `filters`.**
  `filters = list(filters or [])` always produced a list, so the
  subsequent `isinstance(filters, list)` check could never fail; a dict
  passed as `filters` would be silently converted to its keys and fail
  later with an opaque error. The type check now runs *before* the
  conversion.
- **`filtersql()` blacklist now also covers `placeholder`, `dbms`, and
  `scope`.** The 1.2.3 release closed the payload-based escalation for
  `raw_source` / `allow_raw_source` / `allow_raw_fields`, but these three
  server-side parameters could still be set from an untrusted payload. A
  payload such as `{"placeholder": "? or 1=1"}` could turn a parameterized
  query into a non-parameterized one. All six keys are now rejected with a
  clear `ValidationError` before they can reach the `Datasource`.

### Documentation
- Aligned `SPECS.md` with the implementation:
  - `value_type` enum now matches `_PG_ALLOWED_CAST_TYPES` (added `real`,
    `double precision`, `time`; removed `text`, which was a no-op cast).
  - `direction` without `cursor` is now documented as legal (it only
    inverts `ORDER BY`); the previous "Invariant Rules" contradicted the
    implementation.
  - `raw` is now present in the `filterElement` schema.
  - New §2.6 documents the server-side configuration surface (`dbms`,
    `placeholder`, `scope`, `fts_language`, `allow_raw_fields`,
    `allow_raw_source`/`raw_source`) and states that none of it may be
    supplied via the payload.
- `README.md`: fixed the `allow_raw_fields` typo, removed a duplicated
  "Lightweight" bullet, corrected the multi-column cursor example (the
  `order` list must contain the cursor fields), replaced the misleading
  `placeholder=':val'` example with a real one, and aligned the Pydantic
  and Gemini schemas to scalar-only operators (matching the caveat already
  present for the Gemini example).

### Notes
- No breaking changes to documented behavior. All three code fixes tighten
  validation or correct output for inputs that previously produced
  misleading results (debug output) or crashed with a driver-level error
  (placeholder injection via payload).
- Upgrade recommended for anyone using the `filtersql()` convenience
  function with input that isn't fully server-controlled.

## [1.2.4] - 2026-08-09

### Added
- `dbms` is now case-insensitive: `'pg'`, `'PG'`, `'Pg'` (and equivalents
  for `SQLite`, `mysql`, `DuckDB`, `Oracle`) all resolve to the same
  canonical dialect. Only casing is normalized - unrecognized names or
  aliases (e.g. `'postgres'`) still raise `ConfigurationError` exactly as
  before, listing the valid canonical names. Internal `DBMS_MAP` keys and
  every `self.dbms == 'Pg'`-style comparison in the codebase are
  unchanged; normalization happens once, in the constructor.

### Fixed
- **MySQL: invalid `ESCAPE` clause syntax on wildcard operators.** Any
  `contains`/`starts_with`/`ends_with` (and their `not_`/`i`/`not_i`
  variants) on `dbms='mysql'` generated `escape '\'` - a single backslash,
  which MySQL's default string-literal escaping rules treat as an escaped
  quote, leaving the literal unterminated and the query unparsable.
  `_safe_sql_literal` is now dialect-aware and doubles embedded backslashes
  for MySQL (Pg/SQLite/DuckDB use standard-conforming strings and are
  unaffected); `_wildcard_escape_clause` routes through it instead of
  interpolating the raw escape character.
- **Scalar operators (`=`, `!=`, `>`, `contains`, `regexp`, `fts`, etc.)
  silently accepted list/tuple/dict values.** A filter such as
  `{'operator': '=', 'value': []}` produced a syntactically valid query
  with a list bound as a scalar parameter, which then failed at the driver
  with an opaque binding error instead of a clear `ValidationError` at
  build time. These operators now reject non-scalar values immediately.
- **`in`/`notin` with a falsy scalar value (`''`, `0`, `False`) produced a
  placeholder/value-count mismatch.** The WHERE-clause builder decided
  "empty" by checking truthiness of the raw value (`not ''` → treated as
  empty, 0 placeholders), while the values-list builder checked the
  already-listified value (`['']` → not empty, 1 value) - the two
  disagreed, producing `Incorrect number of bindings supplied` at
  execution time. Both now normalize to a list before deciding emptiness,
  so they always agree.
- **`_quote()` silently produced an empty identifier for input consisting
  only of dots** (e.g. `field: '.'`), splicing nothing into the SQL text
  instead of raising. Now raises `InvalidIdentifierError`.
- Added regression tests for all of the above (property-based, via
  `hypothesis`, plus real-execution tests against SQLite and AST validation
  against all 5 supported dialects via `sqlglot`).

### Notes
- No breaking changes to documented behavior - all four fixes tighten
  validation or correct dialect-specific SQL generation for inputs that
  either previously produced wrong/invalid SQL or crashed with a
  driver-level error. Any code relying on those specific broken behaviors
  (e.g. catching `sqlite3.ProgrammingError` from a filtersql-built query)
  should now expect a `ValidationError`/`InvalidIdentifierError` instead.
- Upgrade recommended for all MySQL users, and for anyone accepting
  filter payloads from untrusted or loosely-validated sources (frontends,
  LLM output).

## [1.2.3] - 2026-07-28
### Security
- `raw_source` and `raw` (on columns/filters) now require explicit opt-in.
  Previously, setting `raw_source=True` or `raw=True` worked unconditionally,
  bypassing all quoting/escaping. This is now gated behind two new
  `Datasource` constructor flags, `allow_raw_source` and `allow_raw_fields`
  (both default `False`) - the feature must be explicitly enabled server-side,
  so it can't be turned on accidentally or via client-controlled input.
  This is a breaking change: existing code using `raw_source=True` or
  `raw=True` must now also pass `allow_raw_source=True` / `allow_raw_fields=True`.
- Closed a related gap in the `filtersql()` convenience function: `raw_source`,
  `allow_raw_source`, and `allow_raw_fields` can no longer be set via the
  JSON payload itself - only as server-side keyword arguments. Previously
  `raw_source` could be flipped on by an untrusted payload.
- `debug()` is now disabled unless the `FILTERSQL_DEBUG=1` environment
  variable is set, to prevent accidental use in production. This is also
  a breaking change for any code calling `debug()` without that env var set.
- Upgrade recommended for all users of 1.2.x.

### Fixed
- Keyset pagination (`cursor`) now respects each column's own sort direction.
  Previously the `next`/`prev` comparison operator was applied uniformly to
  every cursor column regardless of its `asc`/`desc` setting in `order`,
  silently producing wrong results (missing/duplicate rows, no error) for
  any multi-column sort mixing directions.
- Fixed a related bug where an `order` passed directly to `select()` (to
  override the `Datasource`'s constructor-time order) was ignored by the
  cursor logic, causing the generated `WHERE` and `ORDER BY` clauses to
  disagree.
- Fixed a bug where using `cursor`/`direction` with no `order` configured
  anywhere could silently drop the cursor condition, returning an
  unfiltered query instead of the paginated slice.
- Added regression tests for all of the above.
- Empty List Handling (`in` / `notin`): Passing an empty array (`value: []`) now compiles safely to `1 = 0` (for `in`) or `1 = 1` (for `notin`) instead of generating syntactically invalid SQL (`IN ()`).
- Quote Stripping in `_safe_sql_literal`: Removed `.strip("\"'")` so JSON keys or literals starting/ending with literal quotes are not unintentionally modified during string escaping.

### Added
- **JSONB `value_type` Whitelist & Validation**: Expanded Postgres JSONB cast support to include `integer`, `bigint`, `real`, `double precision`, `timestamp`, `timestamptz`, `time`, `boolean`, and `uuid` alongside `numeric` and `date`. Passing an unrecognized `value_type` now raises a clear `ValidationError`.

### Documentation
- Updated `README.md` and `SPECS.md` to document the empty list (`1 = 0` / `1 = 1`) evaluation semantics.
- Updated `SPECS.md` JSON Schema with the expanded `value_type` enum.
- Documented `raw_source` / `allow_raw_source` in the README (previously
  undocumented), including a safe/unsafe usage example.
- Updated the `raw=True` column/`having` examples to include the required
  `allow_raw_fields=True` flag.
- Noted the `FILTERSQL_DEBUG=1` requirement for `debug()`.

## [1.2.2] - 2026-07-27
### Security
- Fixed a SQL injection vulnerability affecting the `fts_language`
  constructor parameter. A value containing a single quote could break out
  of the `websearch_to_tsquery(...)` string literal and inject arbitrary SQL.
- Affected: any application passing an `fts_language` value that isn't a
  fixed, developer-controlled string (e.g. derived from a user-facing
  locale/language selector) when using the `fts`/`fts_query` operators on
  Postgres.
- Not affected: applications that hardcode `fts_language`, don't use
  full-text search, or use a non-Postgres dialect.
- Upgrade recommended for all users of 1.2.x.

## [1.2.1] - 2026-07-27
### Security
- Fixed a SQL injection vulnerability affecting Postgres JSONB (`->>`) filter
  fields. A `field` value containing a single quote could break out of the
  generated string literal and inject arbitrary SQL into the WHERE clause.
  Also affected the `reverse_in` operator.
- Affected: any application using `filtersql` with Postgres and
  passing filter `field` values that aren't fully controlled by the developer
  (e.g. exposed via a REST API or generated from LLM output), where those
  filters target JSONB paths (`col->>key`).
- Not affected: filters that don't use JSONB paths, or any non-Postgres
  dialect (MySQL, SQLite, etc.).
- Upgrade recommended for all users of 1.2.

## [1.2] - 2026-07-26

### Security
- Moved `\x00` check to the start of `_quote()` to block JSONB bypasses.
- Fixed SQL injection risk when passing pre-quoted identifiers.

### Breaking Changes
- Removed default `icontains`. Filters now require an explicit `operator` key (raises `ValidationError`).

### Fixed
- `raw=True` now works in `having` clauses (bypasses quoting and JSONB parsing).
- `filtersql()` now reads `dbms`, `placeholder`, `raw_source`, and `scope` directly from the JSON payload.

### Added
- Auto-escapes `%`, `_`, `*`, `?`, and `[` in pattern searches (`contains`, `starts_with`, etc.).
- Added GitHub Actions workflow running `pytest` across Python 3.9–3.12.

## [1.1]
### Added
- DuckDB support in `DBMS_MAP`
- `group_by` and `having` parameters in `select()`
- DuckDB + Pandas example
- New operators support

### Fixed
- Operator validation and definitions
- `mysql` default placeholder updated to `%s`

## [1.0]
### Added
- Initial stable release
- Multi-DBMS support (PostgreSQL, SQLite, MySQL, Oracle)
- Cursor-based pagination (`cursor` + `direction`)
- Full-text search (PostgreSQL, MySQL)
- JSONB support with `value_type`
- Raw expressions with `raw=True`
- Column aliases with `alias`/`as`
- `scope` for multi-tenant filters
- `debug()` method for development
- `cursor` parameter in `select()`
- `columns` support as plain strings
- Security comments in `sql.py`
- `specs.md` with formal JSON specification

### Fixed
- Oracle pagination now uses `OFFSET FETCH`
- PostgreSQL pattern matching uses `chr(37)` for safety
- `raw=True` with `alias` now works correctly

### Security
- Parameterized queries by default
- Secure identifier quoting with escaping
- `raw_source` warning documented

### Changed
- Updated `README.md` with examples and documentation