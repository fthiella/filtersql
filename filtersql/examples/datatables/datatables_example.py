# -*- coding: utf-8 -*-
"""
DataTables + filtersql + parseDatatableArgs (schema-driven)
==============================================================
Demonstrates secure server-side processing using a shared schema,
filtersql allowlists, and server-side tenant scoping.
"""

from flask import Flask, request, jsonify, render_template
import os
import sqlite3
from filtersql import filtersql, FilterSQLError
from filtersql.utils import parseDatatableArgs
from schemas import SCHEMAS, public_schema, scope_for

app = Flask(__name__)
DB_FILE = 'demo.db'
TENANT_ID = 42
MAX_DT_LENGTH = 10_000

def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/<source>/schema', methods=['GET'])
def api_schema(source):
    schema = SCHEMAS.get(source)
    if not schema:
        return jsonify({'status': 'error', 'message': 'Unknown source'}), 404
    return jsonify(public_schema(source, schema))


@app.route('/api/<source>')
def api_datatables(source):
    schema = SCHEMAS.get(source)
    if not schema or 'select' not in schema.get('actions', []):
        return jsonify({'error': 'Source not allowed'}), 403

    fields = schema['fields']
    pk = schema['pk']
    fields_by_name = {f['field']: f for f in fields}
    allowed_columns = set(fields_by_name)
    scope = scope_for(schema, TENANT_ID)   # None only for a table that declares scope_column=None

    dt = parseDatatableArgs(request.args)

    # 1. Numeric args: reject garbage with 400.
    try:
        draw   = int(dt.get('draw',   1))
        start  = int(dt.get('start',  0))
        length = int(dt.get('length', 10))
    except (ValueError, TypeError):
        return jsonify({'error': "Invalid 'draw'/'start'/'length'"}), 400

    # 2. Translate DataTables "All" (-1) to the max page size.
    if length < 0:
        length = MAX_DT_LENGTH

    def _d(x):
        return x if isinstance(x, dict) else {}

    def _s(x):
        return x.strip() if isinstance(x, str) else ''

    dt_columns = _d(dt.get('columns'))

    # 3. Per-column filters (resolved by column 'data' name, not position)
    filters = []
    for _, col_data in dt_columns.items():
        col_data = _d(col_data)
        col_name = _s(col_data.get('data'))
        field_cfg = fields_by_name.get(col_name)
        if not field_cfg:
            continue

        search_value = _s(_d(col_data.get('search')).get('value'))
        if not search_value:
            continue

        op = '=' if field_cfg.get('type') == 'select' else 'icontains'
        filters.append({
            'field':    col_name,
            'operator': op,
            'value':    search_value,
        })

    # 4. Global search across text/select columns (not the primary key: typing
    #    "1" should not match every id that contains a 1)
    global_search = _s(_d(dt.get('search')).get('value'))
    if global_search:
        searchable = [f['field'] for f in fields
                      if f.get('type') in ('text', 'select') and f['field'] != pk]
        if searchable:
            filters.append({
                'or': [
                    {'field': col, 'operator': 'icontains', 'value': global_search}
                    for col in searchable
                ]
            })

    # 5. Ordering (resolved via dt['columns'][col_idx]['data'])
    #    parseDatatableArgs turns digit keys into ints, so look the column up
    #    with an int: with a str key the lookup never matches.
    order = []
    for _, ord_info in _d(dt.get('order')).items():
        ord_info = _d(ord_info)
        try:
            col_idx = int(ord_info.get('column'))
        except (ValueError, TypeError):
            continue
        col_data = _d(dt_columns.get(col_idx))
        col_name = _s(col_data.get('data'))
        if col_name not in fields_by_name:
            continue

        direction = ord_info.get('dir', 'asc')
        if direction not in ('asc', 'desc'):
            direction = 'asc'
        order.append({'field': col_name, 'order': direction})

    # The primary key breaks ties. Without it, rows with the same value in the
    # sorted column can come back in a different order on each page, so a row
    # can show up twice or never.
    if pk not in {o['field'] for o in order}:
        order.append({'field': pk, 'order': 'asc'})

    # 6. Build parameterized queries via filtersql
    try:
        q_total, p_total = filtersql({
            'action': 'select',
            'source': source,
            'columns': [{'field': 'COUNT(*) as total', 'raw': True}],
        }, dbms='sqlite', allowed_sources={source}, scope=scope, allow_raw_fields=True)

        q_filtered, p_filtered = filtersql({
            'action': 'select',
            'source': source,
            'columns': [{'field': 'COUNT(*) as total', 'raw': True}],
            'filters': filters,
        }, dbms='sqlite', allowed_sources={source}, scope=scope, allow_raw_fields=True)

        q_data, p_data = filtersql({
            'action': 'select',
            'source': source,
            'columns': fields,
            'filters': filters,
            'order': order,
            'limit': {'start': start, 'length': length},
        }, dbms='sqlite', allowed_sources={source}, scope=scope, allowed_columns=allowed_columns)

    except FilterSQLError as e:
        return jsonify({'error': str(e)}), 400

    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(q_total, p_total)
        records_total = cur.fetchone()['total']
        cur.execute(q_filtered, p_filtered)
        records_filtered = cur.fetchone()['total']
        cur.execute(q_data, p_data)
        data = [dict(row) for row in cur.fetchall()]
        return jsonify({
            'draw':            draw,
            'recordsTotal':    records_total,
            'recordsFiltered': records_filtered,
            'data':            data,
        })
    finally:
        conn.close()


if __name__ == '__main__':
    app.run(
        debug=os.getenv('FILTERSQL_EXAMPLE_DEBUG', '').lower() in ('1', 'true', 'yes', 'on'),
        use_reloader=False,
        port=5000,
    )