# -*- coding: utf-8 -*-
"""
filtersql + Autoforms Test (Cursor Pagination & CRUD)
"""

from flask import Flask, request, jsonify, render_template, abort, redirect, url_for
import os
import sqlite3
from filtersql import filtersql, FilterSQLError
from schemas import SCHEMAS, public_schema, scope_for

app = Flask(__name__)
DB_FILE = 'demo.db'
DEFAULT_TENANT_ID = 42
DEBUG = os.getenv('FILTERSQL_EXAMPLE_DEBUG', '').lower() in ('1', 'true', 'yes', 'on')

# Cap on rows per select. A client that omits `limit` gets DEFAULT_ROWS, and
# cannot ask for more than MAX_ROWS (filtersql 1.3.5 can do this with
# Datasource(max_limit=...); until then the gateway applies it).
DEFAULT_ROWS = 100
MAX_ROWS = 1000

# Only these payload keys reach filtersql, per action: anything else the
# client sends (for example `returning`) is dropped.
PAYLOAD_KEYS = {
    'select': ('columns', 'filters', 'order', 'limit', 'cursor', 'direction'),
    'insert': ('values',),
    'update': ('id', 'values'),
    'delete': ('id',),
}

def _debug_info(query, params):
    return {'debug_sql': query, 'debug_params': params} if DEBUG else {}


def _cap_limit(payload):
    """Every select gets a limit, and a client cannot raise it above MAX_ROWS."""
    limit = payload.get('limit')
    if limit is None:
        payload['limit'] = {'start': 0, 'length': DEFAULT_ROWS}
        return None
    if isinstance(limit, dict):
        length = limit.get('length')
        if length is None:
            limit['length'] = DEFAULT_ROWS
        elif isinstance(length, int) and not isinstance(length, bool) and length > MAX_ROWS:
            return f"limit.length cannot exceed {MAX_ROWS}"
    return None   # anything malformed is left for filtersql to reject


def _validate_values(fields, pk, action, vals):
    """The schema is what the browser is told; this is the server enforcing it.
    Returns an error message, or None. Type, options and required are checked
    here because filtersql binds values safely but does not know your rules."""
    if not isinstance(vals, dict):
        return None   # filtersql rejects a missing or malformed `values`
    by_name = {f['field']: f for f in fields}
    if action == 'insert':
        for f in fields:
            if f['field'] == pk or f.get('readonly'):
                continue
            if f.get('required') and vals.get(f['field']) in (None, ''):
                return f"Field '{f.get('label', f['field'])}' is required"
    for name, v in vals.items():
        f = by_name.get(name)
        if f is None:
            continue   # unknown columns are refused by allowed_columns
        label = f.get('label', name)
        if v is None or v == '':
            if f.get('required'):
                return f"Field '{label}' is required"
            continue
        if f.get('type') == 'number' and (isinstance(v, bool) or not isinstance(v, (int, float))):
            return f"Field '{label}' must be a number"
        options = f.get('options')
        if f.get('type') == 'select' and options:
            allowed = [o['value'] if isinstance(o, dict) else o for o in options]
            if v not in allowed:
                return f"Field '{label}': {v!r} is not an allowed value"
    return None


def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


@app.route('/')
def index():
    return redirect(url_for('edit', source=next(iter(SCHEMAS))))


@app.route('/edit/<source>')
def edit(source):
    schema = SCHEMAS.get(source)
    if schema is None:
        abort(404)
    return render_template('edit.html', source=source, title=schema.get('label', source))


@app.route('/api/<source>/schema', methods=['GET'])
def api_schema(source):
    schema = SCHEMAS.get(source)
    if not schema:
        return jsonify({'status': 'error', 'message': 'Unknown source'}), 404
    return jsonify(public_schema(source, schema))


@app.route('/api/<source>/<action>', methods=['POST'])
def api_gateway(source, action):
    schema = SCHEMAS.get(source)
    if not schema or action not in schema['actions']:
        return jsonify({'status': 'error', 'message': 'Endpoint or operation not allowed'}), 403

    payload = request.get_json(silent=True)
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        return jsonify({'status': 'error', 'message': 'JSON body must be an object'}), 400

    pk = schema['pk']
    fields = schema['fields']
    read_cols = {f['field'] for f in fields}
    readonly_cols = {f['field'] for f in fields if f.get('readonly') or f['field'] == pk}

    if action in ('update', 'delete'):
        ident = payload.get('id')
        if not isinstance(ident, dict) or set(ident) != {pk}:
            return jsonify({'status': 'error',
                            'message': f"'{action}' requires id = {{'{pk}': ...}}"}), 400

    if action in ('insert', 'update'):
        vals = payload.get('values')
        if isinstance(vals, dict):
            forbidden = set(vals) & readonly_cols
            if forbidden:
                return jsonify({'status': 'error',
                                'message': f"Cannot write readonly field(s): {sorted(forbidden)}"}), 400
        err = _validate_values(fields, pk, action, vals)
        if err:
            return jsonify({'status': 'error', 'message': err}), 400

    if action == 'select':
        if not payload.get('columns'):
            payload['columns'] = [f['field'] for f in fields]
        payload.setdefault('order', [{'field': pk, 'order': 'asc'}])
        err = _cap_limit(payload)
        if err:
            return jsonify({'status': 'error', 'message': err}), 400

    conn = None
    try:
        query_payload = {k: payload[k] for k in PAYLOAD_KEYS[action] if k in payload}
        query_payload['action'] = action
        query_payload['source'] = source

        query, params = filtersql(
            query_payload,
            dbms='sqlite',
            allowed_sources={source},
            allowed_columns=read_cols,
            scope=scope_for(schema, DEFAULT_TENANT_ID),
        )

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(query, params)

        if action == 'select':
            records = [dict(row) for row in cur.fetchall()]
            return jsonify({
                'status': 'ok',
                'data': records,
                **_debug_info(query, params),
            })

        conn.commit()
        if action in ('update', 'delete') and cur.rowcount == 0:
            return jsonify({
                'status': 'error',
                'message': 'Record not found.',
                **_debug_info(query, params),
            }), 404

        result = {
            'status': 'ok',
            'message': f'Operation {action.upper()} successfully completed on {source}.',
            'rows_affected': cur.rowcount,
            **_debug_info(query, params),
        }
        if action == 'insert':
            result['id'] = cur.lastrowid   # lets the form jump to the new record
        return jsonify(result)

    except FilterSQLError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400

    except sqlite3.IntegrityError as e:
        out = {'status': 'error', 'message': 'Database integrity violation.'}
        if DEBUG:
            out['details'] = str(e)   # the constraint name tells a client about your schema
        return jsonify(out), 400

    except Exception:
        app.logger.exception("unhandled error in /api/%s/%s", source, action)
        return jsonify({'status': 'error', 'message': 'Internal server error'}), 500

    finally:
        if conn is not None:
            conn.close()


if __name__ == '__main__':
    app.run(debug=DEBUG, use_reloader=False, port=5000)