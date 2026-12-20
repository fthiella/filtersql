class FilterSQLForm {
    constructor({ container, baseUrl, schema = null, fixedFilters = [], onLoad = null } = {}) {
        this.container = typeof container === 'string'
            ? document.querySelector(container)
            : container;

        if (!this.container) {
            throw new Error('FilterSQLForm: container not found.');
        }

        this.baseUrl = baseUrl.replace(/\/+$/, '');
        this.schemaConfig = schema;
        this.fixedFilters = Array.isArray(fixedFilters) ? fixedFilters.slice() : [];
        this.onLoad = onLoad;

        this.pk = 'id';
        this.fields = [];
        this.actions = new Set(['select', 'insert', 'update', 'delete']);
        this.filters = [];
        this.currentRecord = null;
        this.isInsertMode = false;

        this._seq = 0;        // a response older than the latest request is dropped
        this._bound = false;  // init() can be called again without double-binding
    }

    static escapeHtml(value) {
        return String(value ?? '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    async init() {
        try {
            const meta = this.schemaConfig || await this._fetchJson(`${this.baseUrl}/schema`, { method: 'GET' });

            if (!meta || meta.status === 'error' || !Array.isArray(meta.fields) || meta.fields.length === 0) {
                throw new Error((meta && meta.message) || 'the schema has no fields');
            }

            this.pk = meta.pk || 'id';
            this.fields = meta.fields.map(f => ({
                ...f,
                field: f.field || f.name,
                label: f.label || f.field || f.name,
                type: f.type || 'text'
            }));

            if (Array.isArray(meta.actions)) {
                this.actions = new Set(meta.actions.map(a => a.toLowerCase()));
            }

            await this._resolveLookups();
            this._syncShell();
            this._bindEvents();
        } catch (err) {
            this._notify('Cannot load the form: ' + err.message, 'error');
            throw err;
        }
        await this.goToFirst();
    }

    setFixedFilters(filters) {
        this.fixedFilters = Array.isArray(filters) ? filters.slice() : [];
    }

    // ------------------------------------------------------------------------
    // Binding allo scheletro HTML esistente
    // ------------------------------------------------------------------------

    _syncShell() {
        const esc = FilterSQLForm.escapeHtml;

        const fieldSelect = this._el('[data-role="f-field"]');
        if (fieldSelect) {
            fieldSelect.innerHTML = this.fields
                .map(f => `<option value="${esc(f.field)}">${esc(f.label)}</option>`)
                .join('');
        }

        const pkLabel = this._el('[data-role="pk-label"]');
        if (pkLabel) pkLabel.textContent = this.pk.toUpperCase();

        this._toggle('[data-action="new"]', this.actions.has('insert'));
        this._toggle('[data-action="delete"]', this.actions.has('delete'));
        this._toggle('[data-action="save"]', this.actions.has('insert') || this.actions.has('update'));
    }

    _bindEvents() {
        if (this._bound) return;
        this._bound = true;

        const on = (sel, evt, fn) => {
            const el = this._el(sel);
            if (el) el.addEventListener(evt, fn);
        };

        on('[data-action="add-filter"]', 'click', () => this.addFilter());
        on('[data-action="clear-filters"]', 'click', () => this.clearFilters());
        on('[data-action="first"]', 'click', () => this.goToFirst());
        on('[data-action="last"]', 'click', () => this.goToLast());
        on('[data-action="prev"]', 'click', () => this.move(-1));
        on('[data-action="next"]', 'click', () => this.move(1));
        on('[data-action="seek"]', 'click', () => this.seekRecord());
        on('[data-role="seek-input"]', 'change', () => this.seekRecord());
        on('[data-action="new"]', 'click', () => this.createNew());
        on('[data-action="save"]', 'click', () => this.saveRecord());
        on('[data-action="delete"]', 'click', () => this.deleteRecord());
        on('[data-action="toggle-debug"]', 'click', () => {
            const out = this._el('[data-role="debug-out"]');
            if (out) out.style.display = out.style.display === 'none' ? 'block' : 'none';
        });
    }

    async _resolveLookups() {
        const apiRoot = this.baseUrl.replace(/\/[^/]+$/, '');

        for (const f of this.fields) {
            if (!f.lookup) continue;
            const { source, value, label } = f.lookup;
            const url = f.lookup.url || `${apiRoot}/${source}/select`;

            try {
                const res = await this._fetchJson(url, {
                    method: 'POST',
                    body: JSON.stringify({
                        columns: [value, label],
                        order: [{ field: label, order: 'asc' }],
                        limit: { start: 0, length: 500 }
                    })
                });
                if (res.status !== 'error' && Array.isArray(res.data)) {
                    f.options = res.data.map(row => ({
                        value: String(row[value] ?? ''),
                        label: String(row[label] ?? '')
                    }));
                    f.type = 'select';
                }
            } catch (err) {
                console.warn(`FilterSQLForm: lookup failed for '${f.field}':`, err);
            }
        }
    }

    // ------------------------------------------------------------------------
    // Filtri e navigazione
    // ------------------------------------------------------------------------

    addFilter() {
        const field = this._el('[data-role="f-field"]').value;
        const operator = this._el('[data-role="f-op"]').value;
        let value = this._el('[data-role="f-val"]').value.trim();
        if (!value) return;

        // Convert by the field's declared type, never by what the text looks
        // like: "007" typed into a text column must stay "007".
        const cfg = this.fields.find(f => f.field === field);
        const asNumber = Boolean(cfg) && cfg.type === 'number';
        const convert = t => (asNumber && t !== '' && Number.isFinite(Number(t))) ? Number(t) : t;

        if (operator === 'in') {
            value = value.split(',').map(s => s.trim()).filter(s => s !== '').map(convert);
            if (value.length === 0) return;
        } else {
            value = convert(value);
        }

        this.filters.push({ field, operator, value });
        this._el('[data-role="f-val"]').value = '';
        this._renderFilters();
        this.goToFirst();
    }

    clearFilters() {
        this.filters = [];
        this._renderFilters();
        this.goToFirst();
    }

    _renderFilters() {
        const box = this._el('[data-role="active-filters"]');
        if (box) {
            box.textContent = this.filters.length === 0
                ? 'No active filters'
                : JSON.stringify(this.filters);
        }
    }

    _allFilters(extra = []) {
        return [...this.fixedFilters, ...this.filters, ...extra];
    }

    goToFirst() {
        this._clearNotice();
        this.isInsertMode = false;
        this.currentRecord = null;
        return this.loadData('first');
    }

    goToLast() {
        this._clearNotice();
        this.isInsertMode = false;
        this.currentRecord = null;
        return this.loadData('last');
    }

    move(step) {
        this._clearNotice();
        if (this.isInsertMode) return this.goToFirst();
        if (!this.currentRecord) return;
        return this.loadData(step > 0 ? 'next' : 'prev');
    }

    async loadData(mode) {
        const seq = ++this._seq;
        this._setBadge('VIEW MODE', false);

        const payload = {
            limit: { start: 0, length: 1 },
            order: [{ field: this.pk, order: mode === 'last' ? 'desc' : 'asc' }],
            filters: this._allFilters()
        };

        if ((mode === 'next' || mode === 'prev') && this.currentRecord) {
            payload.direction = mode;
            payload.cursor = { [this.pk]: this.currentRecord[this.pk] };
        }

        try {
            const res = await this._fetchJson(`${this.baseUrl}/select`, {
                method: 'POST',
                body: JSON.stringify(payload)
            });
            if (seq !== this._seq) return;   // a newer request is in flight

            this._setDebug(res);
            if (res.status === 'error') {
                this._notify('SQL Engine Error: ' + res.message, 'error');
                return;
            }

            if (!res.data || res.data.length === 0) {
                if (!this.currentRecord) {
                    this._showEmpty();
                } else {
                    this._notify('End of records in this direction.', 'info');
                }
                return;
            }

            this._show(res.data[0]);
        } catch (err) {
            this._notify('Network Error: ' + err.message, 'error');
        }
    }

    seekRecord() {
        this._clearNotice();
        const input = this._el('[data-role="seek-input"]');
        const targetId = input ? input.value.trim() : '';
        if (!targetId || targetId === 'NEW' || targetId === '-') return;
        return this._seek(targetId);
    }

    // Loads one record by primary key. `ignoreUserFilters` is for the record
    // you have just saved: it may not match the search box any more, and
    // "not found" right after a successful save would be confusing.
    async _seek(pkValue, { ignoreUserFilters = false } = {}) {
        const seq = ++this._seq;
        this.isInsertMode = false;

        const pkField = this.fields.find(f => f.field === this.pk);
        const value = (pkField && pkField.type === 'number' && Number.isFinite(Number(pkValue)))
            ? Number(pkValue) : pkValue;
        const pkFilter = { field: this.pk, operator: '=', value };

        const payload = {
            limit: { start: 0, length: 1 },
            order: [{ field: this.pk, order: 'asc' }],
            filters: ignoreUserFilters
                ? [...this.fixedFilters, pkFilter]
                : this._allFilters([pkFilter])
        };

        try {
            const res = await this._fetchJson(`${this.baseUrl}/select`, {
                method: 'POST',
                body: JSON.stringify(payload)
            });
            if (seq !== this._seq) return false;

            this._setDebug(res);
            if (res.status === 'error') {
                this._notify('SQL Error: ' + res.message, 'error');
                return false;
            }

            if (!res.data || res.data.length === 0) {
                this._notify(`Record ${this.pk}=${pkValue} not found.`, 'error');
                this._setSeekValue(this.currentRecord ? this.currentRecord[this.pk] : '-');
                return false;
            }

            this._show(res.data[0], 'VIEW MODE (SEEK)');
            return true;
        } catch (err) {
            this._notify('Network Error: ' + err.message, 'error');
            return false;
        }
    }

    _show(record, badge = 'VIEW MODE') {
        this.currentRecord = record;
        this._setBadge(badge, false);
        this._setSeekValue(record[this.pk]);
        this.renderForm(record);
        if (this.onLoad) this.onLoad(record);
    }

    _showEmpty() {
        this._el('[data-role="editor-form"]').innerHTML =
            '<p class="fsql-empty">No records match your criteria.</p>';
        this._setSeekValue('-');
    }

    // ------------------------------------------------------------------------
    // Form e salvataggio
    // ------------------------------------------------------------------------

    createNew() {
        this._clearNotice();
        this.isInsertMode = true;
        this.currentRecord = null;
        this._setBadge('NEW RECORD', true);
        this._setSeekValue('NEW');
        this.renderForm(null);
    }

    // A detail form filtered by `department_id = 3` should create records
    // that already belong to department 3.
    _fixedDefaults() {
        const defaults = {};
        for (const f of this.fixedFilters) {
            if (f && f.operator === '=' && f.field) defaults[f.field] = f.value;
        }
        return defaults;
    }

    renderForm(record) {
        const esc = FilterSQLForm.escapeHtml;
        const isInsert = record === null;
        const defaults = isInsert ? this._fixedDefaults() : {};

        const html = this.fields.map(f => {
            const isPk = f.field === this.pk;
            const locked = isPk || Boolean(f.readonly);
            const valStr = isInsert ? String(defaults[f.field] ?? '') : String(record[f.field] ?? '');
            const name = esc(f.field);
            const roAttr = locked ? 'readonly' : '';
            const disAttr = locked ? 'disabled' : '';
            const reqAttr = f.required && !locked ? 'required' : '';

            let control;
            if (f.type === 'select') {
                const opts = (f.options || []).map(opt => ({
                    value: String(typeof opt === 'object' ? opt.value : opt),
                    label: String(typeof opt === 'object' ? (opt.label ?? opt.value) : opt)
                }));
                const hasMatch = opts.some(o => o.value === valStr);
                // A NULL (or a value that is not in the list) must show as empty:
                // showing the first option instead would be saved on the next Save.
                const blank = (!f.required || !hasMatch)
                    ? `<option value=""${hasMatch ? '' : ' selected'}>${isInsert ? '-- Select --' : '&mdash;'}</option>`
                    : '';
                const options = opts.map(o => {
                    const sel = hasMatch && o.value === valStr ? ' selected' : '';
                    return `<option value="${esc(o.value)}"${sel}>${esc(o.label)}</option>`;
                }).join('');
                control = `<select data-field="${name}" ${disAttr} ${reqAttr}>${blank}${options}</select>`;
            } else if (f.type === 'textarea') {
                control = `<textarea data-field="${name}" ${roAttr} ${reqAttr}>${esc(valStr)}</textarea>`;
            } else {
                const ph = isInsert && isPk ? ' placeholder="Autogenerated"' : '';
                control = `<input type="${esc(f.type)}" data-field="${name}" value="${esc(valStr)}" ${roAttr} ${reqAttr}${ph}>`;
            }

            const cls = f.required && !locked ? ' class="fsql-req"' : '';
            return `<div class="form-group"><label${cls}>${esc(f.label)}</label>${control}</div>`;
        }).join('');

        this._el('[data-role="editor-form"]').innerHTML = html;
    }

    // Reads the form into a `values` object. Returns { values } or { error, input }.
    _collectValues() {
        const fieldMap = new Map(this.fields.map(f => [f.field, f]));
        const readonlySet = new Set(
            this.fields.filter(f => f.field === this.pk || f.readonly).map(f => f.field)
        );

        const values = {};
        let bad = null;   // first input that cannot be saved, with the reason

        this.container.querySelectorAll('[data-role="editor-form"] [data-field]').forEach(input => {
            const field = input.dataset.field;
            if (readonlySet.has(field)) return;

            const cfg = fieldMap.get(field) || {};
            const raw = input.value;
            let v;

            if (cfg.type === 'number') {
                const t = raw.trim();
                v = t === '' ? null : Number(t);
                if (v !== null && !Number.isFinite(v) && !bad) bad = { input, why: `${cfg.label} must be a number` };
            } else if (cfg.type === 'select') {
                // empty means NULL; a numeric lookup key goes back as a number
                v = raw === '' ? null : (cfg.lookup && /^-?\d+$/.test(raw) ? Number(raw) : raw);
            } else {
                v = (raw === '' && !cfg.required) ? null : raw;
            }

            if (cfg.required && (v === null || (typeof v === 'string' && v.trim() === '')) && !bad) {
                bad = { input, why: `${cfg.label} is required` };
            }
            values[field] = v;
        });

        return bad ? { error: bad.why, input: bad.input } : { values };
    }

    async saveRecord() {
        const action = this.isInsertMode ? 'insert' : 'update';
        if (!this.actions.has(action)) {
            this._notify(`Action '${action}' is not allowed.`, 'error');
            return;
        }
        if (!this.isInsertMode && !this.currentRecord) return;

        const collected = this._collectValues();
        if (collected.error) {
            this._notify(collected.error, 'error');
            collected.input.focus();
            return;
        }

        const payload = { values: collected.values };
        if (!this.isInsertMode) {
            payload.id = { [this.pk]: this.currentRecord[this.pk] };
        }

        try {
            const res = await this._fetchJson(`${this.baseUrl}/${action}`, {
                method: 'POST',
                body: JSON.stringify(payload)
            });

            this._setDebug(res);
            if (res.status === 'error') {
                this._notify('Persistence Error: ' + res.message, 'error');
                return;
            }

            // Show the record that was just saved, not the first of the list.
            const pkValue = action === 'insert' ? res.id : this.currentRecord[this.pk];
            if (pkValue !== undefined && pkValue !== null) {
                await this._seek(pkValue, { ignoreUserFilters: true });
            } else {
                await this.goToFirst();
            }
            this._notify(res.message || 'Saved.', 'ok');
        } catch (err) {
            this._notify('Communication Error: ' + err.message, 'error');
        }
    }

    async deleteRecord() {
        if (!this.currentRecord || this.isInsertMode) return;
        const pkVal = this.currentRecord[this.pk];
        if (!confirm(`Delete record ${this.pk}=${pkVal}?`)) return;

        try {
            const res = await this._fetchJson(`${this.baseUrl}/delete`, {
                method: 'POST',
                body: JSON.stringify({ id: { [this.pk]: pkVal } })
            });

            this._setDebug(res);
            if (res.status === 'error') {
                this._notify('Delete Error: ' + res.message, 'error');
                return;
            }

            await this.goToFirst();
            this._notify(`Record ${this.pk}=${pkVal} deleted.`, 'ok');
        } catch (err) {
            this._notify('Communication Error: ' + err.message, 'error');
        }
    }

    // ------------------------------------------------------------------------
    // Helpers
    // ------------------------------------------------------------------------

    _el(selector) {
        return this.container.querySelector(selector);
    }

    _toggle(selector, visible) {
        const el = this._el(selector);
        if (el) el.style.display = visible ? '' : 'none';
    }

    _setSeekValue(val) {
        const el = this._el('[data-role="seek-input"]');
        if (el) el.value = val;
    }

    _setBadge(text, isInsert) {
        const badge = this._el('[data-role="mode-indicator"]');
        if (!badge) return;
        badge.textContent = text;
        badge.classList.toggle('badge-insert', Boolean(isInsert));
    }

    _setDebug(res) {
        const out = this._el('[data-role="debug-out"]');
        if (!out) return;
        out.textContent = res.debug_sql
            ? `${res.debug_sql}\nParameters: ${JSON.stringify(res.debug_params)}`
            : '(debug SQL not returned by server)';
    }

    // Messages go to <div data-role="message"> when the page has one, so the
    // form can be embedded without modal alerts; otherwise alert() as before.
    _notify(text, kind = 'info') {
        const box = this._el('[data-role="message"]');
        if (!box) {
            alert(text);
            return;
        }
        box.textContent = text;
        box.className = `msg fsql-${kind}`;
    }

    _clearNotice() {
        const box = this._el('[data-role="message"]');
        if (box) {
            box.textContent = '';
            box.className = 'msg';
        }
    }

    async _fetchJson(url, options) {
        const res = await fetch(url, {
            headers: { 'Content-Type': 'application/json' },
            ...options
        });
        try {
            return await res.json();
        } catch (_) {
            // an HTML 500 page or a proxy error: say what happened, not "Unexpected token <"
            throw new Error(`unexpected response from the server (HTTP ${res.status})`);
        }
    }
}
