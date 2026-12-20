# schemas.py
#
# One entry per table. The key is the name used in the URL (/api/<source>/...,
# /edit/<source>). `fields` is what the browser is told; the rest stays on the
# server.
#
#   label         page title (public)
#   pk            primary key column (public). Readable, never writable.
#   actions       which endpoints exist, and which buttons the form shows (public)
#   fields        columns: field, label, type, readonly, required, options, lookup (public)
#   scope_column  server only. The column the gateway ANDs with the tenant id.
#                 Default 'tenant_id'. Write None for a table with no tenant
#                 (a lookup table such as countries): it must be explicit.
#                 It must NOT be listed in `fields`: a client can neither
#                 read, filter nor write it.

DEFAULT_SCOPE_COLUMN = 'tenant_id'

VALID_ACTIONS = ('select', 'insert', 'update', 'delete')

# `type` becomes <input type="..."> in the form, except select and textarea.
VALID_TYPES = ('text', 'textarea', 'number', 'select', 'date', 'email', 'url', 'tel',
               'time', 'datetime-local')

SCHEMAS = {
    'users': {
        'label': 'Users',
        'pk': 'id',
        'actions': ['select', 'insert', 'update', 'delete'],
        'fields': [
            {'field': 'id',         'label': 'User ID',    'type': 'text',   'readonly': True},
            {'field': 'first_name', 'label': 'First Name', 'type': 'text',   'required': True},
            {'field': 'last_name',  'label': 'Last Name',  'type': 'text',   'required': True},
            {'field': 'email',      'label': 'Email',      'type': 'text'},
            {'field': 'age',        'label': 'Age',        'type': 'number'},
            {'field': 'status',     'label': 'Status',     'type': 'select', 'options': ['active', 'inactive', 'pending']},
            {'field': 'role',       'label': 'Role',       'type': 'select', 'options': ['admin', 'editor', 'user', 'viewer'], 'readonly': True},
        ],
    },

    'contracts': {
        'label': 'Contracts',
        'pk': 'id',
        'actions': ['select', 'insert', 'update'],
        'fields': [
            {'field': 'id',              'label': 'ID',     'type': 'text',   'readonly': True},
            {'field': 'contract_number', 'label': 'Number', 'type': 'text',   'required': True},
            {'field': 'amount',          'label': 'Amount', 'type': 'number'},
            {'field': 'status',          'label': 'Status', 'type': 'select', 'options': ['draft', 'active', 'closed']},
        ],
    },
}


def validate_schemas(schemas):
    """Fails at import with a message that names the schema, instead of a 400
    or a silent empty page on the first request. Raises ValueError."""
    for source, s in schemas.items():
        def bad(msg):
            raise ValueError(f"schemas.py: '{source}': {msg}")

        if not isinstance(s, dict):
            bad('must be a dict')
        for key in ('pk', 'actions', 'fields'):
            if key not in s:
                bad(f"missing '{key}'")

        actions = s['actions']
        if not isinstance(actions, (list, tuple)) or not actions:
            bad("'actions' must be a non-empty list")
        unknown = [a for a in actions if a not in VALID_ACTIONS]
        if unknown:
            bad(f"unknown action(s) {unknown}; valid: {list(VALID_ACTIONS)}")
        if 'select' not in actions:
            bad("'actions' must include 'select': the form reads records through it")

        fields = s['fields']
        if not isinstance(fields, (list, tuple)) or not fields:
            bad("'fields' must be a non-empty list")
        names = []
        for f in fields:
            if not isinstance(f, dict) or not isinstance(f.get('field'), str) or not f['field']:
                bad(f"every field needs a 'field' name: {f!r}")
            name = f['field']
            names.append(name)
            if f.get('type', 'text') not in VALID_TYPES:
                bad(f"field '{name}': unknown type {f.get('type')!r}; valid: {list(VALID_TYPES)}")
            if f.get('type') == 'select' and not (f.get('options') or f.get('lookup')):
                bad(f"field '{name}': a select needs 'options' or 'lookup'")
        if len(set(names)) != len(names):
            bad('duplicate field names')
        if s['pk'] not in names:
            bad(f"pk '{s['pk']}' is not one of the fields")

        scope = s.get('scope_column', DEFAULT_SCOPE_COLUMN)
        if scope is not None and not (isinstance(scope, str) and scope):
            bad("'scope_column' must be a column name or None")
        if scope in names:
            bad(f"scope_column '{scope}' must not be listed in 'fields'")


# What a browser may see of a schema. Anything else (such as scope_column)
# stays on the server.
PUBLIC_KEYS = ('label', 'pk', 'actions', 'fields')


def public_schema(source, schema):
    out = {k: schema[k] for k in PUBLIC_KEYS if k in schema}
    out['source'] = source
    return out


def scope_for(schema, tenant_id):
    """The tenant boundary for this table. A table with no tenant says so with
    scope_column=None; leaving the key out keeps the default."""
    column = schema.get('scope_column', DEFAULT_SCOPE_COLUMN)
    return {column: tenant_id} if column else None


validate_schemas(SCHEMAS)
