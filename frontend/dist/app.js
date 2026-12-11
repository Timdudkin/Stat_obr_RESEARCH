"use strict";
const gridTitles = { summary: 'Сводка', paired: 'Сравнение измерений', correlation: 'Связь показателей', groups: 'Сравнение по группам' };
function gridNumber(key, v) {
    if (key === 'p')
        return pFmt(v);
    if (typeof v === 'number' && v !== 0 && Math.abs(v) < 0.001)
        return v.toExponential(2).replace('.', ',');
    return fmt(v);
}
class InteractiveGrid extends React.Component {
    constructor(props) {
        super(props);
        this.token = 0;
        this.detailToken = 0;
        this.state = { cols: [], categories: [], all: false, mode: '', confirmed: false, result: null, error: '', busy: false, detail: null, showChart: false, full: false, target: '', savePreview: null, saving: false };
    }
    componentWillUnmount() { ++this.token; ++this.detailToken; }
    componentDidUpdate(old) {
        if (old.search !== this.props.search)
            this.reset({});
    }
    reset(change, then) { ++this.token; ++this.detailToken; this.setState({ result: null, detail: null, delta: false, mode: '', confirmed: false, busy: false, error: '', savePreview: null, showChart: false, ...change }, then); }
    isNumber(c) { return /^(int|uint|float|double|decimal)/i.test(this.props.table.dtypes[c]) && !this.state.categories.includes(c) && !this.props.identifierNames.includes(c); }
    toggle(c) {
        const cols = this.state.cols;
        if (cols.length === 2 && !cols.includes(c)) {
            this.setState({ error: 'Уже выбраны два столбца. Снимите одну отметку.' });
            return;
        }
        const next = cols.includes(c) ? cols.filter(x => x !== c) : [...cols, c];
        this.reset({ cols: next }, () => { if (next.length === 1)
            this.run('summary'); });
    }
    route() { return u(this.props.project, this.props.table.dataset.id, '/table-analysis'); }
    async run(mode) {
        const s = this.state, id = ++this.token;
        ++this.detailToken;
        const spec = { mode, columns: [...s.cols], numeric: s.cols.filter((c) => this.isNumber(c)), confirmed: s.confirmed,
            version: this.props.table.dataset.current_version, search: s.all ? '' : this.props.search };
        this.setState({ busy: true, mode, result: null, detail: null, error: '', savePreview: null, showChart: false });
        try {
            const result = await api(this.route(), 'POST', spec);
            if (id === this.token)
                this.setState({ busy: false, result, spec, target: mode === 'paired' ? 'Δ ' + s.cols[1] + ' − ' + s.cols[0] : '' });
        }
        catch (e) {
            if (id === this.token)
                this.setState({ busy: false, error: e.message });
        }
    }
    async rows(subset, page = 1, level = '') {
        const id = ++this.detailToken, spec = this.state.spec;
        try {
            const detail = await api(this.route(), 'POST', { ...spec, detail: true, subset, page, level });
            if (id === this.detailToken)
                this.setState({ detail: { ...detail, subset, page, level }, error: '' });
        }
        catch (e) {
            if (id === this.detailToken)
                this.setState({ error: e.message });
        }
    }
    async saveDelta(apply) {
        const { spec, target, savePreview } = this.state, id = this.token;
        const base = u(this.props.project, this.props.table.dataset.id, '/derived');
        const formula = 'col(' + JSON.stringify(spec.columns[1]) + ') - col(' + JSON.stringify(spec.columns[0]) + ')';
        this.setState({ saving: true, error: '' });
        try {
            if (apply) {
                await api(base + '/apply', 'POST', { version: spec.version, target, formula, token: savePreview.token, confirm: true });
                await this.props.refreshed();
            }
            else {
                const p = await api(base + '/preview', 'POST', { target, formula });
                if (id === this.token)
                    this.setState({ savePreview: p });
            }
        }
        catch (e) {
            if (id === this.token)
                this.setState({ error: e.message });
        }
        finally {
            if (id === this.token)
                this.setState({ saving: false });
        }
    }
    download() {
        const r = this.state.result, lines = [gridTitles[r.mode], r.dataset + ' · версия ' + r.version, r.columns.join(' → '),
            r.search ? 'Поиск: ' + r.search : 'Вся таблица', 'Всего строк: ' + r.total, 'В выборке: ' + r.scope, 'Использовано: ' + r.used, 'Исключено: ' + r.excluded];
        if (r.mode === 'paired')
            lines.push('Разность: ' + r.columns[1] + ' − ' + r.columns[0]);
        Object.keys(r.exclusion_reasons).forEach(reason => lines.push(reason + ' · строк: ' + r.exclusion_reasons[reason]));
        Object.keys(r.metrics).forEach(k => lines.push(k + ': ' + gridNumber(k, r.metrics[k])));
        r.groups.forEach((g) => lines.push(g.label + ' · n = ' + g.n + (g.mean != null ? ' · среднее ' + fmt(g.mean) : ' · ' + fmt(g.percent) + '%')));
        lines.push(...r.notes);
        const url = URL.createObjectURL(new Blob(['\uFEFF' + lines.join('\n')], { type: 'text/plain;charset=utf-8' }));
        const a = document.createElement('a');
        a.href = url;
        a.download = 'Stat_obr_' + r.mode + '_v' + r.version + '.txt';
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 2000);
    }
    chart(r) {
        if (r.bars.length) {
            const max = Math.max(...r.bars.map((b) => b.n), 1);
            return React.createElement("div", null, r.bars.map((b, i) => React.createElement("div", { className: "ig-bar", key: i },
                b.label,
                React.createElement("meter", { min: 0, max: max, value: b.n }),
                b.n)));
        }
        if (!r.points.length)
            return null;
        const xs = r.points.map((p) => p[0]), ys = r.points.map((p) => p[1]);
        const x = Math.min(...xs), y = Math.min(...ys), dx = Math.max(...xs) - x || 1, dy = Math.max(...ys) - y || 1;
        return React.createElement("figure", null,
            React.createElement("svg", { viewBox: "0 0 300 170", role: "img", "aria-label": "\u0414\u0438\u0430\u0433\u0440\u0430\u043C\u043C\u0430 \u0440\u0430\u0441\u0441\u0435\u044F\u043D\u0438\u044F" },
                React.createElement("path", { d: "M10 5 V160 H295", fill: "none", stroke: "currentColor" }),
                r.points.map((p, i) => React.createElement("circle", { key: i, cx: 12 + 280 * (p[0] - x) / dx, cy: 157 - 150 * (p[1] - y) / dy, r: 3, fill: "#14796f" },
                    React.createElement("title", null, p.join(' · '))))),
            React.createElement("figcaption", null,
                "X \u2014 ",
                r.columns[0],
                ", Y \u2014 ",
                r.columns[1],
                ". \u0422\u043E\u0447\u0435\u043A: ",
                r.points.length,
                " \u0438\u0437 ",
                r.used,
                "."));
    }
    render() {
        const { table: t, search } = this.props, s = this.state, r = s.result, d = s.detail, cols = s.cols, nums = cols.filter(c => this.isNumber(c));
        const category = cols.find(c => !this.isNumber(c));
        const latest = t.search === search, show = !!cols.length, locked = s.saving;
        const run = (m) => this.run(m);
        return React.createElement("div", { className: show ? 'ig-layout' : 'ig-empty' },
            React.createElement("div", { className: "ig-grid" },
                React.createElement("div", { className: "ig-tools" },
                    React.createElement("span", null, cols.length ? 'Выбрано: ' + cols.join(' · ') : 'Отметьте один или два столбца для анализа'),
                    !show ? React.createElement("button", { className: "btn subtle", onClick: this.props.describe }, "\u041E\u043F\u0438\u0441\u0430\u0442\u044C \u0432\u0441\u044E \u0442\u0430\u0431\u043B\u0438\u0446\u0443") : React.createElement("button", { disabled: locked, onClick: () => this.reset({ cols: [] }) }, "\u0421\u043D\u044F\u0442\u044C \u0432\u044B\u0431\u043E\u0440")),
                React.createElement("div", { className: "data-scroll" },
                    React.createElement("table", { className: "data-table" },
                        React.createElement("thead", null,
                            React.createElement("tr", null,
                                React.createElement("th", { className: "position" }, "\u2116"),
                                t.columns.map(c => React.createElement("th", { key: c, className: cols.includes(c) ? 'ig-selected' : '' },
                                    React.createElement("label", null,
                                        React.createElement("input", { type: "checkbox", "aria-label": 'Выбрать столбец ' + c, checked: cols.includes(c), disabled: locked, onChange: () => this.toggle(c) }),
                                        " ",
                                        c),
                                    React.createElement("small", null, t.dtypes[c]))),
                                (r === null || r === void 0 ? void 0 : r.mode) === 'paired' && s.delta ? React.createElement("th", null,
                                    "\u0394 ",
                                    cols[1],
                                    " \u2212 ",
                                    cols[0]) : null)),
                        React.createElement("tbody", null,
                            t.rows.map((row, i) => {
                                const meta = t.row_meta[i], excluded = cols.some(c => row[c] == null || String(row[c]).trim() === '');
                                return React.createElement("tr", { key: meta.id, className: r && latest ? (excluded ? 'ig-excluded' : (d === null || d === void 0 ? void 0 : d.subset) === 'category' && category && String(row[category]) === d.level ? 'ig-match' : 'ig-used') : '' },
                                    React.createElement("td", { className: "position" }, meta.position + 1),
                                    t.columns.map(c => React.createElement("td", { key: c },
                                        React.createElement("button", { className: 'cell-btn ' + (row[c] == null ? 'missing' : ''), title: "\u0420\u0435\u0434\u0430\u043A\u0442\u0438\u0440\u043E\u0432\u0430\u0442\u044C \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0435", onClick: () => this.props.edit(row, c, meta) }, exactCell(row[c])))),
                                    (r === null || r === void 0 ? void 0 : r.mode) === 'paired' && s.delta ? React.createElement("td", null, excluded ? '—' : fmt(Number(row[cols[1]]) - Number(row[cols[0]]))) : null);
                            }),
                            !t.rows.length ? React.createElement("tr", null,
                                React.createElement("td", { colSpan: t.columns.length + 1 }, "\u0421\u043E\u0432\u043F\u0430\u0434\u0435\u043D\u0438\u0439 \u043D\u0435\u0442")) : null)))),
            show ? React.createElement("aside", { className: "ig-panel" },
                React.createElement("h3", null, "\u0410\u043D\u0430\u043B\u0438\u0437 \u0441\u0442\u043E\u043B\u0431\u0446\u043E\u0432"),
                React.createElement("fieldset", { disabled: locked },
                    React.createElement("label", null,
                        "\u0412\u044B\u0431\u043E\u0440\u043A\u0430 ",
                        React.createElement("select", { "aria-label": "\u0412\u044B\u0431\u043E\u0440\u043A\u0430 \u0430\u043D\u0430\u043B\u0438\u0437\u0430", value: s.all ? 'all' : 'filter', onChange: (e) => this.reset({ all: e.target.value === 'all' }, () => { if (cols.length === 1)
                                run('summary'); }) },
                            React.createElement("option", { value: "filter" }, search ? 'После поиска: ' + (latest ? t.filtered : '…') : 'Все строки: ' + t.total),
                            search || s.all ? React.createElement("option", { value: "all" },
                                "\u0412\u0441\u044F \u0442\u0430\u0431\u043B\u0438\u0446\u0430: ",
                                t.total) : null)),
                    cols.filter(c => /^(int|uint|float|double)/i.test(t.dtypes[c]) && !this.props.identifierNames.includes(c)).map(c => React.createElement("label", { key: c },
                        React.createElement("input", { type: "checkbox", checked: s.categories.includes(c), onChange: (e) => this.reset({ categories: e.target.checked ? [...s.categories, c] : s.categories.filter((v) => v !== c) }, () => { if (cols.length === 1)
                                run('summary'); }) }),
                        " \u00AB",
                        c,
                        "\u00BB \u2014 \u043A\u043E\u0434\u044B \u043A\u0430\u0442\u0435\u0433\u043E\u0440\u0438\u0439")),
                    cols.length === 1 ? React.createElement("button", { onClick: () => run('summary') }, "\u0420\u0430\u0441\u0441\u0447\u0438\u0442\u0430\u0442\u044C \u0441\u0432\u043E\u0434\u043A\u0443") : nums.length === 2 ? React.createElement("div", null,
                        React.createElement("button", { onClick: () => this.reset({ mode: 'paired', delta: false }) }, "\u0421\u0440\u0430\u0432\u043D\u0438\u0442\u044C \u0438\u0437\u043C\u0435\u0440\u0435\u043D\u0438\u044F"),
                        React.createElement("button", { onClick: () => run('correlation') }, "\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u0441\u0432\u044F\u0437\u044C"),
                        s.mode === 'paired' ? React.createElement("div", null,
                            React.createElement("p", null,
                                "\u0418\u0437\u043C\u0435\u043D\u0435\u043D\u0438\u0435: ",
                                cols[1],
                                " \u2212 ",
                                cols[0]),
                            React.createElement("button", { onClick: () => this.reset({ cols: [cols[1], cols[0]], mode: 'paired', delta: false }) }, "\u041F\u043E\u043C\u0435\u043D\u044F\u0442\u044C \u043F\u043E\u0440\u044F\u0434\u043E\u043A"),
                            React.createElement("label", null,
                                React.createElement("input", { type: "checkbox", checked: s.confirmed, onChange: (e) => this.reset({ mode: 'paired', confirmed: e.target.checked }) }),
                                " \u0412 \u043A\u0430\u0436\u0434\u043E\u0439 \u0441\u0442\u0440\u043E\u043A\u0435 \u043E\u0431\u0430 \u0438\u0437\u043C\u0435\u0440\u0435\u043D\u0438\u044F \u043E\u0442\u043D\u043E\u0441\u044F\u0442\u0441\u044F \u043A \u043E\u0434\u043D\u043E\u043C\u0443 \u0443\u0447\u0430\u0441\u0442\u043D\u0438\u043A\u0443"),
                            React.createElement("button", { className: "btn primary", disabled: !s.confirmed || s.busy, onClick: () => run('paired') }, "\u0420\u0430\u0441\u0441\u0447\u0438\u0442\u0430\u0442\u044C \u0438\u0437\u043C\u0435\u043D\u0435\u043D\u0438\u0435")) : null) : nums.length === 1 ? React.createElement("button", { onClick: () => run('groups') }, "\u0421\u0440\u0430\u0432\u043D\u0438\u0442\u044C \u043F\u043E \u0433\u0440\u0443\u043F\u043F\u0430\u043C") : React.createElement("p", null, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u043E\u0434\u043D\u0443 \u043A\u0430\u0442\u0435\u0433\u043E\u0440\u0438\u044E \u0434\u043B\u044F \u043F\u0440\u043E\u0441\u043C\u043E\u0442\u0440\u0430 \u0447\u0430\u0441\u0442\u043E\u0442."),
                    s.busy ? React.createElement("p", { role: "status" }, "\u0418\u0434\u0451\u0442 \u0440\u0430\u0441\u0447\u0451\u0442\u2026") : null,
                    s.error ? React.createElement("p", { role: "alert" }, s.error) : null,
                    r ? React.createElement("section", { "data-testid": "grid-result" },
                        React.createElement("h3", null, gridTitles[r.mode]),
                        React.createElement("p", null,
                            r.dataset,
                            " \u00B7 \u0432\u0435\u0440\u0441\u0438\u044F ",
                            r.version,
                            React.createElement("br", null),
                            r.search ? 'После поиска «' + r.search + '»' : 'Вся таблица',
                            " \u00B7 ",
                            r.scope,
                            " \u0438\u0437 ",
                            r.total,
                            " \u0441\u0442\u0440\u043E\u043A"),
                        React.createElement("button", { onClick: () => this.rows('used') },
                            "\u0418\u0441\u043F\u043E\u043B\u044C\u0437\u043E\u0432\u0430\u043D\u043E: ",
                            r.used),
                        React.createElement("button", { onClick: () => this.rows('excluded') },
                            "\u0418\u0441\u043A\u043B\u044E\u0447\u0435\u043D\u043E: ",
                            r.excluded),
                        React.createElement("div", { className: "ig-display", role: "group", "aria-label": "\u041F\u043E\u0434\u0440\u043E\u0431\u043D\u043E\u0441\u0442\u044C \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u0430" }, [false, true].map(full => React.createElement("button", { "aria-pressed": s.full === full, key: String(full), onClick: () => this.setState({ full }) }, full ? 'Полностью' : 'Кратко'))),
                        Object.keys(r.metrics).filter(k => s.full || !['Минимум', 'Максимум', 'Медиана изменения', '95% ДИ от', '95% ДИ до'].includes(k)).map(k => React.createElement("div", { className: "ig-metric", key: k },
                            React.createElement("span", null, k),
                            React.createElement("strong", null, gridNumber(k, r.metrics[k])))),
                        r.groups.length ? React.createElement("div", { className: "ig-levels" }, r.groups.map((g, i) => React.createElement("button", { disabled: g.aggregate, key: i, onClick: () => this.rows('category', 1, g.label) },
                            g.label,
                            " \u00B7 n = ",
                            g.n,
                            g.mean != null ? ' · среднее ' + fmt(g.mean) : ' · ' + fmt(g.percent) + '%'))) : null,
                        r.points.length || r.bars.length ? React.createElement("button", { onClick: () => this.setState({ showChart: !s.showChart }) }, s.showChart ? 'Скрыть график' : 'Построить график') : null,
                        s.showChart ? this.chart(r) : null,
                        r.mode === 'paired' ? React.createElement("div", null,
                            React.createElement("button", { onClick: () => { this.setState({ delta: !s.delta }); if (!s.delta)
                                    this.rows('all'); } }, s.delta ? 'Скрыть разности' : 'Показать разности'),
                            s.delta ? React.createElement("details", null,
                                React.createElement("summary", null, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u0441\u0442\u043E\u043B\u0431\u0435\u0446 \u0432 \u0442\u0430\u0431\u043B\u0438\u0446\u0443"),
                                React.createElement("label", null,
                                    "\u041D\u0430\u0437\u0432\u0430\u043D\u0438\u0435",
                                    React.createElement("input", { value: s.target, onChange: (e) => this.setState({ target: e.target.value, savePreview: null }) })),
                                React.createElement("p", null,
                                    "\u0420\u0430\u0437\u043D\u043E\u0441\u0442\u0438 \u0431\u0443\u0434\u0443\u0442 \u0434\u043E\u0431\u0430\u0432\u043B\u0435\u043D\u044B \u043A\u043E \u0432\u0441\u0435\u043C ",
                                    r.total,
                                    " \u0441\u0442\u0440\u043E\u043A\u0430\u043C \u0432 \u043D\u043E\u0432\u043E\u0439 \u0432\u0435\u0440\u0441\u0438\u0438."),
                                React.createElement("button", { onClick: () => this.saveDelta(!!s.savePreview) }, s.savePreview ? 'Подтвердить сохранение' : 'Проверить столбец')) : null) : null,
                        d ? React.createElement("div", { className: "ig-detail" },
                            React.createElement("strong", null,
                                d.subset === 'category' ? d.level : d.subset === 'excluded' ? 'Исключённые строки' : d.subset === 'used' ? 'Использованные строки' : 'Исходные строки',
                                " \u00B7 ",
                                d.total),
                            React.createElement("div", { className: "data-scroll" },
                                React.createElement("table", null,
                                    React.createElement("thead", null,
                                        React.createElement("tr", null,
                                            React.createElement("th", null, "\u2116"),
                                            cols.map(c => React.createElement("th", { key: c }, c)),
                                            React.createElement("th", null, s.delta && r.mode === 'paired' ? 'Δ / причина' : 'Причина исключения'))),
                                    React.createElement("tbody", null, d.rows.map((row) => React.createElement("tr", { key: row.position, className: row.reason ? 'ig-excluded' : 'ig-used' },
                                        React.createElement("td", null, row.position + 1),
                                        cols.map(c => React.createElement("td", { key: c }, exactCell(row.cells[c]))),
                                        React.createElement("td", null, row.reason || (s.delta && r.mode === 'paired' ? fmt(row.delta) : '—'))))))),
                            d.page > 1 ? React.createElement("button", { onClick: () => this.rows(d.subset, d.page - 1, d.level) }, "\u041F\u0440\u0435\u0434\u044B\u0434\u0443\u0449\u0438\u0435 30") : null,
                            d.page * 30 < d.total ? React.createElement("button", { onClick: () => this.rows(d.subset, d.page + 1, d.level) }, "\u0421\u043B\u0435\u0434\u0443\u044E\u0449\u0438\u0435 30") : null) : null,
                        r.notes.map((n) => React.createElement("p", { key: n }, n)),
                        React.createElement("button", { className: "btn primary", onClick: () => this.download() }, "\u0421\u043A\u0430\u0447\u0430\u0442\u044C \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442 (.txt)")) : null)) : null);
    }
}
var _a;
const icons = {
    overview: 'M3 3h7v7H3z M14 3h7v7h-7z M14 14h7v7h-7z M3 14h7v7H3z',
    data: 'M3 5h18v14H3z M3 10h18 M3 15h18 M9 5v14',
    quality: 'M9 12l2 2 4-4 M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20',
    matching: 'M4 7h12 M12 3l4 4-4 4 M20 17H8 M12 13l-4 4 4 4',
    analysis: 'M3 21h18 M7 17v-6 M12 17V5 M17 17v-9',
    pathology: 'M9 3h6 M10 3v7L4 20h16l-6-10V3 M8 15h8',
    groups: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M22 21v-2a4 4 0 0 0-3-3.87 M16 3.13a4 4 0 0 1 0 7.75',
    studies: 'M9 3h6 M10 3v7L4 20h16l-6-10V3 M7 15h10',
    reports: 'M7 3h8l4 4v14H7z M15 3v5h4 M10 12h6 M10 16h6',
    history: 'M3 12a9 9 0 1 0 3-6.7 M3 3v6h6 M12 7v5l4 2',
    settings: 'M12 3v2 M12 19v2 M4.2 7l1.7 1 M18.1 16l1.7 1 M3 12h2 M19 12h2 M4.2 17l1.7-1 M18.1 8l1.7-1 M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8',
    identity: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z M9 12l2 2 4-4',
    visits: 'M5 5h14v14H5z M5 10h14 M10 5v14 M15 5v14',
    plus: 'M12 5v14 M5 12h14', search: 'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16 M17 17l5 5',
    upload: 'M12 16V3 M7 8l5-5 5 5 M4 17v4h16v-4', download: 'M12 3v13 M7 11l5 5 5-5 M4 17v4h16v-4',
    chevron: 'M9 18l6-6-6-6', check: 'M5 12l4 4L19 6', close: 'M18 6L6 18 M6 6l12 12',
    refresh: 'M20 7v5h-5 M4 17v-5h5 M6 9a7 7 0 0 1 12-2l2 5 M4 12l2 5a7 7 0 0 0 12 1',
    shield: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z',
    alert: 'M12 3L2 21h20z M12 9v5 M12 17h.01',
    file: 'M6 3h8l4 4v14H6z M14 3v5h4', arrow: 'M5 12h14 M13 6l6 6-6 6'
};
function I({ n, size = 18 }) { return React.createElement("svg", { width: size, height: size, fill: "none", stroke: "currentColor", strokeWidth: "1.7", strokeLinecap: "round", strokeLinejoin: "round", viewBox: "0 0 24 24", "aria-hidden": "true" },
    React.createElement("path", { d: icons[n] || icons.file })); }
const pFmt = (x) => x === null || x === undefined ? '—' : (x > 0 && x < 0.001 ? '< 0,001' : fmt(x));
const exactCell = (x) => x === null || x === undefined ? '—' : String(x);
const fmt = (x) => x === null || x === undefined || x === '' ? '—' : (typeof x === 'number' && isFinite(x) ? Number(x.toFixed(4)).toLocaleString('ru-RU') : String(x));
const u = (pid, did, rest = '') => '/api/projects/' + encodeURIComponent(pid) + (did ? '/datasets/' + encodeURIComponent(did) : '') + rest;
// A server page is bound to its login session; stale browser tabs cannot
// accidentally read or write another user's workspace after account switching.
const cloudBinding = ((_a = document.querySelector('meta[name="statobr-cloud-binding"]')) === null || _a === void 0 ? void 0 : _a.getAttribute('content')) || '';
const uiMemory = new Map();
const uiLocalStorage = { getItem: (key) => { var _a; return cloudBinding ? ((_a = uiMemory.get(key)) !== null && _a !== void 0 ? _a : null) : window.localStorage.getItem(key); }, setItem: (key, value) => { if (cloudBinding)
        uiMemory.set(key, value);
    else
        window.localStorage.setItem(key, value); } };
function cloudHeaders() { return cloudBinding ? { 'X-Statobr-Page': cloudBinding } : {}; }
function cloudDownloadUrl(path) { return cloudBinding ? path + (path.includes('?') ? '&' : '?') + 'page_binding=' + encodeURIComponent(cloudBinding) : path; }
async function api(path, method = 'GET', data) {
    const config = { method, headers: cloudHeaders() };
    if (data !== undefined) {
        config.headers['Content-Type'] = 'application/json';
        config.body = JSON.stringify(data);
    }
    const r = await fetch(path, config);
    const raw = await r.text();
    let val = {};
    try {
        val = JSON.parse(raw);
    }
    catch {
        val = { detail: raw.slice(0, 300) };
    }
    if (!r.ok)
        throw new Error(val.detail || 'HTTP ' + r.status);
    return val;
}
let transferEntries = [];
try {
    const saved = JSON.parse(uiLocalStorage.getItem('statobr-transfer-log-v1') || '[]');
    if (Array.isArray(saved))
        transferEntries = saved.slice(0, 40).map((v) => ({ ...v, phase: ['running', 'processing'].includes(v.phase) ? 'interrupted' : v.phase }));
}
catch { }
function transferChange(id, changes) { transferEntries = transferEntries.map(v => v.id === id ? { ...v, ...changes } : v); try {
    uiLocalStorage.setItem('statobr-transfer-log-v1', JSON.stringify(transferEntries.slice(0, 40).map(v => ({ ...v, name: ['preview', 'import'].includes(v.kind) ? 'Файл исследования' : v.name, detail: undefined }))));
}
catch { } window.dispatchEvent(new Event('statobr-transfer')); }
function transferStart(name, kind, total = null) { const id = Date.now().toString(36) + '-' + Math.random().toString(36).slice(2); transferEntries = [{ id, name, kind, total, received: 0, phase: 'running', at: Date.now() }, ...transferEntries].slice(0, 40); transferChange(id, {}); return id; }
function transferBytes(n) { if (n === null || n === undefined || !Number.isFinite(Number(n)))
    return '—'; const v = Number(n); return v < 1024 ? v + ' Б' : v < 1048576 ? (v / 1024).toFixed(1) + ' КиБ' : (v / 1048576).toFixed(2) + ' МиБ'; }
function handoffFile(blob, name, id) { const key = id || transferStart(name, 'export', blob.size); const url = URL.createObjectURL(blob); try {
    const a = document.createElement('a');
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    transferChange(key, { name, phase: 'handed-off', received: blob.size, total: blob.size, detail: 'Передано браузеру. Папка сохранения определяется настройками браузера.' });
}
catch (e) {
    transferChange(key, { phase: 'failed', detail: String(e) });
    throw e;
}
finally {
    setTimeout(() => URL.revokeObjectURL(url), 30000);
} }
async function trackedDownload(path, name) {
    var _a;
    const id = transferStart(name, 'download');
    const limit = 64 * 1024 * 1024;
    let received = 0;
    const delegate = () => { const a = document.createElement('a'); a.href = cloudDownloadUrl(path); a.download = name; document.body.appendChild(a); a.click(); a.remove(); transferChange(id, { phase: 'handed-off', received: 0, total: null, rate: 0, detail: 'Большой файл: передан менеджеру загрузок браузера; конечная папка и прогресс доступны там.' }); };
    try {
        transferChange(id, { phase: 'processing', detail: 'Сервер готовит файл…' });
        const r = await fetch(path, { headers: cloudHeaders() });
        if (!r.ok)
            throw new Error('HTTP ' + r.status);
        const header = r.headers.get('content-length');
        const total = header !== null && /^\d+$/.test(header) ? Number(header) : null;
        if (total === null || total > limit || !r.body) {
            await ((_a = r.body) === null || _a === void 0 ? void 0 : _a.cancel());
            delegate();
            return;
        }
        const reader = r.body.getReader();
        const chunks = [];
        const started = performance.now();
        let last = 0;
        transferChange(id, { phase: 'running', total, received: 0, detail: 'Получение файла от сервера…' });
        while (true) {
            const { done, value } = await reader.read();
            if (done)
                break;
            if (!value)
                continue;
            received += value.byteLength;
            if (received > limit) {
                await reader.cancel();
                delegate();
                return;
            }
            chunks.push(value);
            if (performance.now() - last >= 200) {
                last = performance.now();
                transferChange(id, { received, rate: Math.round(received / Math.max(.001, (last - started) / 1000)) });
            }
        }
        const blob = new Blob(chunks, { type: r.headers.get('content-type') || 'application/octet-stream' });
        handoffFile(blob, name, id);
    }
    catch (e) {
        transferChange(id, { phase: 'failed', received, detail: String(e) });
    }
}
const navItems = [
    { title: 'НАЧАТЬ РАБОТУ', items: [{ key: 'overview', label: 'Обзор проекта', icon: 'overview' }, { key: 'quick', label: 'Простой анализ', icon: 'analysis' }, { key: 'descriptive', label: 'Описать данные', icon: 'data' }, { key: 'data', label: 'Наборы данных', icon: 'data' }, { key: 'quality', label: 'Качество данных', icon: 'quality' }, { key: 'reports', label: 'Отчёты', icon: 'reports' }, { key: 'dictionary', label: 'Паспорт переменных', icon: 'file' }, { key: 'matching', label: 'Объединение', icon: 'matching' }] },
    { title: 'ИССЛЕДОВАНИЕ', items: [{ key: 'research-core', label: 'Исследовательская среда', icon: 'studies' }, { key: 'workflow', label: 'Workflow Studio', icon: 'matching' }, { key: 'stat-design', label: 'Дизайн анализа', icon: 'analysis' }, { key: 'analysis', label: 'Аналитика', icon: 'analysis' }, { key: 'pathology', label: 'Патологии', icon: 'pathology' }, { key: 'groups', label: 'Группы', icon: 'groups' }, { key: 'studies', label: 'Гипотезы', icon: 'studies' }, { key: 'visits', label: 'Повторные визиты', icon: 'visits' }] },
    { title: 'ПРОЕКТ', items: [{ key: 'identity', label: 'Идентификаторы', icon: 'identity' }, { key: 'history', label: 'История версий', icon: 'history' }, { key: 'settings', label: 'Диагностика', icon: 'settings' }] }
];
function chip(label, type = 'neutral') { return React.createElement("span", { className: 'chip ' + type }, label); }
function field(label, children, hint) { return React.createElement("label", { className: "field" },
    React.createElement("span", null, label),
    children,
    hint ? React.createElement("small", null, hint) : null); }
function card(title, children, subtitle) { return React.createElement("section", { className: "panel" },
    React.createElement("header", { className: "panel-head" },
        React.createElement("div", null,
            React.createElement("h3", null, title),
            subtitle ? React.createElement("p", null, subtitle) : null)),
    children); }
function qualityActions(compact, contents) { return compact ? React.createElement("details", { className: "quality-extra-tools" },
    React.createElement("summary", null,
        "\u0414\u0440\u0443\u0433\u0438\u0435 \u0441\u043F\u043E\u0441\u043E\u0431\u044B \u043F\u0440\u043E\u0432\u0435\u0440\u043A\u0438: \u0434\u0443\u0431\u043B\u0438\u043A\u0430\u0442\u044B, \u0437\u0430\u043C\u0435\u043D\u0430 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0439, \u0447\u0438\u0441\u043B\u043E\u0432\u044B\u0435 \u043F\u0440\u0435\u0434\u0435\u043B\u044B ",
        React.createElement("span", null, "\u0420\u0430\u0437\u0432\u0435\u0440\u043D\u0443\u0442\u044C")),
    contents) : contents; }
function MiniChart({ rows, cols, kind }) {
    if (!rows.length || !cols.length)
        return React.createElement("div", { className: "empty-compact" }, "\u041D\u0435\u0442 \u0434\u0430\u043D\u043D\u044B\u0445 \u0434\u043B\u044F \u0433\u0440\u0430\u0444\u0438\u043A\u0430");
    let keyx = cols[0], keyy = cols[1] || cols[0];
    const pts = rows.map(r => ({ x: Number(r[keyx]), y: Number(r[keyy]) })).filter(p => Number.isFinite(p.x) && Number.isFinite(p.y));
    if (!pts.length)
        return React.createElement("div", { className: "empty-compact" }, "\u0414\u043B\u044F \u0447\u0438\u0441\u043B\u043E\u0432\u043E\u0433\u043E \u0433\u0440\u0430\u0444\u0438\u043A\u0430 \u043D\u0443\u0436\u043D\u044B \u0447\u0438\u0441\u043B\u043E\u0432\u044B\u0435 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u044F");
    const w = 760, h = 290, pad = { l: 54, r: 18, t: 18, b: 40 };
    const innerW = w - pad.l - pad.r, innerH = h - pad.t - pad.b;
    let valuesX = pts.map(p => p.x), valuesY = pts.map(p => p.y);
    if (cols.length === 1 || kind === 'hist') {
        let lo = Math.min(...valuesX), hi = Math.max(...valuesX);
        if (lo === hi)
            hi = lo + 1;
        const bins = 12;
        const buckets = Array(bins).fill(0);
        valuesX.forEach(v => { const i = Math.min(bins - 1, Math.floor((v - lo) / (hi - lo) * bins)); buckets[i]++; });
        let ymax = Math.max(1, ...buckets);
        return React.createElement("div", { className: "svg-chart" },
            React.createElement("svg", { viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label": "\u0413\u0438\u0441\u0442\u043E\u0433\u0440\u0430\u043C\u043C\u0430 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0439" },
                React.createElement("line", { x1: pad.l, y1: h - pad.b, x2: w - pad.r, y2: h - pad.b, className: "axis" }),
                React.createElement("line", { x1: pad.l, y1: pad.t, x2: pad.l, y2: h - pad.b, className: "axis" }),
                buckets.map((n, i) => React.createElement("rect", { key: i, x: pad.l + i * innerW / bins + 3, y: pad.t + innerH * (1 - n / ymax), width: innerW / bins - 6, height: Math.max(1, innerH * n / ymax), rx: "4", fill: "#21867c", opacity: ".83" })),
                React.createElement("text", { x: pad.l, y: h - 12, className: "axis-label" }, fmt(lo)),
                React.createElement("text", { x: w - pad.r, y: h - 12, textAnchor: "end", className: "axis-label" }, fmt(hi)),
                React.createElement("text", { x: w / 2, y: h - 12, textAnchor: "middle", className: "axis-label" }, keyx)));
    }
    let xmin = Math.min(...valuesX), xmax = Math.max(...valuesX), ymin = Math.min(...valuesY), ymax = Math.max(...valuesY);
    if (xmin === xmax)
        xmax = xmin + 1;
    if (ymin === ymax)
        ymax = ymin + 1;
    const X = (v) => pad.l + (v - xmin) / (xmax - xmin) * innerW, Y = (v) => pad.t + (1 - (v - ymin) / (ymax - ymin)) * innerH;
    return React.createElement("div", { className: "svg-chart" },
        React.createElement("svg", { viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label": "\u0414\u0438\u0430\u0433\u0440\u0430\u043C\u043C\u0430 \u0440\u0430\u0441\u0441\u0435\u044F\u043D\u0438\u044F" },
            Array.from({ length: 5 }, (_, i) => { const y = pad.t + innerH * i / 4; return React.createElement("line", { key: i, x1: pad.l, y1: y, x2: w - pad.r, y2: y, stroke: "#ecf0f1" }); }),
            React.createElement("line", { x1: pad.l, y1: h - pad.b, x2: w - pad.r, y2: h - pad.b, className: "axis" }),
            React.createElement("line", { x1: pad.l, y1: pad.t, x2: pad.l, y2: h - pad.b, className: "axis" }),
            pts.slice(0, 400).map((p, i) => React.createElement("circle", { key: i, cx: X(p.x), cy: Y(p.y), r: "4", fill: "#0f857c", opacity: ".48" },
                React.createElement("title", null, `${keyx}: ${fmt(p.x)}, ${keyy}: ${fmt(p.y)}`))),
            React.createElement("text", { x: pad.l, y: h - 12, className: "axis-label" }, fmt(xmin)),
            React.createElement("text", { x: w - pad.r, y: h - 12, textAnchor: "end", className: "axis-label" }, fmt(xmax)),
            React.createElement("text", { x: w / 2, y: h - 12, textAnchor: "middle", className: "axis-label" }, keyx),
            React.createElement("text", { x: 9, y: pad.t + 9, className: "axis-label" }, keyy)));
}
/* Statistical Design Engine 2.2: explicit unit, roles and reproducible runs. */
class StatisticalDesignView extends React.Component {
    constructor(props) {
        var _a;
        super(props);
        this.state = {
            programs: [], programId: '', hypotheses: [], datasetId: ((_a = props.datasets[0]) === null || _a === void 0 ? void 0 : _a.id) || '', metadata: null,
            title: 'Основное сравнение', design: 'independent', outcome: '', condition: '', subject: '',
            level_a: '', level_b: '', alpha: '0.05', hypothesis_id: '', rationale: '',
            preview: null, plans: [], selectedPlan: '', runs: [], rebaseReview: null, busy: false, error: '', notice: ''
        };
    }
    componentDidMount() { this.loadPrograms(); if (this.state.datasetId)
        this.loadMetadata(this.state.datasetId); }
    componentDidUpdate(old) {
        var _a;
        if (old.projectId !== this.props.projectId) {
            this.setState({ programId: '', programs: [], plans: [], selectedPlan: '', runs: [], datasetId: ((_a = this.props.datasets[0]) === null || _a === void 0 ? void 0 : _a.id) || '' }, () => { this.loadPrograms(); if (this.state.datasetId)
                this.loadMetadata(this.state.datasetId); });
        }
    }
    base() { return u(this.props.projectId, undefined, '/research/' + encodeURIComponent(this.state.programId) + '/designs'); }
    async attempt(f, success = '', quiet = false) { this.setState({ busy: true, error: '', ...(quiet ? {} : { notice: '' }) }); try {
        const value = await f();
        this.setState({ busy: false, ...(quiet ? {} : { notice: success }) });
        return value;
    }
    catch (e) {
        this.setState({ busy: false, error: e.message || String(e) });
        return null;
    } }
    async loadPrograms() {
        var _a;
        const data = await this.attempt(() => api(u(this.props.projectId, undefined, '/research')));
        if (!data)
            return;
        const chosen = this.state.programId && data.programs.some((x) => x.id === this.state.programId) ? this.state.programId : (((_a = data.programs[0]) === null || _a === void 0 ? void 0 : _a.id) || '');
        this.setState({ programs: data.programs, programId: chosen });
        if (chosen)
            this.loadProgram(chosen);
    }
    async loadProgram(id) {
        this.setState({ programId: id, preview: null, selectedPlan: '', runs: [] });
        const base = u(this.props.projectId, undefined, '/research/' + encodeURIComponent(id));
        const result = await this.attempt(() => Promise.all([api(base), api(base + '/designs')]));
        if (result) {
            this.setState({ hypotheses: result[0].hypotheses, plans: result[1].plans, hypothesis_id: '' });
        }
    }
    async loadMetadata(id) {
        var _a, _b;
        this.setState({ datasetId: id, metadata: null, preview: null, selectedPlan: '' });
        if (!id)
            return;
        const meta = await this.attempt(() => api(u(this.props.projectId, id, '/design/metadata')));
        if (!meta)
            return;
        const columns = meta.columns;
        const numeric = columns.filter((c) => c.numeric_count >= 3 && !c.identifier_warning);
        const conditions = columns.filter((c) => c.distinct_values >= 2 && c.distinct_values <= 20 && !c.identifier_warning);
        const con = conditions.find((c) => /group|condition|состояни|групп|визит|положен/i.test(c.name)) || conditions[0];
        const candidate = columns.find((c) => c.identifier_warning && c.name !== (con === null || con === void 0 ? void 0 : con.name)) || columns.find((c) => /patient|subject|пациент|фио/i.test(c.name));
        const outcome = numeric.find((c) => c.name !== (con === null || con === void 0 ? void 0 : con.name));
        this.setState({ metadata: meta, outcome: (outcome === null || outcome === void 0 ? void 0 : outcome.name) || '', condition: (con === null || con === void 0 ? void 0 : con.name) || '', subject: (candidate === null || candidate === void 0 ? void 0 : candidate.name) || '',
            level_a: ((_a = con === null || con === void 0 ? void 0 : con.levels) === null || _a === void 0 ? void 0 : _a[0]) || '', level_b: ((_b = con === null || con === void 0 ? void 0 : con.levels) === null || _b === void 0 ? void 0 : _b[1]) || '' });
    }
    changeCondition(name) { var _a, _b, _c; const column = (_a = this.state.metadata) === null || _a === void 0 ? void 0 : _a.columns.find((c) => c.name === name); this.setState({ condition: name, level_a: ((_b = column === null || column === void 0 ? void 0 : column.levels) === null || _b === void 0 ? void 0 : _b[0]) || '', level_b: ((_c = column === null || column === void 0 ? void 0 : column.levels) === null || _c === void 0 ? void 0 : _c[1]) || '', preview: null }); }
    spec() {
        var _a;
        const s = this.state;
        return { dataset_id: s.datasetId, dataset_version: (_a = s.metadata) === null || _a === void 0 ? void 0 : _a.version,
            title: s.title, design: s.design, outcome: s.outcome, condition: s.condition, subject: s.subject,
            level_a: s.level_a, level_b: s.level_b, alpha: Number(s.alpha),
            hypothesis_id: s.hypothesis_id || null, rationale: s.rationale };
    }
    async inspect() { const pre = await this.attempt(() => api(this.base() + '/preview', 'POST', this.spec())); if (pre)
        this.setState({ preview: pre }); }
    async create() {
        const saved = await this.attempt(() => api(this.base(), 'POST', this.spec()), 'План сохранён, расчёт ещё не выполнен');
        if (saved) {
            this.setState({ selectedPlan: saved.id, preview: null });
            await this.loadPlans();
            await this.loadRuns(saved.id);
        }
    }
    async loadPlans() { const result = await this.attempt(() => api(this.base()), '', true); if (result)
        this.setState({ plans: result.plans }); }
    async loadRuns(id) { const result = await this.attempt(() => api(this.base() + '/' + encodeURIComponent(id) + '/runs'), '', true); if (result)
        this.setState({ selectedPlan: id, runs: result.runs }); }
    async execute(plan) {
        const result = await this.attempt(() => api(this.base() + '/' + encodeURIComponent(plan.id) + '/runs', 'POST', { expected_revision: plan.revision }), 'Расчёт выполнен по зафиксированной версии');
        if (result) {
            await this.loadRuns(plan.id);
            await this.loadPlans();
        }
    }
    async reviseSource(plan) {
        const candidate = { ...plan.spec, dataset_version: plan.current_dataset_version };
        const preview = await this.attempt(() => api(this.base() + '/preview', 'POST', candidate));
        if (preview)
            this.setState({ rebaseReview: { plan, preview } });
    }
    async approveRebase() {
        const review = this.state.rebaseReview;
        if (!review || review.preview.assessment.status !== 'ready')
            return;
        const result = await this.attempt(() => api(this.base() + '/' + encodeURIComponent(review.plan.id), 'PUT', {
            expected_revision: review.plan.revision, spec: review.preview.spec
        }), 'Новая ревизия утверждена по текущей таблице; предыдущие расчёты сохранены');
        if (result) {
            this.setState({ rebaseReview: null });
            await this.loadPlans();
            await this.loadRuns(review.plan.id);
        }
    }
    render() {
        var _a;
        const s = this.state, meta = s.metadata;
        const condition = meta === null || meta === void 0 ? void 0 : meta.columns.find((c) => c.name === s.condition);
        const numeric = (meta === null || meta === void 0 ? void 0 : meta.columns.filter((c) => c.numeric_count >= 3)) || [];
        const selected = s.plans.find((p) => p.id === s.selectedPlan);
        return React.createElement("div", { className: "stat-design-workspace" },
            s.error ? React.createElement("div", { className: "toast error", role: "alert" },
                React.createElement(I, { n: "alert" }),
                React.createElement("span", null, s.error),
                React.createElement("button", { onClick: () => this.setState({ error: '' }) }, "\u00D7")) : null,
            s.notice ? React.createElement("div", { className: "toast success" },
                React.createElement(I, { n: "check" }),
                React.createElement("span", null, s.notice)) : null,
            React.createElement("div", { className: "research-hero" },
                React.createElement("div", null,
                    React.createElement("span", { className: "eyebrow" }, "STATISTICAL DESIGN ENGINE \u00B7 2.2"),
                    React.createElement("h2", null, "\u041A\u043E\u043D\u0441\u0442\u0440\u0443\u043A\u0442\u043E\u0440 \u0441\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u0447\u0435\u0441\u043A\u043E\u0433\u043E \u0434\u0438\u0437\u0430\u0439\u043D\u0430"),
                    React.createElement("p", null, "\u0421\u043D\u0430\u0447\u0430\u043B\u0430 \u0435\u0434\u0438\u043D\u0438\u0446\u0430 \u043D\u0430\u0431\u043B\u044E\u0434\u0435\u043D\u0438\u044F, \u0444\u0430\u043A\u0442\u043E\u0440 \u0438 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C. \u0417\u0430\u0442\u0435\u043C \u043F\u0440\u043E\u0432\u0435\u0440\u043A\u0430 \u043F\u0440\u0438\u043C\u0435\u043D\u0438\u043C\u043E\u0441\u0442\u0438, \u0444\u0438\u043A\u0441\u0430\u0446\u0438\u044F \u043F\u043B\u0430\u043D\u0430 \u0438 \u0432\u043E\u0441\u043F\u0440\u043E\u0438\u0437\u0432\u043E\u0434\u0438\u043C\u044B\u0439 \u0440\u0430\u0441\u0447\u0451\u0442.")),
                React.createElement("div", { className: "research-hero-tag" },
                    React.createElement(I, { n: "shield", size: 17 }),
                    " \u041D\u0435 \u043F\u043E\u0434\u0431\u0438\u0440\u0430\u0435\u0442 \u0442\u0435\u0441\u0442 \u043F\u043E p-value")),
            !s.programs.length ? React.createElement("div", { className: "empty-card" },
                React.createElement(I, { n: "studies", size: 28 }),
                React.createElement("h2", null, "\u0421\u043D\u0430\u0447\u0430\u043B\u0430 \u0441\u043E\u0437\u0434\u0430\u0439\u0442\u0435 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u0442\u0435\u043B\u044C\u0441\u043A\u0443\u044E \u043F\u0440\u043E\u0433\u0440\u0430\u043C\u043C\u0443"),
                React.createElement("p", null, "\u0421\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u0447\u0435\u0441\u043A\u0438\u0439 \u043F\u043B\u0430\u043D \u043E\u0442\u043D\u043E\u0441\u0438\u0442\u0441\u044F \u043A \u043A\u043E\u043D\u043A\u0440\u0435\u0442\u043D\u043E\u0439 \u043F\u0440\u043E\u0433\u0440\u0430\u043C\u043C\u0435 \u0438, \u043F\u0440\u0438 \u043D\u0435\u043E\u0431\u0445\u043E\u0434\u0438\u043C\u043E\u0441\u0442\u0438, \u043A \u0435\u0451 \u0433\u0438\u043F\u043E\u0442\u0435\u0437\u0435. \u0421\u043E\u0437\u0434\u0430\u0439\u0442\u0435 \u0435\u0451 \u0432 \u0440\u0430\u0437\u0434\u0435\u043B\u0435 \u00AB\u0418\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u0442\u0435\u043B\u044C\u0441\u043A\u0430\u044F \u0441\u0440\u0435\u0434\u0430\u00BB.")) :
                React.createElement("div", { className: "stat-design-body" },
                    React.createElement("div", { className: "two-cols left-wide" },
                        React.createElement("section", { className: "panel stat-design-form" },
                            React.createElement("header", { className: "panel-head" },
                                React.createElement("div", null,
                                    React.createElement("h3", null, "\u041F\u0430\u0440\u0430\u043C\u0435\u0442\u0440\u044B \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u0442\u0435\u043B\u044C\u0441\u043A\u043E\u0439 \u0437\u0430\u0434\u0430\u0447\u0438"),
                                    React.createElement("p", null, "\u0412\u044B\u0431\u0440\u0430\u043D\u043D\u044B\u0439 \u043C\u0435\u0442\u043E\u0434 \u0431\u0443\u0434\u0435\u0442 \u0437\u0430\u0444\u0438\u043A\u0441\u0438\u0440\u043E\u0432\u0430\u043D \u0434\u043E \u043F\u043E\u043B\u0443\u0447\u0435\u043D\u0438\u044F \u0441\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u0447\u0435\u0441\u043A\u043E\u0433\u043E \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u0430"))),
                            React.createElement("div", { className: "stat-form-grid" },
                                field('Исследовательская программа', React.createElement("select", { "aria-label": "\u041F\u0440\u043E\u0433\u0440\u0430\u043C\u043C\u0430 \u0434\u0438\u0437\u0430\u0439\u043D\u0430", value: s.programId, onChange: (e) => this.loadProgram(e.target.value) }, s.programs.map((p) => React.createElement("option", { key: p.id, value: p.id }, p.name)))),
                                field('Набор данных', React.createElement("select", { "aria-label": "\u0418\u0441\u0442\u043E\u0447\u043D\u0438\u043A \u0434\u0438\u0437\u0430\u0439\u043D\u0430", value: s.datasetId, onChange: (e) => this.loadMetadata(e.target.value) }, this.props.datasets.map(x => React.createElement("option", { key: x.id, value: x.id },
                                    x.name,
                                    " \u00B7 v",
                                    x.current_version)))),
                                field('Название статистического плана', React.createElement("input", { value: s.title, "aria-label": "\u041D\u0430\u0437\u0432\u0430\u043D\u0438\u0435 \u0441\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u0447\u0435\u0441\u043A\u043E\u0433\u043E \u043F\u043B\u0430\u043D\u0430", onChange: (e) => this.setState({ title: e.target.value, preview: null }) })),
                                field('Структура наблюдений', React.createElement("select", { "aria-label": "\u0414\u0438\u0437\u0430\u0439\u043D \u043D\u0430\u0431\u043B\u044E\u0434\u0435\u043D\u0438\u0439", value: s.design, onChange: (e) => this.setState({ design: e.target.value, preview: null }) },
                                    React.createElement("option", { value: "independent" }, "\u041D\u0435\u0437\u0430\u0432\u0438\u0441\u0438\u043C\u044B\u0435 \u043F\u0430\u0446\u0438\u0435\u043D\u0442\u044B \u00B7 Welch"),
                                    React.createElement("option", { value: "paired" }, "\u0414\u0432\u0430 \u0438\u0437\u043C\u0435\u0440\u0435\u043D\u0438\u044F \u043E\u0434\u043D\u043E\u0433\u043E \u043F\u0430\u0446\u0438\u0435\u043D\u0442\u0430 \u00B7 \u043F\u0430\u0440\u043D\u044B\u0439 t"))),
                                field('Измеряемый исход', React.createElement("select", { "aria-label": "\u041F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C \u0434\u0438\u0437\u0430\u0439\u043D\u0430", value: s.outcome, onChange: (e) => this.setState({ outcome: e.target.value, preview: null }) },
                                    React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C"),
                                    numeric.map((c) => React.createElement("option", { key: c.name, value: c.name },
                                        c.name,
                                        c.identifier_warning ? ' ⚠ код/ID' : '')))),
                                field('Группирующий фактор / условие', React.createElement("select", { "aria-label": "\u0424\u0430\u043A\u0442\u043E\u0440 \u0434\u0438\u0437\u0430\u0439\u043D\u0430", value: s.condition, onChange: (e) => this.changeCondition(e.target.value) },
                                    React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u0444\u0430\u043A\u0442\u043E\u0440"),
                                    ((meta === null || meta === void 0 ? void 0 : meta.columns) || []).filter((c) => c.distinct_values >= 2 && c.distinct_values <= 20).map((c) => React.createElement("option", { key: c.name, value: c.name }, c.name)))),
                                field('Условие A (опорное)', React.createElement("select", { "aria-label": "\u0423\u0440\u043E\u0432\u0435\u043D\u044C A", value: s.level_a, onChange: (e) => this.setState({ level_a: e.target.value, preview: null }) },
                                    React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435"),
                                    ((condition === null || condition === void 0 ? void 0 : condition.levels) || []).map((v) => React.createElement("option", { key: v, value: v }, v)))),
                                field('Условие B (сравниваемое)', React.createElement("select", { "aria-label": "\u0423\u0440\u043E\u0432\u0435\u043D\u044C B", value: s.level_b, onChange: (e) => this.setState({ level_b: e.target.value, preview: null }) },
                                    React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435"),
                                    ((condition === null || condition === void 0 ? void 0 : condition.levels) || []).map((v) => React.createElement("option", { key: v, value: v }, v)))),
                                field('Идентификатор пациента', React.createElement("select", { "aria-label": "\u041A\u043B\u044E\u0447 \u043F\u0430\u0446\u0438\u0435\u043D\u0442\u0430", value: s.subject, onChange: (e) => this.setState({ subject: e.target.value, preview: null }) },
                                    React.createElement("option", { value: "" }, "\u041D\u0435 \u0432\u044B\u0431\u0440\u0430\u043D (\u0442\u043E\u043B\u044C\u043A\u043E \u043D\u0435\u0437\u0430\u0432\u0438\u0441\u0438\u043C\u044B\u0435 \u0433\u0440\u0443\u043F\u043F\u044B)"),
                                    ((meta === null || meta === void 0 ? void 0 : meta.columns) || []).map((c) => React.createElement("option", { key: c.name, value: c.name }, c.name))), 'Для зависимых наблюдений обязателен. В независимых группах позволяет обнаружить повторную запись пациента.'),
                                field('Уровень α', React.createElement("select", { "aria-label": "\u0423\u0440\u043E\u0432\u0435\u043D\u044C \u0437\u043D\u0430\u0447\u0438\u043C\u043E\u0441\u0442\u0438", value: s.alpha, onChange: (e) => this.setState({ alpha: e.target.value, preview: null }) },
                                    React.createElement("option", { value: "0.01" }, "0,01"),
                                    React.createElement("option", { value: "0.05" }, "0,05"),
                                    React.createElement("option", { value: "0.1" }, "0,10"))),
                                field('Гипотеза (необязательно)', React.createElement("select", { "aria-label": "\u0413\u0438\u043F\u043E\u0442\u0435\u0437\u0430 \u0434\u0438\u0437\u0430\u0439\u043D\u0430", value: s.hypothesis_id, onChange: (e) => this.setState({ hypothesis_id: e.target.value, preview: null }) },
                                    React.createElement("option", { value: "" }, "\u0411\u0435\u0437 \u043F\u0440\u0438\u0432\u044F\u0437\u043A\u0438"),
                                    s.hypotheses.map((h) => React.createElement("option", { key: h.id, value: h.id },
                                        h.spec.code,
                                        " \u00B7 ",
                                        h.spec.statement))))),
                            field('Методологическое обоснование', React.createElement("textarea", { rows: 2, "aria-label": "\u041E\u0431\u043E\u0441\u043D\u043E\u0432\u0430\u043D\u0438\u0435 \u0434\u0438\u0437\u0430\u0439\u043D\u0430", value: s.rationale, placeholder: "\u041F\u043E\u0447\u0435\u043C\u0443 \u0438\u043C\u0435\u043D\u043D\u043E \u044D\u0442\u0430 \u043C\u043E\u0434\u0435\u043B\u044C? \u041A\u0430\u043A \u043E\u0431\u0435\u0441\u043F\u0435\u0447\u0435\u043D\u0430 \u043D\u0435\u0437\u0430\u0432\u0438\u0441\u0438\u043C\u043E\u0441\u0442\u044C \u0438\u043B\u0438 \u043F\u0430\u0440\u043D\u043E\u0441\u0442\u044C?", onChange: (e) => this.setState({ rationale: e.target.value, preview: null }) })),
                            React.createElement("div", { className: "form-actions" },
                                React.createElement("button", { className: "btn secondary", disabled: s.busy || !s.programId || !meta, onClick: () => this.inspect() }, "\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u043F\u0440\u0438\u043C\u0435\u043D\u0438\u043C\u043E\u0441\u0442\u044C"),
                                React.createElement("button", { className: "btn primary", disabled: s.busy || !s.preview || s.preview.assessment.status !== 'ready', onClick: () => this.create() }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u043F\u0440\u043E\u0432\u0435\u0440\u0435\u043D\u043D\u044B\u0439 \u043F\u043B\u0430\u043D"))),
                        React.createElement("section", { className: "panel stat-design-diagnostic" },
                            React.createElement("header", { className: "panel-head" },
                                React.createElement("div", null,
                                    React.createElement("h3", null, "\u0410\u0443\u0434\u0438\u0442 \u0434\u0438\u0437\u0430\u0439\u043D\u0430"),
                                    React.createElement("p", null, "\u041F\u0440\u043E\u0432\u0435\u0440\u043A\u0430 \u0441\u0442\u0440\u0443\u043A\u0442\u0443\u0440\u044B \u0434\u043E \u0441\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u0447\u0435\u0441\u043A\u043E\u0433\u043E \u0440\u0430\u0441\u0447\u0451\u0442\u0430"))),
                            !s.preview ? React.createElement("div", { className: "panel-empty" },
                                React.createElement(I, { n: "shield", size: 28 }),
                                React.createElement("p", null, "\u0417\u0430\u0434\u0430\u0439\u0442\u0435 \u0440\u043E\u043B\u0438 \u043F\u0435\u0440\u0435\u043C\u0435\u043D\u043D\u044B\u0445 \u0438 \u043D\u0430\u0436\u043C\u0438\u0442\u0435 \u00AB\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u043F\u0440\u0438\u043C\u0435\u043D\u0438\u043C\u043E\u0441\u0442\u044C\u00BB."),
                                React.createElement("p", null, "\u041D\u0438 \u043E\u0434\u0438\u043D \u0442\u0435\u0441\u0442 \u043D\u0435 \u0437\u0430\u043F\u0443\u0441\u043A\u0430\u0435\u0442\u0441\u044F \u0430\u0432\u0442\u043E\u043C\u0430\u0442\u0438\u0447\u0435\u0441\u043A\u0438.")) :
                                React.createElement("div", { className: "stat-design-assessment" },
                                    chip(s.preview.assessment.status === 'ready' ? 'Можно сохранить план' : 'Расчёт заблокирован', s.preview.assessment.status === 'ready' ? 'teal' : 'warning'),
                                    React.createElement("h3", null, s.preview.assessment.method === 'welch_t' ? 'Критерий Уэлча' : 'Парный t-критерий'),
                                    React.createElement("p", null,
                                        "\u041E\u0446\u0435\u043D\u0438\u0432\u0430\u0435\u043C\u043E\u0435 \u0440\u0430\u0437\u043B\u0438\u0447\u0438\u0435: ",
                                        s.preview.assessment.estimand),
                                    React.createElement("div", { className: "stat-design-metrics" },
                                        React.createElement("div", null,
                                            React.createElement("strong", null, s.preview.assessment.n_a),
                                            React.createElement("small", null, "\u0423\u0441\u043B\u043E\u0432\u0438\u0435 A")),
                                        React.createElement("div", null,
                                            React.createElement("strong", null, s.preview.assessment.n_b),
                                            React.createElement("small", null, "\u0423\u0441\u043B\u043E\u0432\u0438\u0435 B")),
                                        React.createElement("div", null,
                                            React.createElement("strong", null, (_a = s.preview.assessment.n_pairs) !== null && _a !== void 0 ? _a : '—'),
                                            React.createElement("small", null, "\u041F\u043E\u043B\u043D\u044B\u0435 \u043F\u0430\u0440\u044B"))),
                                    React.createElement("p", { className: "text-note" },
                                        "\u0418\u0441\u043A\u043B\u044E\u0447\u0435\u043D\u043E \u0438\u0437-\u0437\u0430 \u0438\u0441\u0445\u043E\u0434\u0430: ",
                                        s.preview.assessment.n_invalid_outcome,
                                        "; \u0434\u0440\u0443\u0433\u0438\u0435 \u0443\u0441\u043B\u043E\u0432\u0438\u044F: ",
                                        s.preview.assessment.n_excluded_other_conditions),
                                    s.preview.assessment.problems.map((v, i) => React.createElement("div", { className: "stat-issue critical", key: 'p' + i },
                                        React.createElement(I, { n: "alert", size: 16 }),
                                        v)),
                                    s.preview.assessment.warnings.map((v, i) => React.createElement("div", { className: "stat-issue", key: 'w' + i },
                                        React.createElement(I, { n: "alert", size: 16 }),
                                        v)),
                                    React.createElement("div", { className: "note-strip" },
                                        React.createElement(I, { n: "shield" }),
                                        React.createElement("span", null, "\u0414\u0438\u0430\u0433\u043D\u043E\u0441\u0442\u0438\u043A\u0430 \u043D\u0435 \u0434\u043E\u043A\u0430\u0437\u044B\u0432\u0430\u0435\u0442 \u043F\u0440\u0438\u0447\u0438\u043D\u043D\u043E\u0441\u0442\u044C, \u044D\u043A\u0432\u0438\u0432\u0430\u043B\u0435\u043D\u0442\u043D\u043E\u0441\u0442\u044C, \u043D\u043E\u0440\u043C\u0430\u043B\u044C\u043D\u043E\u0441\u0442\u044C \u0438\u043B\u0438 \u043E\u0442\u0441\u0443\u0442\u0441\u0442\u0432\u0438\u0435 \u0441\u043C\u0435\u0449\u0435\u043D\u0438\u044F."))))),
                    React.createElement("section", { className: "panel" },
                        React.createElement("header", { className: "panel-head" },
                            React.createElement("div", null,
                                React.createElement("h3", null, "\u0417\u0430\u0440\u0435\u0433\u0438\u0441\u0442\u0440\u0438\u0440\u043E\u0432\u0430\u043D\u043D\u044B\u0435 \u043F\u043B\u0430\u043D\u044B \u0438 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u044B"),
                                React.createElement("p", null, "\u0420\u0435\u0432\u0438\u0437\u0438\u0438 \u0441\u043E\u0445\u0440\u0430\u043D\u044F\u044E\u0442\u0441\u044F; \u043F\u0440\u0438 \u0438\u0437\u043C\u0435\u043D\u0435\u043D\u0438\u0438 \u0442\u0430\u0431\u043B\u0438\u0446\u044B \u0440\u0430\u0441\u0447\u0451\u0442 \u043E\u0442\u043C\u0435\u0447\u0430\u0435\u0442\u0441\u044F \u043A\u0430\u043A \u0443\u0441\u0442\u0430\u0440\u0435\u0432\u0448\u0438\u0439"))),
                        !s.plans.length ? React.createElement("div", { className: "panel-empty" }, "\u041F\u043E\u043A\u0430 \u043D\u0435\u0442 \u0441\u043E\u0445\u0440\u0430\u043D\u0451\u043D\u043D\u044B\u0445 \u043F\u043B\u0430\u043D\u043E\u0432") : React.createElement("div", { className: "stat-plan-list" }, s.plans.map((p) => React.createElement("div", { className: "stat-plan", key: p.id },
                            React.createElement("div", null,
                                React.createElement("strong", null, p.spec.title),
                                React.createElement("small", null,
                                    p.spec.design === 'paired' ? 'Парный' : 'Независимые',
                                    " \u00B7 ",
                                    p.spec.outcome,
                                    " \u00B7 v",
                                    p.spec.dataset_version,
                                    " \u00B7 \u043F\u043B\u0430\u043D r",
                                    p.revision),
                                p.stale ? React.createElement("div", { className: "stat-issue" },
                                    React.createElement(I, { n: "alert", size: 14 }),
                                    " \u0418\u0441\u0442\u043E\u0447\u043D\u0438\u043A \u0438\u0437\u043C\u0435\u043D\u0451\u043D: \u0442\u0435\u043A\u0443\u0449\u0430\u044F \u0432\u0435\u0440\u0441\u0438\u044F ",
                                    p.current_dataset_version) : null),
                            React.createElement("div", { className: "stat-plan-actions" },
                                chip(p.stale ? 'Требует проверки' : 'Актуален', p.stale ? 'warning' : 'teal'),
                                React.createElement("button", { className: "btn subtle", onClick: () => this.loadRuns(p.id) }, "\u0420\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u044B"),
                                p.stale ? React.createElement("button", { className: "btn secondary", disabled: s.busy, onClick: () => this.reviseSource(p) },
                                    "\u041F\u0435\u0440\u0435\u0441\u043C\u043E\u0442\u0440\u0435\u0442\u044C v",
                                    p.current_dataset_version) : React.createElement("button", { className: "btn primary", disabled: s.busy, onClick: () => this.execute(p) }, "\u0417\u0430\u043F\u0443\u0441\u0442\u0438\u0442\u044C"))))),
                        s.rebaseReview ? React.createElement("div", { className: "stat-rebase-review" },
                            React.createElement("h3", null, "\u041F\u0440\u043E\u0432\u0435\u0440\u043A\u0430 \u043D\u043E\u0432\u043E\u0439 \u0432\u0435\u0440\u0441\u0438\u0438 \u0438\u0441\u0442\u043E\u0447\u043D\u0438\u043A\u0430"),
                            React.createElement("p", null,
                                "\u041F\u043B\u0430\u043D: ",
                                s.rebaseReview.plan.spec.title,
                                " \u00B7 \u0438\u0441\u0442\u043E\u0447\u043D\u0438\u043A v",
                                s.rebaseReview.preview.spec.dataset_version,
                                ". \u0418\u0437\u043C\u0435\u043D\u0435\u043D\u0438\u0435 \u0440\u0435\u0432\u0438\u0437\u0438\u0438 \u043D\u0435 \u043C\u0435\u043D\u044F\u0435\u0442 \u0438 \u043D\u0435 \u0443\u0434\u0430\u043B\u044F\u0435\u0442 \u0441\u0442\u0430\u0440\u044B\u0435 \u0440\u0430\u0441\u0447\u0451\u0442\u044B."),
                            chip(s.rebaseReview.preview.assessment.status === 'ready' ? 'Структура подходит' : 'Требуется исправление данных', s.rebaseReview.preview.assessment.status === 'ready' ? 'teal' : 'warning'),
                            s.rebaseReview.preview.assessment.problems.map((x, i) => React.createElement("div", { className: "stat-issue critical", key: i }, x)),
                            s.rebaseReview.preview.assessment.warnings.map((x, i) => React.createElement("div", { className: "stat-issue", key: i }, x)),
                            React.createElement("div", { className: "form-actions" },
                                React.createElement("button", { className: "btn subtle", onClick: () => this.setState({ rebaseReview: null }) }, "\u041E\u0442\u043C\u0435\u043D\u0430"),
                                React.createElement("button", { className: "btn primary", disabled: s.busy || s.rebaseReview.preview.assessment.status !== 'ready', onClick: () => this.approveRebase() }, "\u041F\u043E\u0434\u0442\u0432\u0435\u0440\u0434\u0438\u0442\u044C \u043D\u043E\u0432\u0443\u044E \u0440\u0435\u0432\u0438\u0437\u0438\u044E"))) : null,
                        selected ? React.createElement("div", { className: "stat-runs" },
                            React.createElement("h3", null,
                                "\u0418\u0441\u0442\u043E\u0440\u0438\u044F \u0432\u044B\u0447\u0438\u0441\u043B\u0435\u043D\u0438\u0439: ",
                                selected.spec.title),
                            !s.runs.length ? React.createElement("p", { className: "text-note" }, "\u0420\u0430\u0441\u0447\u0451\u0442\u043E\u0432 \u0435\u0449\u0451 \u043D\u0435\u0442") : s.runs.map((r) => { var _a; return React.createElement("div", { className: "stat-result", key: r.id },
                                React.createElement("div", { className: "row-between" },
                                    React.createElement("strong", null,
                                        "\u0417\u0430\u043F\u0443\u0441\u043A ", (_a = r.created_at) === null || _a === void 0 ? void 0 :
                                        _a.slice(0, 16),
                                        " \u00B7 \u0440\u0435\u0432\u0438\u0437\u0438\u044F ",
                                        r.plan_revision),
                                    chip(r.stale ? 'Устаревший результат' : 'Актуален', r.stale ? 'warning' : 'teal')),
                                React.createElement("div", { className: "stat-design-metrics" },
                                    React.createElement("div", null,
                                        React.createElement("strong", null, fmt(r.result.result.difference_b_minus_a)),
                                        React.createElement("small", null, "\u0420\u0430\u0437\u043D\u043E\u0441\u0442\u044C B \u2212 A")),
                                    React.createElement("div", null,
                                        React.createElement("strong", null, pFmt(r.result.result.p_value)),
                                        React.createElement("small", null, "p (\u0434\u0432\u0443\u0441\u0442\u043E\u0440\u043E\u043D\u043D\u0435\u0435)")),
                                    React.createElement("div", null,
                                        React.createElement("strong", null, fmt(r.result.result.effect_size)),
                                        React.createElement("small", null, r.result.result.effect_size_name))),
                                React.createElement("p", null,
                                    "\u0414\u0418 ",
                                    Math.round(r.result.result.confidence_level * 100),
                                    "%: [",
                                    fmt(r.result.result.ci_low),
                                    "; ",
                                    fmt(r.result.result.ci_high),
                                    "]"),
                                React.createElement("p", { className: "text-note" }, r.result.result.interpretation_guard)); })) : null)));
    }
}
/* Research Core 2.1: project-level scientific protocols and provenance graph.
   This panel uses the real API and never simulates statistical execution. */
class ResearchCoreView extends React.Component {
    constructor(props) {
        super(props);
        this.state = {
            programs: [], detail: null, selected: '', busy: false, error: '', notice: '', tab: 'protocol', newName: '', newQuestion: '',
            name: '', question: '', objective: '', design: 'observational', protocol: { population: '', inclusion: '', exclusion: '', outcomes: '', methods: '', limitations: '', notes: '' },
            hcode: 'H1', hstatement: '', houtcome: '', hrule: '', hnotes: '',
            dataId: '', kind: 'dataset', refId: '', role: 'source', hypothesisId: '', label: '', artifacts: [],
            manifestTitle: 'Контрольная версия протокола', history: [], manifestView: null,
        };
    }
    componentDidMount() { this.reload(); }
    componentDidUpdate(old) { if (old.projectId !== this.props.projectId) {
        this.setState({ selected: '', detail: null }, () => this.reload());
    } }
    base() { return u(this.props.projectId, undefined, '/research'); }
    async perform(task, success = '') { this.setState({ busy: true, error: '', notice: '' }); try {
        const res = await task();
        this.setState({ busy: false, notice: success });
        return res;
    }
    catch (e) {
        this.setState({ busy: false, error: e.message || String(e) });
        return null;
    } }
    async reload(id) {
        var _a;
        const programs = await this.perform(() => api(this.base()));
        if (!programs)
            return;
        const selected = id || this.state.selected || ((_a = programs.programs[0]) === null || _a === void 0 ? void 0 : _a.id) || '';
        this.setState({ programs: programs.programs, selected });
        if (selected && programs.programs.some((p) => p.id === selected))
            await this.load(selected);
        else
            this.setState({ detail: null });
    }
    async load(id) {
        const detail = await this.perform(() => api(this.base() + '/' + id));
        if (!detail)
            return;
        const p = detail.program;
        this.setState({ selected: id, detail, name: p.name, question: p.question, objective: p.objective, design: p.design, protocol: p.protocol, manifestView: null });
    }
    async create() {
        const name = this.state.newName, question = this.state.newQuestion;
        if (!name.trim() || !question.trim()) {
            this.setState({ error: 'Укажите название исследования и научный вопрос' });
            return;
        }
        const r = await this.perform(() => api(this.base(), 'POST', { name, question, objective: '', design: 'observational', protocol: {} }), 'Исследование создано');
        if (r) {
            this.setState({ newName: '', newQuestion: '' });
            await this.reload(r.program.id);
        }
    }
    async saveProtocol() {
        const { selected, detail, name, question, objective, design, protocol } = this.state;
        const result = await this.perform(() => api(this.base() + '/' + selected + '/protocol', 'PUT', {
            expected_revision: detail.program.revision, spec: { name, question, objective, design, protocol }
        }), 'Новая ревизия протокола сохранена');
        if (result) {
            await this.reload(selected);
        }
    }
    async addHypothesis() {
        const s = this.state;
        const result = await this.perform(() => api(this.base() + '/' + s.selected + '/hypotheses', 'POST', {
            code: s.hcode, statement: s.hstatement, primary_outcome: s.houtcome, decision_rule: s.hrule, notes: s.hnotes, state: 'planned'
        }), 'Гипотеза сохранена');
        if (result) {
            this.setState({ hcode: 'H' + (s.detail.hypotheses.length + 2), hstatement: '', houtcome: '', hrule: '', hnotes: '' });
            await this.reload(s.selected);
        }
    }
    async changeHypothesis(h, state) {
        const result = await this.perform(() => api(this.base() + '/' + this.state.selected + '/hypotheses/' + h.id, 'PUT', {
            expected_revision: h.revision, spec: { ...h.spec, state }
        }), 'Этап гипотезы изменён');
        if (result)
            await this.reload(this.state.selected);
    }
    async changeData(id, kind = 'dataset') {
        var _a;
        this.setState({ dataId: id, kind, refId: kind === 'dataset' ? id : '', artifacts: [] });
        if (!id || kind === 'dataset')
            return;
        const paths = { group: 'groups', report: 'reports', paired: 'paired', repeated: 'repeated' };
        const r = await this.perform(() => api(u(this.props.projectId, id) + '/' + paths[kind]));
        if (!r)
            return;
        const values = (r.groups || r.reports || r.runs || []).filter((x) => !x.stale);
        this.setState({ artifacts: values, refId: ((_a = values[0]) === null || _a === void 0 ? void 0 : _a.id) || '' });
    }
    async addEvidence() {
        const s = this.state;
        const result = await this.perform(() => api(this.base() + '/' + s.selected + '/evidence', 'POST', {
            dataset_id: s.dataId, kind: s.kind, ref_id: s.kind === 'dataset' ? s.dataId : s.refId,
            hypothesis_id: s.hypothesisId || null, role: s.role, label: s.label
        }), 'Материал добавлен с фиксацией версии данных');
        if (result) {
            this.setState({ label: '' });
            await this.reload(s.selected);
        }
    }
    async removeEvidence(id) {
        const result = await this.perform(() => api(this.base() + '/' + this.state.selected + '/evidence/' + id, 'DELETE'), 'Связь удалена');
        if (result)
            await this.reload(this.state.selected);
    }
    async freeze() {
        const result = await this.perform(() => api(this.base() + '/' + this.state.selected + '/manifests', 'POST', { title: this.state.manifestTitle }), 'Неизменяемый паспорт плана создан');
        if (result)
            await this.reload(this.state.selected);
    }
    async viewManifest(id) { const result = await this.perform(() => api(this.base() + '/' + this.state.selected + '/manifests/' + id)); if (result)
        this.setState({ manifestView: result }); }
    async loadHistory() { const result = await this.perform(() => api(this.base() + '/' + this.state.selected + '/history')); if (result)
        this.setState({ history: result.revisions }); }
    selectTab(tab) { this.setState({ tab }); if (tab === 'history')
        this.loadHistory(); }
    input(label, value, change, long = false, placeholder = '') {
        return React.createElement("label", { className: "field" },
            React.createElement("span", null, label),
            long ? React.createElement("textarea", { rows: 3, value: value, placeholder: placeholder, onChange: (e) => change(e.target.value) }) : React.createElement("input", { value: value, placeholder: placeholder, onChange: (e) => change(e.target.value) }));
    }
    render() {
        var _a, _b, _c;
        const s = this.state;
        const d = s.detail, p = d === null || d === void 0 ? void 0 : d.program;
        const inputEvidence = ((d === null || d === void 0 ? void 0 : d.evidence) || []).filter((e) => e.role === 'source' || e.role === 'cohort');
        const resultEvidence = ((d === null || d === void 0 ? void 0 : d.evidence) || []).filter((e) => e.role !== 'source' && e.role !== 'cohort');
        return React.createElement("div", { className: "research-core" },
            s.error ? React.createElement("div", { className: "toast error", role: "alert" },
                React.createElement(I, { n: "alert" }),
                React.createElement("span", null, s.error),
                React.createElement("button", { onClick: () => this.setState({ error: '' }) }, "\u00D7")) : null,
            s.notice ? React.createElement("div", { className: "toast success" },
                React.createElement(I, { n: "check" }),
                React.createElement("span", null, s.notice)) : null,
            React.createElement("div", { className: "research-hero" },
                React.createElement("div", null,
                    React.createElement("span", { className: "eyebrow" }, "RESEARCH CORE \u00B7 2.1"),
                    React.createElement("h2", null, "\u0418\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u0442\u0435\u043B\u044C\u0441\u043A\u0438\u0435 \u043F\u0440\u043E\u0433\u0440\u0430\u043C\u043C\u044B"),
                    React.createElement("p", null, "\u041F\u0440\u043E\u0442\u043E\u043A\u043E\u043B \u2192 \u0433\u0438\u043F\u043E\u0442\u0435\u0437\u044B \u2192 \u043F\u043E\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0451\u043D\u043D\u044B\u0435 \u0438\u0441\u0442\u043E\u0447\u043D\u0438\u043A\u0438 \u2192 \u0444\u0438\u043A\u0441\u0438\u0440\u043E\u0432\u0430\u043D\u043D\u044B\u0435 \u0432\u0435\u0440\u0441\u0438\u0438 \u043D\u0430\u0443\u0447\u043D\u043E\u0433\u043E \u043F\u043B\u0430\u043D\u0430.")),
                React.createElement("div", { className: "research-hero-tag" },
                    React.createElement(I, { n: "shield", size: 17 }),
                    " \u041F\u0440\u043E\u0432\u0435\u0440\u044F\u0435\u043C\u044B\u0435 \u0437\u0430\u0432\u0438\u0441\u0438\u043C\u043E\u0441\u0442\u0438")),
            React.createElement("div", { className: "research-layout" },
                React.createElement("section", { className: "panel research-list" },
                    React.createElement("header", { className: "panel-head" },
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u041C\u043E\u0438 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u044F"),
                            React.createElement("p", null,
                                s.programs.length,
                                " \u0432 \u043F\u0440\u043E\u0435\u043A\u0442\u0435"))),
                    s.programs.map((r) => React.createElement("button", { className: 'research-study-link ' + (s.selected === r.id ? 'active' : ''), onClick: () => this.load(r.id), key: r.id },
                        React.createElement(I, { n: "studies", size: 18 }),
                        React.createElement("span", null,
                            React.createElement("strong", null, r.name),
                            React.createElement("small", null,
                                r.design,
                                " \u00B7 \u0440\u0435\u0432\u0438\u0437\u0438\u044F ",
                                r.revision)),
                        React.createElement(I, { n: "chevron", size: 14 }))),
                    React.createElement("div", { className: "research-create" },
                        React.createElement("strong", null, "\u041D\u043E\u0432\u043E\u0435 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u0435"),
                        this.input('Название', s.newName, (v) => this.setState({ newName: v }), false, 'Пилотное исследование'),
                        this.input('Научный вопрос', s.newQuestion, (v) => this.setState({ newQuestion: v }), true, 'Что именно мы хотим установить?'),
                        React.createElement("button", { className: "btn primary", disabled: s.busy || !s.newName.trim() || !s.newQuestion.trim(), onClick: () => this.create() },
                            React.createElement(I, { n: "plus", size: 15 }),
                            " \u0421\u043E\u0437\u0434\u0430\u0442\u044C \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u0435"))),
                React.createElement("div", { className: "research-main" }, !p ? React.createElement("div", { className: "empty-card" },
                    React.createElement(I, { n: "studies", size: 34 }),
                    React.createElement("h2", null, "\u041E\u0442 \u043D\u0430\u0443\u0447\u043D\u043E\u0433\u043E \u0432\u043E\u043F\u0440\u043E\u0441\u0430 \u043A \u0434\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C\u0441\u0442\u0432\u0430\u043C"),
                    React.createElement("p", null, "\u0421\u043E\u0437\u0434\u0430\u0439\u0442\u0435 \u043F\u0435\u0440\u0432\u043E\u0435 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u0435. \u0412 \u043E\u0442\u043B\u0438\u0447\u0438\u0435 \u043E\u0442 \u043E\u0431\u044B\u0447\u043D\u043E\u0439 \u043A\u0430\u0440\u0442\u043E\u0447\u043A\u0438 \u044D\u0442\u043E \u043E\u0442\u0434\u0435\u043B\u044C\u043D\u044B\u0439 \u0432\u0435\u0440\u0441\u0438\u043E\u043D\u0438\u0440\u0443\u0435\u043C\u044B\u0439 \u043E\u0431\u044A\u0435\u043A\u0442, \u043E\u0431\u044A\u0435\u0434\u0438\u043D\u044F\u044E\u0449\u0438\u0439 \u043D\u0435\u0441\u043A\u043E\u043B\u044C\u043A\u043E \u0442\u0430\u0431\u043B\u0438\u0446, \u0433\u0438\u043F\u043E\u0442\u0435\u0437 \u0438 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u043E\u0432.")) : React.createElement("div", { className: "research-program-content" },
                    React.createElement("div", { className: "research-summary" },
                        React.createElement("div", null,
                            React.createElement("span", { className: "eyebrow" },
                                "\u041F\u0420\u041E\u0422\u041E\u041A\u041E\u041B \u00B7 \u0420\u0415\u0412\u0418\u0417\u0418\u042F ",
                                p.revision),
                            React.createElement("h2", null, p.name),
                            React.createElement("p", null, p.question)),
                        React.createElement("div", null, (d.stale_evidence || d.stale_workflows) ? chip('Связи требуют проверки: ' + (d.stale_evidence + (d.stale_workflows || 0)), 'warning') : chip('Источники актуальны', 'teal'))),
                    React.createElement("div", { className: "research-metrics" },
                        React.createElement("div", null,
                            React.createElement("strong", null, d.hypotheses.length),
                            React.createElement("small", null, "\u0413\u0438\u043F\u043E\u0442\u0435\u0437")),
                        React.createElement("div", null,
                            React.createElement("strong", null, d.evidence.length),
                            React.createElement("small", null, "\u041F\u0440\u0438\u0432\u044F\u0437\u0430\u043D\u043D\u044B\u0445 \u043C\u0430\u0442\u0435\u0440\u0438\u0430\u043B\u043E\u0432")),
                        React.createElement("div", null,
                            React.createElement("strong", null, d.manifests.length),
                            React.createElement("small", null, "\u0421\u043D\u0438\u043C\u043A\u043E\u0432 \u043F\u043B\u0430\u043D\u0430"))),
                    React.createElement("div", { className: "research-tabs", role: "tablist" }, [['protocol', 'Протокол'], ['hypotheses', 'Гипотезы'], ['evidence', 'Материалы'], ['graph', 'Карта исследования'], ['history', 'История']].map(([key, label]) => React.createElement("button", { key: key, role: "tab", "aria-selected": s.tab === key, className: s.tab === key ? 'active' : '', onClick: () => this.selectTab(key) }, label))),
                    s.tab === 'protocol' ? React.createElement("section", { className: "panel" },
                        React.createElement("header", { className: "panel-head" },
                            React.createElement("div", null,
                                React.createElement("h3", null, "\u041F\u0440\u043E\u0442\u043E\u043A\u043E\u043B \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u044F"),
                                React.createElement("p", null, "\u0421\u043E\u0434\u0435\u0440\u0436\u0430\u043D\u0438\u0435 \u0438 \u043C\u0435\u0442\u043E\u0434\u043E\u043B\u043E\u0433\u0438\u044F \u0441\u043E\u0445\u0440\u0430\u043D\u044F\u044E\u0442\u0441\u044F \u043F\u043E \u0440\u0435\u0432\u0438\u0437\u0438\u044F\u043C, \u0431\u0435\u0437 \u0443\u0434\u0430\u043B\u0435\u043D\u0438\u044F \u043F\u0440\u0435\u0434\u044B\u0434\u0443\u0449\u0438\u0445 \u0432\u0435\u0440\u0441\u0438\u0439")),
                            chip('v' + p.revision)),
                        React.createElement("div", { className: "form-grid two" },
                            this.input('Название', s.name, (v) => this.setState({ name: v })),
                            React.createElement("label", { className: "field" },
                                React.createElement("span", null, "\u0414\u0438\u0437\u0430\u0439\u043D \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u044F"),
                                React.createElement("select", { value: s.design, onChange: (e) => this.setState({ design: e.target.value }) }, [['observational', 'Наблюдательное'], ['experimental', 'Экспериментальное'], ['longitudinal', 'Продольное'], ['cross_sectional', 'Поперечное'], ['exploratory', 'Разведочное']].map(([value, label]) => React.createElement("option", { key: value, value: value }, label))))),
                        this.input('Научный вопрос', s.question, (v) => this.setState({ question: v }), true),
                        this.input('Цель', s.objective, (v) => this.setState({ objective: v }), true),
                        [['population', 'Популяция и единица наблюдения'], ['inclusion', 'Критерии включения'], ['exclusion', 'Критерии исключения'], ['outcomes', 'Первичные и вторичные показатели'], ['methods', 'План анализа / статистические методы'], ['limitations', 'Ограничения и смещения'], ['notes', 'Примечания']].map(([key, label]) => React.createElement("div", { key: key }, this.input(label, s.protocol[key] || '', v => this.setState({ protocol: { ...s.protocol, [key]: v } }), true))),
                        React.createElement("div", { className: "form-actions" },
                            React.createElement("button", { className: "btn primary", disabled: s.busy, onClick: () => this.saveProtocol() }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u043D\u043E\u0432\u0443\u044E \u0440\u0435\u0432\u0438\u0437\u0438\u044E"))) : null,
                    s.tab === 'hypotheses' ? React.createElement("div", { className: "research-stack" },
                        React.createElement("section", { className: "panel" },
                            React.createElement("header", { className: "panel-head" },
                                React.createElement("div", null,
                                    React.createElement("h3", null, "\u0417\u0430\u0440\u0435\u0433\u0438\u0441\u0442\u0440\u0438\u0440\u043E\u0432\u0430\u0442\u044C \u0433\u0438\u043F\u043E\u0442\u0435\u0437\u0443"),
                                    React.createElement("p", null, "\u0417\u0430\u0444\u0438\u043A\u0441\u0438\u0440\u0443\u0439\u0442\u0435 \u0432\u043E\u043F\u0440\u043E\u0441 \u0438 \u043F\u0440\u0430\u0432\u0438\u043B\u043E \u0438\u043D\u0442\u0435\u0440\u043F\u0440\u0435\u0442\u0430\u0446\u0438\u0438 \u0434\u043E \u0437\u0430\u043F\u0443\u0441\u043A\u0430 \u0430\u043D\u0430\u043B\u0438\u0437\u0430"))),
                            React.createElement("div", { className: "form-grid two" },
                                this.input('Код (H1, H2...)', s.hcode, v => this.setState({ hcode: v })),
                                this.input('Первичный показатель', s.houtcome, v => this.setState({ houtcome: v }))),
                            this.input('Проверяемое утверждение', s.hstatement, v => this.setState({ hstatement: v }), true),
                            this.input('Правило интерпретации', s.hrule, v => this.setState({ hrule: v }), true),
                            React.createElement("button", { className: "btn primary", disabled: s.busy || !s.hstatement.trim(), onClick: () => this.addHypothesis() }, "\u0414\u043E\u0431\u0430\u0432\u0438\u0442\u044C \u0433\u0438\u043F\u043E\u0442\u0435\u0437\u0443")),
                        React.createElement("section", { className: "panel" },
                            React.createElement("header", { className: "panel-head" },
                                React.createElement("div", null,
                                    React.createElement("h3", null, "\u0413\u0438\u043F\u043E\u0442\u0435\u0437\u044B \u043F\u0440\u043E\u0433\u0440\u0430\u043C\u043C\u044B"),
                                    React.createElement("p", null, "\u042D\u0442\u0430\u043F \u043C\u0435\u043D\u044F\u0435\u0442\u0441\u044F \u043E\u0442\u0434\u0435\u043B\u044C\u043D\u043E \u043E\u0442 \u0432\u0435\u0440\u0441\u0438\u0438 \u0438\u0441\u0445\u043E\u0434\u043D\u044B\u0445 \u0434\u0430\u043D\u043D\u044B\u0445"))),
                            d.hypotheses.length ? d.hypotheses.map((h) => React.createElement("div", { className: "research-hypothesis", key: h.id },
                                React.createElement("div", null,
                                    React.createElement("strong", null,
                                        h.spec.code,
                                        " \u00B7 ",
                                        h.spec.statement),
                                    React.createElement("small", null,
                                        "\u041F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C: ",
                                        h.spec.primary_outcome || 'не указан',
                                        " \u00B7 \u0440\u0435\u0432\u0438\u0437\u0438\u044F ",
                                        h.revision),
                                    React.createElement("p", null, h.spec.decision_rule || 'Правило интерпретации не задано')),
                                React.createElement("select", { "aria-label": 'Этап ' + h.spec.code, value: h.spec.state, onChange: (e) => { const value = e.target.value; this.changeHypothesis(h, value); } },
                                    React.createElement("option", { value: "planned" }, "\u0417\u0430\u043F\u043B\u0430\u043D\u0438\u0440\u043E\u0432\u0430\u043D\u0430"),
                                    React.createElement("option", { value: "in_progress" }, "\u0410\u043D\u0430\u043B\u0438\u0437\u0438\u0440\u0443\u0435\u0442\u0441\u044F"),
                                    React.createElement("option", { value: "review" }, "\u041F\u0440\u043E\u0432\u0435\u0440\u044F\u0435\u0442\u0441\u044F"),
                                    React.createElement("option", { value: "completed" }, "\u0417\u0430\u0432\u0435\u0440\u0448\u0435\u043D\u0430")))) : React.createElement("div", { className: "panel-empty" }, "\u0413\u0438\u043F\u043E\u0442\u0435\u0437 \u043F\u043E\u043A\u0430 \u043D\u0435\u0442"))) : null,
                    s.tab === 'evidence' ? React.createElement("div", { className: "research-stack" },
                        React.createElement("section", { className: "panel" },
                            React.createElement("header", { className: "panel-head" },
                                React.createElement("div", null,
                                    React.createElement("h3", null, "\u041F\u0440\u0438\u0432\u044F\u0437\u0430\u0442\u044C \u043C\u0430\u0442\u0435\u0440\u0438\u0430\u043B"),
                                    React.createElement("p", null, "\u0421\u0441\u044B\u043B\u043A\u0438 \u0444\u0438\u043A\u0441\u0438\u0440\u0443\u044E\u0442 \u0438\u0441\u0442\u043E\u0447\u043D\u0438\u043A \u0438 \u0432\u0435\u0440\u0441\u0438\u044E \u0434\u0430\u043D\u043D\u044B\u0445; \u0441\u0442\u0430\u0440\u044B\u0435 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u044B \u043D\u0435 \u0441\u0447\u0438\u0442\u0430\u044E\u0442\u0441\u044F \u0430\u043A\u0442\u0443\u0430\u043B\u044C\u043D\u044B\u043C\u0438"))),
                            React.createElement("div", { className: "form-grid two" },
                                React.createElement("label", { className: "field" },
                                    React.createElement("span", null, "\u0418\u0441\u0445\u043E\u0434\u043D\u0430\u044F \u0442\u0430\u0431\u043B\u0438\u0446\u0430"),
                                    React.createElement("select", { value: s.dataId, onChange: (e) => this.changeData(e.target.value, s.kind) },
                                        React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u0442\u0430\u0431\u043B\u0438\u0446\u0443"),
                                        this.props.datasets.map(x => React.createElement("option", { key: x.id, value: x.id },
                                            x.name,
                                            " \u00B7 v",
                                            x.current_version)))),
                                React.createElement("label", { className: "field" },
                                    React.createElement("span", null, "\u0422\u0438\u043F \u043C\u0430\u0442\u0435\u0440\u0438\u0430\u043B\u0430"),
                                    React.createElement("select", { value: s.kind, onChange: (e) => this.changeData(s.dataId, e.target.value) },
                                        React.createElement("option", { value: "dataset" }, "\u041D\u0430\u0431\u043E\u0440 \u0434\u0430\u043D\u043D\u044B\u0445"),
                                        React.createElement("option", { value: "group" }, "\u0412\u044B\u0431\u043E\u0440\u043A\u0430 / \u0433\u0440\u0443\u043F\u043F\u0430"),
                                        React.createElement("option", { value: "report" }, "\u0421\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u0447\u0435\u0441\u043A\u0438\u0439 \u043E\u0442\u0447\u0451\u0442"),
                                        React.createElement("option", { value: "paired" }, "\u041F\u0430\u0440\u043D\u044B\u0439 \u0430\u043D\u0430\u043B\u0438\u0437"),
                                        React.createElement("option", { value: "repeated" }, "\u0410\u043D\u0430\u043B\u0438\u0437 \u0432\u0438\u0437\u0438\u0442\u043E\u0432 3+"))),
                                s.kind !== 'dataset' ? React.createElement("label", { className: "field" },
                                    React.createElement("span", null, "\u0421\u043E\u0445\u0440\u0430\u043D\u0451\u043D\u043D\u044B\u0439 \u043E\u0431\u044A\u0435\u043A\u0442"),
                                    React.createElement("select", { value: s.refId, onChange: (e) => this.setState({ refId: e.target.value }) },
                                        React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u043E\u0431\u044A\u0435\u043A\u0442"),
                                        s.artifacts.map((r) => { var _a, _b; return React.createElement("option", { key: r.id, value: r.id }, ((_a = r.spec) === null || _a === void 0 ? void 0 : _a.name) || r.title || ((_b = r.plan) === null || _b === void 0 ? void 0 : _b.outcome) || r.id.slice(0, 8)); }))) : null,
                                React.createElement("label", { className: "field" },
                                    React.createElement("span", null, "\u0421\u0432\u044F\u0437\u0430\u0442\u044C \u0441 \u0433\u0438\u043F\u043E\u0442\u0435\u0437\u043E\u0439"),
                                    React.createElement("select", { value: s.hypothesisId, onChange: (e) => this.setState({ hypothesisId: e.target.value }) },
                                        React.createElement("option", { value: "" }, "\u0418\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u0435 \u0432 \u0446\u0435\u043B\u043E\u043C"),
                                        d.hypotheses.map((h) => React.createElement("option", { key: h.id, value: h.id }, h.spec.code)))),
                                React.createElement("label", { className: "field" },
                                    React.createElement("span", null, "\u0420\u043E\u043B\u044C \u043C\u0430\u0442\u0435\u0440\u0438\u0430\u043B\u0430"),
                                    React.createElement("select", { value: s.role, onChange: (e) => this.setState({ role: e.target.value }) },
                                        React.createElement("option", { value: "source" }, "\u0418\u0441\u0445\u043E\u0434\u043D\u044B\u0439 \u0438\u0441\u0442\u043E\u0447\u043D\u0438\u043A"),
                                        React.createElement("option", { value: "cohort" }, "\u0412\u044B\u0431\u043E\u0440\u043A\u0430"),
                                        React.createElement("option", { value: "primary_result" }, "\u041E\u0441\u043D\u043E\u0432\u043D\u043E\u0439 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442"),
                                        React.createElement("option", { value: "secondary_result" }, "\u0414\u043E\u043F\u043E\u043B\u043D\u0438\u0442\u0435\u043B\u044C\u043D\u044B\u0439 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442"),
                                        React.createElement("option", { value: "supporting" }, "\u041F\u043E\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0430\u044E\u0449\u0438\u0439 \u043C\u0430\u0442\u0435\u0440\u0438\u0430\u043B"))),
                                this.input('Описание', s.label, v => this.setState({ label: v }), false, 'Например, исходная стабилометрия')),
                            React.createElement("button", { className: "btn primary", disabled: s.busy || !s.dataId || (s.kind !== 'dataset' && !s.refId), onClick: () => this.addEvidence() }, "\u0414\u043E\u0431\u0430\u0432\u0438\u0442\u044C \u0441\u0432\u044F\u0437\u044C")),
                        React.createElement("section", { className: "panel" },
                            React.createElement("header", { className: "panel-head" },
                                React.createElement("div", null,
                                    React.createElement("h3", null, "\u0411\u0438\u0431\u043B\u0438\u043E\u0442\u0435\u043A\u0430 \u0434\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C\u0441\u0442\u0432 \u0438 \u043C\u0430\u0442\u0435\u0440\u0438\u0430\u043B\u043E\u0432"),
                                    React.createElement("p", null,
                                        d.evidence.length,
                                        " \u0441\u0441\u044B\u043B\u043E\u043A, ",
                                        d.stale_evidence,
                                        " \u0442\u0440\u0435\u0431\u0443\u044E\u0442 \u043F\u0435\u0440\u0435\u0441\u043C\u043E\u0442\u0440\u0430"))),
                            d.evidence.length ? d.evidence.map((e) => React.createElement("div", { className: "research-evidence", key: e.id },
                                React.createElement("div", { className: "research-evidence-icon" },
                                    React.createElement(I, { n: e.kind === 'dataset' ? 'data' : e.kind === 'group' ? 'groups' : 'reports', size: 18 })),
                                React.createElement("div", null,
                                    React.createElement("strong", null, e.label || { dataset: 'Набор данных', group: 'Группа', report: 'Отчёт', paired: 'Парный анализ', repeated: 'Анализ повторных визитов' }[e.kind]),
                                    React.createElement("small", null,
                                        e.kind,
                                        " \u00B7 \u0432\u0435\u0440\u0441\u0438\u044F ",
                                        e.source_version,
                                        " \u00B7 ",
                                        e.role,
                                        e.hypothesis_id ? ' · гипотеза' : ''),
                                    e.stale ? React.createElement("p", { className: "research-warning" }, e.reason) : null),
                                e.stale ? chip('Устарел', 'warning') : chip('Актуален', 'teal'),
                                React.createElement("button", { className: "icon-btn", title: "\u0423\u0434\u0430\u043B\u0438\u0442\u044C \u0441\u0432\u044F\u0437\u044C", onClick: () => this.removeEvidence(e.id) },
                                    React.createElement(I, { n: "close", size: 15 })))) : React.createElement("div", { className: "panel-empty" }, "\u041F\u0440\u0438\u043A\u0440\u0435\u043F\u0438\u0442\u0435 \u0438\u0441\u0442\u043E\u0447\u043D\u0438\u043A \u0438\u043B\u0438 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442 \u2014 \u0441\u0432\u044F\u0437\u044C \u0431\u0443\u0434\u0435\u0442 \u043E\u0442\u0441\u043B\u0435\u0436\u0438\u0432\u0430\u0442\u044C\u0441\u044F \u043F\u0440\u0438 \u0438\u0437\u043C\u0435\u043D\u0435\u043D\u0438\u0438 \u0434\u0430\u043D\u043D\u044B\u0445"))) : null,
                    s.tab === 'graph' ? React.createElement("div", { className: "research-stack" },
                        React.createElement("section", { className: "panel" },
                            React.createElement("header", { className: "panel-head" },
                                React.createElement("div", null,
                                    React.createElement("h3", null, "\u041A\u0430\u0440\u0442\u0430 \u0437\u0430\u0432\u0438\u0441\u0438\u043C\u043E\u0441\u0442\u0435\u0439 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u044F"),
                                    React.createElement("p", null, "\u0420\u0430\u0431\u043E\u0447\u0435\u0435 \u043F\u0440\u0435\u0434\u0441\u0442\u0430\u0432\u043B\u0435\u043D\u0438\u0435 \u0441\u0432\u044F\u0437\u0435\u0439, \u043D\u0435 \u0438\u0441\u043F\u043E\u043B\u043D\u044F\u0435\u043C\u044B\u0439 \u043A\u043E\u043D\u0441\u0442\u0440\u0443\u043A\u0442\u043E\u0440 Workflow"))),
                            React.createElement("div", { className: "research-graph" },
                                React.createElement("div", { className: "research-graph-node protocol" },
                                    React.createElement("small", null,
                                        "\u041F\u041B\u0410\u041D \u00B7 v",
                                        p.revision),
                                    React.createElement("strong", null, p.name)),
                                React.createElement("div", { className: "research-graph-connector" }),
                                React.createElement("div", { className: "research-graph-row" }, inputEvidence.length ? inputEvidence.map((e) => React.createElement("div", { className: 'research-graph-node ' + (e.stale ? 'stale' : 'source'), key: e.id },
                                    React.createElement("small", null,
                                        e.kind,
                                        " \u00B7 \u0438\u0441\u0442\u043E\u0447\u043D\u0438\u043A v",
                                        e.source_version),
                                    React.createElement("strong", null, e.label || e.ref_id.slice(0, 8)),
                                    e.stale ? React.createElement("em", null, e.reason) : null)) : React.createElement("div", { className: "research-graph-node placeholder" }, "\u0414\u0430\u043D\u043D\u044B\u0435 \u0438 \u0432\u044B\u0431\u043E\u0440\u043A\u0438 \u043F\u043E\u043A\u0430 \u043D\u0435 \u0441\u0432\u044F\u0437\u0430\u043D\u044B")),
                                React.createElement("div", { className: "research-graph-connector" }),
                                React.createElement("div", { className: "research-graph-row" }, d.hypotheses.length ? d.hypotheses.map((h) => React.createElement("div", { className: "research-graph-node hypothesis", key: h.id },
                                    React.createElement("small", null,
                                        h.spec.code,
                                        " \u00B7 \u0440\u0435\u0432\u0438\u0437\u0438\u044F ",
                                        h.revision),
                                    React.createElement("strong", null, h.spec.statement))) : React.createElement("div", { className: "research-graph-node placeholder" }, "\u0414\u043E\u0431\u0430\u0432\u044C\u0442\u0435 \u0433\u0438\u043F\u043E\u0442\u0435\u0437\u044B")),
                                React.createElement("div", { className: "research-graph-connector" }),
                                React.createElement("div", { className: "research-graph-row" }, ((_a = d.design_plans) === null || _a === void 0 ? void 0 : _a.length) ? d.design_plans.map((p) => React.createElement("div", { className: 'research-graph-node ' + (p.stale ? 'stale' : 'source'), key: p.id },
                                    React.createElement("small", null,
                                        "\u0421\u0422\u0410\u0422\u0418\u0421\u0422\u0418\u0427\u0415\u0421\u041A\u0418\u0419 \u041F\u041B\u0410\u041D \u00B7 r",
                                        p.revision,
                                        " \u00B7 \u0438\u0441\u0442\u043E\u0447\u043D\u0438\u043A v",
                                        p.source_version),
                                    React.createElement("strong", null, p.title),
                                    React.createElement("em", null,
                                        p.method,
                                        p.stale ? ' · требует проверки' : ''))) : React.createElement("div", { className: "research-graph-node placeholder" }, "\u0421\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u0447\u0435\u0441\u043A\u0438\u0445 \u043F\u043B\u0430\u043D\u043E\u0432 \u043F\u043E\u043A\u0430 \u043D\u0435\u0442")),
                                ((_b = d.workflows) === null || _b === void 0 ? void 0 : _b.length) ? React.createElement("div", { className: "research-workflow-branch" },
                                    React.createElement("div", { className: "research-graph-connector" }),
                                    React.createElement("div", { className: "research-graph-row" }, d.workflows.map((w) => React.createElement("div", { className: 'research-graph-node ' + (w.stale ? 'stale' : 'source'), key: w.id },
                                        React.createElement("small", null,
                                            "WORKFLOW \u00B7 \u0440\u0435\u0432\u0438\u0437\u0438\u044F ",
                                            w.revision),
                                        React.createElement("strong", null, w.name),
                                        React.createElement("em", null,
                                            w.sources.length,
                                            " \u0438\u0441\u0442\u043E\u0447\u043D\u0438\u043A\u043E\u0432",
                                            w.stale ? ' · требуется пересмотр' : ''))))) : null,
                                React.createElement("div", { className: "research-graph-connector" }),
                                React.createElement("div", { className: "research-graph-row" }, resultEvidence.length ? resultEvidence.map((e) => React.createElement("div", { className: 'research-graph-node ' + (e.stale ? 'stale' : 'source'), key: e.id },
                                    React.createElement("small", null,
                                        e.kind,
                                        " \u00B7 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442 v",
                                        e.source_version),
                                    React.createElement("strong", null, e.label || e.ref_id.slice(0, 8)),
                                    e.stale ? React.createElement("em", null, e.reason) : null)) : React.createElement("div", { className: "research-graph-node placeholder" }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0451\u043D\u043D\u044B\u0435 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u044B \u0435\u0449\u0451 \u043D\u0435 \u043F\u0440\u0438\u043A\u0440\u0435\u043F\u043B\u0435\u043D\u044B"))),
                            React.createElement("div", { className: "note-strip" },
                                React.createElement(I, { n: "shield" }),
                                React.createElement("span", null, "\u041A\u0430\u0440\u0442\u0430 \u043F\u043E\u043A\u0430\u0437\u044B\u0432\u0430\u0435\u0442 \u043F\u0440\u043E\u0438\u0441\u0445\u043E\u0436\u0434\u0435\u043D\u0438\u0435 \u0434\u0430\u043D\u043D\u044B\u0445 \u0438 \u0438\u0437\u043C\u0435\u043D\u0435\u043D\u0438\u044F \u043F\u0440\u043E\u0442\u043E\u043A\u043E\u043B\u0430. \u041E\u043D\u0430 \u043F\u043E\u043A\u0430 \u043D\u0435 \u0432\u044B\u043F\u043E\u043B\u043D\u044F\u0435\u0442 \u0441\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u0447\u0435\u0441\u043A\u0438\u0435 \u0441\u0446\u0435\u043D\u0430\u0440\u0438\u0438 \u0430\u0432\u0442\u043E\u043C\u0430\u0442\u0438\u0447\u0435\u0441\u043A\u0438.")))) : null,
                    s.tab === 'history' ? React.createElement("div", { className: "research-stack" },
                        React.createElement("section", { className: "panel" },
                            React.createElement("header", { className: "panel-head" },
                                React.createElement("div", null,
                                    React.createElement("h3", null, "\u0424\u0438\u043A\u0441\u0430\u0446\u0438\u044F \u043D\u0430\u0443\u0447\u043D\u043E\u0433\u043E \u043F\u043B\u0430\u043D\u0430"),
                                    React.createElement("p", null, "\u0421\u043E\u0437\u0434\u0430\u0442\u044C \u043D\u0435\u0438\u0437\u043C\u0435\u043D\u044F\u0435\u043C\u044B\u0439 \u043F\u0430\u0441\u043F\u043E\u0440\u0442 \u043C\u0435\u0442\u043E\u0434\u043E\u043B\u043E\u0433\u0438\u0438 \u0438 \u043C\u0430\u0442\u0435\u0440\u0438\u0430\u043B\u043E\u0432 \u0434\u043B\u044F \u0432\u043E\u0441\u043F\u0440\u043E\u0438\u0437\u0432\u043E\u0434\u0438\u043C\u043E\u0441\u0442\u0438"))),
                            this.input('Название контрольной версии', s.manifestTitle, v => this.setState({ manifestTitle: v })),
                            React.createElement("button", { className: "btn primary", disabled: s.busy || d.stale_evidence > 0 || (d.stale_workflows || 0) > 0, onClick: () => this.freeze() }, "\u0417\u0430\u0444\u0438\u043A\u0441\u0438\u0440\u043E\u0432\u0430\u0442\u044C \u043F\u0430\u0441\u043F\u043E\u0440\u0442 \u043F\u043B\u0430\u043D\u0430"),
                            (d.stale_evidence > 0 || (d.stale_workflows || 0) > 0 || ((_c = d.design_plans) === null || _c === void 0 ? void 0 : _c.some((x) => x.stale))) ? React.createElement("p", { className: "research-warning" }, "\u041F\u0435\u0440\u0435\u0434 \u0444\u0438\u043A\u0441\u0430\u0446\u0438\u0435\u0439 \u043D\u0435\u043E\u0431\u0445\u043E\u0434\u0438\u043C\u043E \u043F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u0443\u0441\u0442\u0430\u0440\u0435\u0432\u0448\u0438\u0435 \u0441\u0441\u044B\u043B\u043A\u0438.") : null,
                            React.createElement("p", { className: "text-note" }, "\u0424\u0438\u043A\u0441\u0430\u0446\u0438\u044F \u043D\u0435 \u0437\u0430\u043F\u0443\u0441\u043A\u0430\u0435\u0442 \u0430\u043D\u0430\u043B\u0438\u0437 \u0438 \u043D\u0435 \u0434\u043E\u043A\u0430\u0437\u044B\u0432\u0430\u0435\u0442 \u0433\u0438\u043F\u043E\u0442\u0435\u0437\u0443; \u043E\u043D\u0430 \u0445\u0440\u0430\u043D\u0438\u0442 \u0432\u0435\u0440\u0441\u0438\u044E \u043D\u0430\u0443\u0447\u043D\u043E\u0433\u043E \u043F\u043B\u0430\u043D\u0430 \u0438 \u043F\u0440\u043E\u0438\u0441\u0445\u043E\u0436\u0434\u0435\u043D\u0438\u0435 \u043C\u0430\u0442\u0435\u0440\u0438\u0430\u043B\u043E\u0432.")),
                        React.createElement("section", { className: "panel" },
                            React.createElement("header", { className: "panel-head" },
                                React.createElement("div", null,
                                    React.createElement("h3", null, "\u041A\u043E\u043D\u0442\u0440\u043E\u043B\u044C\u043D\u044B\u0435 \u0432\u0435\u0440\u0441\u0438\u0438"),
                                    React.createElement("p", null, "\u041F\u0440\u0435\u0434\u044B\u0434\u0443\u0449\u0438\u0435 \u0432\u0435\u0440\u0441\u0438\u0438 \u043E\u0441\u0442\u0430\u044E\u0442\u0441\u044F \u0434\u043E\u0441\u0442\u0443\u043F\u043D\u044B\u043C\u0438 \u043F\u043E\u0441\u043B\u0435 \u0440\u0435\u0434\u0430\u043A\u0442\u0438\u0440\u043E\u0432\u0430\u043D\u0438\u044F"))),
                            d.manifests.map((m) => { var _a; return React.createElement("div", { className: "research-evidence", key: m.id },
                                React.createElement(I, { n: "history", size: 19 }),
                                React.createElement("div", null,
                                    React.createElement("strong", null, m.title),
                                    React.createElement("small", null, (_a = m.created_at) === null || _a === void 0 ? void 0 : _a.slice(0, 16))),
                                m.stale ? chip('Изменён', 'warning') : chip('Совпадает', 'teal'),
                                React.createElement("button", { className: "btn subtle", onClick: () => this.viewManifest(m.id) }, "\u041E\u0442\u043A\u0440\u044B\u0442\u044C")); }),
                            s.manifestView ? React.createElement("pre", { className: "json-panel", "aria-label": "\u0421\u043E\u0445\u0440\u0430\u043D\u0451\u043D\u043D\u044B\u0439 \u043F\u0430\u0441\u043F\u043E\u0440\u0442 \u043F\u043B\u0430\u043D\u0430" }, JSON.stringify(s.manifestView, null, 2)) : null),
                        React.createElement("section", { className: "panel" },
                            React.createElement("header", { className: "panel-head" },
                                React.createElement("div", null,
                                    React.createElement("h3", null, "\u0418\u0441\u0442\u043E\u0440\u0438\u044F \u0440\u0435\u0434\u0430\u043A\u0446\u0438\u0439 \u043F\u0440\u043E\u0442\u043E\u043A\u043E\u043B\u0430"))),
                            s.history.map((h) => React.createElement("div", { className: "library-row", key: h.revision },
                                React.createElement("div", null,
                                    React.createElement("strong", null,
                                        "\u0420\u0435\u0432\u0438\u0437\u0438\u044F ",
                                        h.revision),
                                    React.createElement("small", null, h.saved_at)),
                                chip('Сохранена'))))) : null))));
    }
}
/* Data Intelligence 2.3: human-confirmed semantic schema and safe derived variables. */
class DataIntelligenceView extends React.Component {
    constructor(props) { var _a; super(props); this.state = { datasetId: props.datasetId || ((_a = props.datasets[0]) === null || _a === void 0 ? void 0 : _a.id) || '', doc: null, column: '', role: 'other', label: '', unit: '', description: '', formula: '', target: '', preview: null, history: [], busy: false, error: '', notice: '' }; }
    componentDidMount() { this.load(); }
    componentDidUpdate(prev) { if (prev.datasetId !== this.props.datasetId && this.props.datasetId !== this.state.datasetId)
        this.setState({ datasetId: this.props.datasetId, doc: null, preview: null }, () => this.load()); }
    base() { return u(this.props.projectId, this.state.datasetId); }
    async run(fn, success = '') { this.setState({ busy: true, error: '', notice: '' }); try {
        const result = await fn();
        this.setState({ busy: false, notice: success });
        return result;
    }
    catch (e) {
        this.setState({ busy: false, error: e.message || String(e) });
        return null;
    } }
    async load() { var _a; if (!this.state.datasetId)
        return; try {
        const [doc, history] = await Promise.all([api(this.base() + '/dictionary'), api(this.base() + '/dictionary/history')]);
        const chosen = doc.profile.some((c) => c.name === this.state.column) ? this.state.column : ((_a = doc.profile[0]) === null || _a === void 0 ? void 0 : _a.name) || '';
        this.setState({ doc, history: history.revisions, column: chosen, ...this.entryFor(doc, chosen) });
    }
    catch (e) {
        this.setState({ error: e.message });
    } }
    entryFor(doc, column) { const profile = doc === null || doc === void 0 ? void 0 : doc.profile.find((c) => c.name === column); const entry = (doc === null || doc === void 0 ? void 0 : doc.fields[column]) || {}; return { role: entry.role || (profile === null || profile === void 0 ? void 0 : profile.suggested_role) || 'other', label: entry.label || '', unit: entry.unit || '', description: entry.description || '' }; }
    async save() { const s = this.state; if (!s.doc || !s.column)
        return; const r = await this.run(() => api(this.base() + '/dictionary', 'PUT', { expected_revision: s.doc.revision, source_version: s.doc.version, column: s.column, entry: { role: s.role, label: s.label, unit: s.unit, description: s.description } }), 'Паспорт переменной сохранён'); if (r) {
        this.setState({ doc: r, ...this.entryFor(r, s.column) });
        const h = await api(this.base() + '/dictionary/history');
        this.setState({ history: h.revisions });
    } }
    async previewFormula() { const s = this.state; const r = await this.run(() => api(this.base() + '/derived/preview', 'POST', { formula: s.formula, target: s.target })); if (r)
        this.setState({ preview: r }); }
    async applyFormula() {
        const s = this.state;
        if (!s.preview || !s.doc)
            return;
        if (!window.confirm('Создать новый столбец и сохранить новую версию таблицы?'))
            return;
        const r = await this.run(() => api(this.base() + '/derived/apply', 'POST', { formula: s.formula, target: s.target, version: s.preview.version, token: s.preview.token, confirm: true }), 'Показатель создан и сохранён в истории');
        if (r) {
            this.setState({ preview: null, formula: '', target: '' });
            await this.props.onCommitted();
            await this.load();
        }
    }
    render() {
        var _a;
        const s = this.state, d = s.doc;
        return React.createElement("div", null,
            React.createElement("div", { className: "dataset-toolbar" },
                React.createElement("div", null,
                    React.createElement("strong", null, "\u0421\u043B\u043E\u0432\u0430\u0440\u044C \u0434\u0430\u043D\u043D\u044B\u0445"),
                    React.createElement("small", null, "\u041F\u0430\u0441\u043F\u043E\u0440\u0442 \u043F\u0435\u0440\u0435\u043C\u0435\u043D\u043D\u044B\u0445 \u0438 \u0432\u043E\u0441\u043F\u0440\u043E\u0438\u0437\u0432\u043E\u0434\u0438\u043C\u044B\u0435 \u0432\u044B\u0447\u0438\u0441\u043B\u0435\u043D\u0438\u044F")),
                React.createElement("select", { "aria-label": "\u0422\u0430\u0431\u043B\u0438\u0446\u0430 \u0434\u043B\u044F \u0441\u043B\u043E\u0432\u0430\u0440\u044F", value: s.datasetId, onChange: (e) => { const id = e.target.value; this.setState({ datasetId: id, doc: null, column: '', preview: null }, () => this.load()); } }, this.props.datasets.map(x => React.createElement("option", { key: x.id, value: x.id },
                    x.name,
                    " \u00B7 v",
                    x.current_version)))),
            s.error ? React.createElement("div", { className: "toast error", role: "alert" }, s.error) : null,
            s.notice ? React.createElement("div", { className: "toast success" }, s.notice) : null,
            d ? React.createElement("div", null,
                React.createElement("div", { className: "metrics compact" },
                    React.createElement("div", { className: "metric" },
                        React.createElement("span", null, "\u041F\u0435\u0440\u0435\u043C\u0435\u043D\u043D\u044B\u0445"),
                        React.createElement("strong", null, d.profile.length)),
                    React.createElement("div", { className: "metric" },
                        React.createElement("span", null, "\u041E\u043F\u0438\u0441\u0430\u043D\u043E"),
                        React.createElement("strong", null, Object.keys(d.fields).length)),
                    React.createElement("div", { className: "metric" },
                        React.createElement("span", null, "\u0421\u0442\u0440\u043E\u043A"),
                        React.createElement("strong", null, ((_a = d.profile[0]) === null || _a === void 0 ? void 0 : _a.n) || 0)),
                    React.createElement("div", { className: "metric" },
                        React.createElement("span", null, "\u0420\u0435\u0432\u0438\u0437\u0438\u044F \u0441\u043B\u043E\u0432\u0430\u0440\u044F"),
                        React.createElement("strong", null, d.revision))),
                React.createElement("div", { className: "two-cols quality-cols" },
                    React.createElement("section", { className: "panel" },
                        React.createElement("header", { className: "panel-head" },
                            React.createElement("div", null,
                                React.createElement("h3", null, "\u041F\u0430\u0441\u043F\u043E\u0440\u0442 \u043F\u0435\u0440\u0435\u043C\u0435\u043D\u043D\u043E\u0439"),
                                React.createElement("p", null, "\u0420\u0435\u043A\u043E\u043C\u0435\u043D\u0434\u0430\u0446\u0438\u0438 \u043F\u043E \u0442\u0438\u043F\u0443 \u043D\u0435 \u043F\u043E\u0434\u043C\u0435\u043D\u044F\u044E\u0442 \u0440\u0435\u0448\u0435\u043D\u0438\u0435 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u0442\u0435\u043B\u044F"))),
                        field('Переменная', React.createElement("select", { "aria-label": "\u041F\u0435\u0440\u0435\u043C\u0435\u043D\u043D\u0430\u044F \u0441\u043B\u043E\u0432\u0430\u0440\u044F", value: s.column, onChange: (e) => { const c = e.target.value; this.setState({ column: c, ...this.entryFor(d, c) }); } }, d.profile.map((c) => React.createElement("option", { key: c.name, value: c.name }, c.name)))),
                        field('Научная роль', React.createElement("select", { "aria-label": "\u0420\u043E\u043B\u044C \u043F\u0435\u0440\u0435\u043C\u0435\u043D\u043D\u043E\u0439", value: s.role, onChange: (e) => this.setState({ role: e.target.value }) },
                            React.createElement("option", { value: "identifier" }, "\u0418\u0434\u0435\u043D\u0442\u0438\u0444\u0438\u043A\u0430\u0442\u043E\u0440"),
                            React.createElement("option", { value: "outcome" }, "\u0418\u0437\u043C\u0435\u0440\u044F\u0435\u043C\u044B\u0439 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C"),
                            React.createElement("option", { value: "factor" }, "\u0413\u0440\u0443\u043F\u043F\u0438\u0440\u0443\u044E\u0449\u0438\u0439 \u0444\u0430\u043A\u0442\u043E\u0440"),
                            React.createElement("option", { value: "covariate" }, "\u041A\u043E\u0432\u0430\u0440\u0438\u0430\u0442\u0430"),
                            React.createElement("option", { value: "time" }, "\u0412\u0440\u0435\u043C\u044F / \u0432\u0438\u0437\u0438\u0442"),
                            React.createElement("option", { value: "text" }, "\u0422\u0435\u043A\u0441\u0442 / \u043A\u043E\u043C\u043C\u0435\u043D\u0442\u0430\u0440\u0438\u0439"),
                            React.createElement("option", { value: "other" }, "\u0414\u0440\u0443\u0433\u0430\u044F"))),
                        field('Понятное название', React.createElement("input", { "aria-label": "\u041D\u0430\u0437\u0432\u0430\u043D\u0438\u0435 \u043F\u0435\u0440\u0435\u043C\u0435\u043D\u043D\u043E\u0439", maxLength: 160, value: s.label, onChange: (e) => this.setState({ label: e.target.value }) })),
                        field('Единица измерения', React.createElement("input", { "aria-label": "\u0415\u0434\u0438\u043D\u0438\u0446\u0430 \u0438\u0437\u043C\u0435\u0440\u0435\u043D\u0438\u044F", maxLength: 40, value: s.unit, placeholder: "\u043C\u043C, \u043C\u043C\u00B2, \u043B\u0435\u0442\u2026", onChange: (e) => this.setState({ unit: e.target.value }) })),
                        field('Научное описание', React.createElement("textarea", { "aria-label": "\u041E\u043F\u0438\u0441\u0430\u043D\u0438\u0435 \u043F\u0435\u0440\u0435\u043C\u0435\u043D\u043D\u043E\u0439", rows: 3, maxLength: 600, value: s.description, onChange: (e) => this.setState({ description: e.target.value }) })),
                        React.createElement("button", { className: "btn primary", disabled: s.busy || !s.column, onClick: () => this.save() }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u043E\u043F\u0438\u0441\u0430\u043D\u0438\u0435"),
                        d.needs_review ? React.createElement("div", { className: "note-strip" },
                            React.createElement(I, { n: "alert" }),
                            " \u0422\u0440\u0435\u0431\u0443\u0435\u0442\u0441\u044F \u043F\u0435\u0440\u0435\u0441\u043C\u043E\u0442\u0440 \u043F\u0430\u0441\u043F\u043E\u0440\u0442\u0430: ",
                            d.unavailable_fields.concat(d.dtype_changed_fields || []).join(', ')) : null),
                    React.createElement("section", { className: "panel" },
                        React.createElement("header", { className: "panel-head" },
                            React.createElement("div", null,
                                React.createElement("h3", null, "\u041F\u0440\u043E\u0444\u0438\u043B\u044C \u0438 \u043A\u0430\u0447\u0435\u0441\u0442\u0432\u043E"),
                                React.createElement("p", null, "\u041F\u0440\u043E\u0432\u0435\u0440\u043A\u0430 \u0432\u044B\u0431\u0440\u0430\u043D\u043D\u043E\u0439 \u043F\u0435\u0440\u0435\u043C\u0435\u043D\u043D\u043E\u0439"))),
                        (() => { const p = d.profile.find((x) => x.name === s.column); return p ? React.createElement("div", null,
                            React.createElement("div", { className: "info-pair" },
                                React.createElement("span", null, "\u0424\u043E\u0440\u043C\u0430\u0442 \u0445\u0440\u0430\u043D\u0435\u043D\u0438\u044F"),
                                React.createElement("strong", null, p.dtype)),
                            React.createElement("div", { className: "info-pair" },
                                React.createElement("span", null, "\u0417\u0430\u043F\u043E\u043B\u043D\u0435\u043D\u043E / \u0432\u0441\u0435\u0433\u043E"),
                                React.createElement("strong", null,
                                    p.n - p.missing,
                                    " / ",
                                    p.n)),
                            React.createElement("div", { className: "info-pair" },
                                React.createElement("span", null, "\u0423\u043D\u0438\u043A\u0430\u043B\u044C\u043D\u044B\u0445 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0439"),
                                React.createElement("strong", null, p.unique)),
                            React.createElement("div", { className: "info-pair" },
                                React.createElement("span", null, "\u0421\u0440\u0435\u0434\u043D\u0435\u0435"),
                                React.createElement("strong", null, fmt(p.mean))),
                            React.createElement("div", { className: "info-pair" },
                                React.createElement("span", null, "\u041C\u0438\u043D\u0438\u043C\u0443\u043C / \u043C\u0430\u043A\u0441\u0438\u043C\u0443\u043C"),
                                React.createElement("strong", null,
                                    fmt(p.minimum),
                                    " / ",
                                    fmt(p.maximum))),
                            p.identifier_warning ? React.createElement("div", { className: "note-strip" },
                                React.createElement(I, { n: "alert" }),
                                " \u0412\u043E\u0437\u043C\u043E\u0436\u043D\u044B\u0439 \u0438\u0434\u0435\u043D\u0442\u0438\u0444\u0438\u043A\u0430\u0442\u043E\u0440: \u043D\u0435 \u0430\u043D\u0430\u043B\u0438\u0437\u0438\u0440\u0443\u0439\u0442\u0435 \u0435\u0433\u043E \u043A\u0430\u043A \u0447\u0438\u0441\u043B\u043E\u0432\u043E\u0439 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C.") : null) : null; })())),
                s.history.length ? card('История паспорта переменных', React.createElement("div", { className: "history-timeline" }, s.history.slice(0, 8).map((h) => React.createElement("div", { className: "history-item", key: h.revision },
                    React.createElement("div", { className: "history-point" }),
                    React.createElement("div", null,
                        React.createElement("strong", null,
                            "\u0420\u0435\u0432\u0438\u0437\u0438\u044F ",
                            h.revision),
                        React.createElement("p", null,
                            "\u0418\u0441\u0442\u043E\u0447\u043D\u0438\u043A: \u0432\u0435\u0440\u0441\u0438\u044F ",
                            h.source_version,
                            " \u00B7 ",
                            h.updated_at,
                            " \u00B7 \u043E\u043F\u0438\u0441\u0430\u043D\u043E \u043F\u043E\u043B\u0435\u0439: ",
                            Object.keys(h.fields).length))))), 'Старые описания остаются в SQLite и в резервных копиях; история не переписывается') : null,
                card('Конструктор производного показателя', React.createElement("div", null,
                    React.createElement("p", { className: "text-note" },
                        "\u0418\u0441\u043F\u043E\u043B\u044C\u0437\u0443\u0439\u0442\u0435 \u0442\u043E\u0447\u043D\u043E\u0435 \u0438\u043C\u044F \u0441\u0442\u043E\u043B\u0431\u0446\u0430: ",
                        React.createElement("code", null, "col(\"S_closed\") - col(\"S_open\")"),
                        ". \u0414\u043E\u043F\u0443\u0441\u0442\u0438\u043C\u044B +, \u2212, \u00D7, /, \u0441\u0442\u0435\u043F\u0435\u043D\u044C 0\u20134, abs(), sqrt(), log(). \u041F\u0440\u043E\u0438\u0437\u0432\u043E\u043B\u044C\u043D\u044B\u0439 \u043A\u043E\u0434 \u043D\u0435 \u0432\u044B\u043F\u043E\u043B\u043D\u044F\u0435\u0442\u0441\u044F."),
                    React.createElement("div", { className: "form-grid" },
                        field('Название нового столбца', React.createElement("input", { "aria-label": "\u041D\u043E\u0432\u044B\u0439 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C", value: s.target, onChange: (e) => this.setState({ target: e.target.value, preview: null }), placeholder: "delta_S" })),
                        field('Формула', React.createElement("textarea", { "aria-label": "\u0424\u043E\u0440\u043C\u0443\u043B\u0430 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044F", rows: 2, maxLength: 350, value: s.formula, onChange: (e) => this.setState({ formula: e.target.value, preview: null }), placeholder: 'col("S_closed") - col("S_open")' }))),
                    React.createElement("div", { className: "form-actions" },
                        React.createElement("button", { className: "btn secondary", disabled: s.busy || !s.target || !s.formula, onClick: () => this.previewFormula() }, "\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u0444\u043E\u0440\u043C\u0443\u043B\u0443"),
                        s.preview ? React.createElement("button", { className: "btn primary", disabled: s.busy, onClick: () => this.applyFormula() }, "\u0421\u043E\u0437\u0434\u0430\u0442\u044C \u0441\u0442\u043E\u043B\u0431\u0435\u0446 \u00B7 \u043D\u043E\u0432\u0430\u044F \u0432\u0435\u0440\u0441\u0438\u044F") : null),
                    s.preview ? React.createElement("div", { className: "preview-box" },
                        React.createElement("strong", null,
                            "\u041F\u0440\u0435\u0434\u043F\u0440\u043E\u0441\u043C\u043E\u0442\u0440: ",
                            s.preview.target),
                        React.createElement("div", { className: "result-strip" },
                            "\u041A\u043E\u0440\u0440\u0435\u043A\u0442\u043D\u044B\u0445 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u043E\u0432: ",
                            s.preview.valid_result,
                            " \u00B7 \u043F\u0440\u043E\u043F\u0443\u0449\u0435\u043D\u043D\u044B\u0445/\u043D\u0435\u0447\u0438\u0441\u043B\u043E\u0432\u044B\u0445: ",
                            s.preview.missing_result),
                        React.createElement("div", { className: "mini-row-list" }, s.preview.sample.map((x) => React.createElement("span", { key: x.row },
                            x.row,
                            ": ",
                            fmt(x.value))))) : null), 'Отрицательный корень, деление на ноль и другие неопределённые значения превращаются в пропуски с предупреждением.')) : React.createElement("div", { className: "panel-empty" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u0442\u0430\u0431\u043B\u0438\u0446\u0443, \u0447\u0442\u043E\u0431\u044B \u043E\u0442\u043A\u0440\u044B\u0442\u044C \u043F\u0430\u0441\u043F\u043E\u0440\u0442 \u043F\u0435\u0440\u0435\u043C\u0435\u043D\u043D\u044B\u0445."));
    }
}
/* Universal visual execution studio. Node positions and edges are editable without external dependencies. */
const WF_KINDS = { source: 'Источник', select: 'Выбрать поля', filter: 'Фильтр строк', drop_missing: 'Удалить пропуски', derive: 'Вычислить показатель', merge: 'Объединить 1:1', describe: 'Описательная статистика', welch: 'Критерий Уэлча', paired: 'Парный t-критерий', correlation: 'Корреляция', chart: 'График' };
const WF_ARITY = { source: 0, select: 1, filter: 1, drop_missing: 1, derive: 1, merge: 2, describe: 1, welch: 1, paired: 1, correlation: 1, chart: 1 };
const WF_CONFIG = { source: {}, select: { columns: [] }, filter: { column: '', operator: 'eq', value: '' }, drop_missing: { columns: [], mode: 'any', include_blank: true }, derive: { target: '', formula: '' }, merge: { left_key: '', right_key: '', how: 'inner' }, describe: { columns: [] }, welch: { condition: '', outcome: '', level_a: '', level_b: '', subject: '', alpha: 0.05 }, paired: { condition: '', outcome: '', level_a: '', level_b: '', subject: '', alpha: 0.05 }, correlation: { x: '', y: '', subject: '', method: 'pearson' }, chart: { chart_type: 'histogram', column: '', group: '', bins: 10 } };
const wfComma = (value) => value.split(',').map(s => s.trim()).filter(Boolean);
const wfString = (value) => Array.isArray(value) ? value.join(', ') : String(value !== null && value !== void 0 ? value : '');
/* Research Lab 2.6: guided analysis is an accessible entrance to the SAME
 * project-scoped, revision-pinned WorkflowStudio engine as expert mode. */
const QUICK_GOALS = {
    describe: { title: 'Быстрая сводка', subtitle: 'Кратко описать один выбранный показатель', icon: 'data' },
    correlation: { title: 'Проверить связь', subtitle: 'Меняются ли два показателя вместе? Это не доказывает причинность', icon: 'analysis' },
    welch: { title: 'Сравнить две группы', subtitle: 'Различаются ли средние двух независимых групп?', icon: 'groups' },
    paired: { title: 'Сравнить до и после', subtitle: 'Измерения одних и тех же участников в разные моменты', icon: 'visits' },
    chart: { title: 'Построить график', subtitle: 'Посмотреть распределение и необычные значения', icon: 'analysis' }
};
/** A successful HTTP response is not proof that a calculation can be rendered.
 * Check the data contract before committing it to React state.  In particular
 * the describe node returns an ARRAY, comparisons return an OBJECT and a chart
 * returns a list of numeric bins.  Unexpected shapes must not unmount #root.
 * No values from the source table are included in contract errors. */
function checkedQuickPreview(goal, raw) {
    var _a;
    const fail = () => { throw new Error('Сервер вернул результат в неожиданном формате для выбранного вида анализа. Данные не изменены. Обновите страницу и попробуйте снова; если проблема повторится, сообщите вид анализа и версию программы.'); };
    if (!raw || typeof raw !== 'object' || !Array.isArray(raw.nodes))
        return fail();
    const main = raw.nodes.find((n) => n && n.node_id === 'main');
    if (!main || typeof main !== 'object' || main.kind !== goal)
        return fail();
    const isCount = (v) => typeof v === 'number' && Number.isFinite(v) && v >= 0;
    if (!isCount(main.rows) || !isCount(main.columns))
        return fail();
    if (goal === 'describe') {
        if (!Array.isArray(main.statistics) || !main.statistics.every((v) => v && typeof v === 'object' && typeof v.column === 'string' && isCount(v.n) && isCount(v.missing)))
            return fail();
    }
    else if (goal === 'correlation') {
        if (!main.statistics || typeof main.statistics !== 'object' || Array.isArray(main.statistics) || !isCount(main.statistics.n))
            return fail();
        for (const key of ['coefficient', 'p_value']) {
            const v = main.statistics[key];
            if (v !== null && v !== undefined && (typeof v !== 'number' || !Number.isFinite(v)))
                return fail();
        }
    }
    else if (goal === 'paired' || goal === 'welch') {
        if (!main.statistics || typeof main.statistics !== 'object' || !main.statistics.result || typeof main.statistics.result !== 'object' || Array.isArray(main.statistics.result))
            return fail();
        const result = main.statistics.result;
        for (const key of ['difference_b_minus_a', 'ci_low', 'ci_high', 'p_value', 'effect_size']) {
            const v = result[key];
            if (v !== null && v !== undefined && (typeof v !== 'number' || !Number.isFinite(v)))
                return fail();
        }
        if (((_a = main.statistics.assessment) === null || _a === void 0 ? void 0 : _a.warnings) && !Array.isArray(main.statistics.assessment.warnings))
            return fail();
    }
    else if (goal === 'chart') {
        if (!main.chart || typeof main.chart !== 'object' || !Array.isArray(main.chart.items) ||
            !main.chart.items.every((v) => v && typeof v === 'object' && typeof v.label === 'string' && typeof v.value === 'number' && Number.isFinite(v.value) && v.value >= 0))
            return fail();
    }
    if (raw.comparisons !== null && raw.comparisons !== undefined) {
        if (typeof raw.comparisons !== 'object' || (raw.comparisons.groups !== undefined && !Array.isArray(raw.comparisons.groups)))
            return fail();
        for (const group of raw.comparisons.groups || []) {
            if (!group || !Array.isArray(group.scenarios))
                return fail();
        }
    }
    return raw;
}
class QuickAnalysisView extends React.Component {
    constructor(props) {
        var _a;
        super(props);
        this.metadataRequestId = 0;
        this.previewRequestId = 0;
        this.state = { datasetId: props.defaultDatasetId || ((_a = props.datasets[0]) === null || _a === void 0 ? void 0 : _a.id) || '', meta: null, goal: 'describe', outcome: '', second: '', group: '', a: '', b: '', subject: '', method: 'pearson', sensitivity: false, preview: null, saved: null, busy: false, error: '', message: '', qualityChecked: false, descriptionResult: null, events: [], detailLevel: 'brief', typeDetailsOpen: false, stage: props.datasets.length ? 'quality' : 'data' };
    }
    componentDidMount() { if (this.state.datasetId)
        this.load(this.state.datasetId); }
    componentDidUpdate(old) {
        var _a, _b;
        const current = this.props.datasets.find(x => x.id === this.state.datasetId);
        const prior = (_a = old.datasets) === null || _a === void 0 ? void 0 : _a.find((x) => x.id === this.state.datasetId);
        const preferred = ((_b = this.props.datasets[0]) === null || _b === void 0 ? void 0 : _b.id) || '';
        // Do not setState repeatedly when a project has no datasets: that creates
        // an infinite componentDidUpdate/render loop in React 16.
        if (old.projectId !== this.props.projectId || (old.defaultDatasetId !== this.props.defaultDatasetId && this.props.defaultDatasetId !== this.state.datasetId) || (!current && this.state.datasetId !== preferred)) {
            this.setState({ datasetId: this.props.defaultDatasetId || preferred, meta: null, preview: null, saved: null, stage: preferred ? 'quality' : 'data' }, () => { if (this.state.datasetId)
                this.load(this.state.datasetId); });
        }
        else if (current && prior && current.current_version !== prior.current_version)
            this.load(this.state.datasetId);
    }
    async load(did) {
        var _a, _b, _c;
        const request = ++this.metadataRequestId;
        ++this.previewRequestId;
        const pid = this.props.projectId;
        const sameDataset = did === this.state.datasetId;
        const lastVersion = sameDataset ? (_b = (_a = this.state.meta) === null || _a === void 0 ? void 0 : _a.dataset) === null || _b === void 0 ? void 0 : _b.current_version : undefined;
        const currentVersion = (_c = this.props.datasets.find((d) => d.id === did)) === null || _c === void 0 ? void 0 : _c.current_version;
        this.setState((prev) => ({ datasetId: did, meta: null, preview: null, saved: null, error: '', message: '', qualityChecked: false,
            descriptionResult: null,
            events: sameDataset ? (lastVersion && currentVersion && lastVersion !== currentVersion ?
                [...prev.events, { stage: 'Данные', text: 'Создана новая версия ' + currentVersion + ' (после версии ' + lastVersion + ')', at: new Date().toLocaleString('ru-RU') }] : prev.events) : [] }));
        if (!did)
            return;
        try {
            const [data, design] = await Promise.all([api(u(pid, did, '/table') + '?size=30'), api(u(pid, did, '/design/metadata'))]);
            if (request !== this.metadataRequestId || did !== this.state.datasetId || pid !== this.props.projectId)
                return;
            const cols = data.columns || [];
            const numeric = (design.columns || []).filter((c) => c.numeric_count >= 3 && c.numeric_count === c.nonmissing_count && !c.identifier_warning && /int|float|double|decimal/i.test(c.dtype)).map((c) => c.name);
            // Obtain category levels from the FULL dataset, never just the first page.
            // A low-cardinality numeric code (0/1, 1/2/3) can be a grouping factor AND
            // a numeric column. Never hide it from the grouping selector.
            const categoricalColumns = (design.columns || []).filter((c) => c.distinct_values >= 2 && c.distinct_values <= 12 && !c.identifier_warning)
                .sort((a, b) => Number(numeric.includes(a.name)) - Number(numeric.includes(b.name)));
            const categories = categoricalColumns.map(c => c.name);
            const categoryLevels = {};
            categoricalColumns.forEach(c => categoryLevels[c.name] = (c.levels || []).map((v) => String(v).trim()).filter(Boolean));
            const outcome = numeric[0] || '';
            const second = numeric.find((c) => c !== outcome) || '';
            const group = categories[0] || '';
            const subject = cols.find((c) => /(^id$|_id$|code|код|student|station|participant|order)/i.test(c)) || '';
            const gValues = categoryLevels[group] || [];
            this.setState({ meta: { ...data, numeric, categories, categoryLevels }, outcome, second, group, subject, a: gValues[0] || '', b: gValues[1] || '' });
        }
        catch (e) {
            if (request === this.metadataRequestId && pid === this.props.projectId)
                this.setState({ error: e.message || String(e) });
        }
    }
    categoryValues(group) { var _a; const m = this.state.meta; if (!m)
        return []; return ((_a = m.categoryLevels) === null || _a === void 0 ? void 0 : _a[group]) || []; }
    updateGroup(group) { ++this.previewRequestId; const values = this.categoryValues(group); this.setState({ group, a: values[0] || '', b: values[1] || '', preview: null, saved: null, busy: false }); }
    selected(name, value) { ++this.previewRequestId; this.setState({ [name]: value, preview: null, saved: null, busy: false, error: '', message: '' }); }
    workflowSpec() {
        const s = this.state;
        const dataset = this.props.datasets.find(d => d.id === s.datasetId);
        if (!dataset)
            throw new Error('Сначала выберите таблицу');
        if (!s.meta)
            throw new Error('Не удалось прочитать столбцы таблицы');
        const goal = s.goal;
        const cfg = goal === 'describe' ? { columns: [s.outcome] } : goal === 'correlation' ? { x: s.outcome, y: s.second, method: s.method, subject: s.subject || '' } : goal === 'chart' ? { chart_type: 'histogram', column: s.outcome, bins: 10 } : { outcome: s.outcome, condition: s.group, level_a: s.a, level_b: s.b, subject: s.subject || '', alpha: 0.05 };
        if (!s.outcome)
            throw new Error('Выберите измеряемый показатель');
        if (goal === 'correlation' && (!s.second || s.outcome === s.second))
            throw new Error('Выберите второй, отличный от первого, числовой показатель');
        if (['welch', 'paired'].includes(goal) && (!s.group || !s.a || !s.b || s.a === s.b))
            throw new Error('Выберите группирующее поле и две разные категории');
        if (goal === 'paired' && !s.subject)
            throw new Error('Для парного сравнения необходим ключ одного и того же участника');
        const source = { id: 'source', kind: 'source', inputs: [], config: { dataset_id: s.datasetId, version: dataset.current_version }, label: 'Исходная таблица', x: 30, y: 40 };
        const target = { id: 'main', kind: goal, inputs: ['source'], config: cfg, label: 'Основной анализ', x: 300, y: 40 };
        const nodes = [source, target];
        if (s.sensitivity) {
            nodes.push({ id: 'complete', kind: 'drop_missing', inputs: ['source'], config: { columns: s.meta.columns, mode: 'any', include_blank: true }, label: 'Строгая очистка пропусков', x: 300, y: 230 });
            nodes.push({ id: 'sensitivity', kind: goal, inputs: ['complete'], config: cfg, label: 'После полной очистки', x: 570, y: 230 });
        }
        return { name: 'Простой анализ · ' + QUICK_GOALS[goal].title, description: 'Создано в пошаговом режиме Research Lab 2.6. Проверяйте применимость методов.', nodes };
    }
    async preview() {
        const request = ++this.previewRequestId;
        const goal = this.state.goal;
        const projectId = this.props.projectId;
        this.setState({ busy: true, error: '', message: '', preview: null, saved: null });
        try {
            const spec = this.workflowSpec();
            const response = await api(u(projectId, undefined, '/workflows/preview'), 'POST', { spec });
            if (request !== this.previewRequestId || projectId !== this.props.projectId)
                return;
            const result = checkedQuickPreview(goal, response);
            this.setState((prev) => ({ preview: result, excluded: null, busy: false, message: 'Расчёт выполнен. Исходная таблица не изменена.', events: [...prev.events, { stage: 'Анализ', text: QUICK_GOALS[goal].title + ' · предварительный расчёт', at: new Date().toLocaleString('ru-RU') }] }));
        }
        catch (e) {
            if (request === this.previewRequestId)
                this.setState({ busy: false, error: e.message || String(e) });
        }
    }
    async excludedRows(page) {
        const { preview, datasetId } = this.state;
        if (!preview)
            return;
        const source = preview.spec.nodes.find((n) => n.kind === 'source');
        const node = preview.spec.nodes.find((n) => n.id === 'main');
        try {
            const excluded = await api(u(this.props.projectId, datasetId, '/excluded-rows'), 'POST', { version: source.config.version, kind: node.kind, config: node.config, page });
            if (this.state.preview === preview)
                this.setState({ excluded });
        }
        catch (e) {
            if (this.state.preview === preview)
                this.setState({ error: e.message });
        }
    }
    downloadResult() {
        var _a;
        const content = (_a = document.querySelector('[data-testid="quick-result"]')) === null || _a === void 0 ? void 0 : _a.cloneNode(true);
        if (!content)
            return;
        content.querySelectorAll('button,.quick-exclusions').forEach(e => e.remove());
        const title = QUICK_GOALS[this.state.goal].title;
        const doc = document.implementation.createHTMLDocument(title);
        doc.documentElement.lang = 'ru';
        doc.body.appendChild(doc.createElement('h1')).textContent = title;
        doc.body.appendChild(content);
        handoffFile(new Blob(['<!doctype html><meta charset="utf-8">', doc.documentElement.outerHTML], { type: 'text/html;charset=utf-8' }), 'Stat_obr_result.html');
    }
    recordDescription(result) { if (!result) {
        this.setState({ descriptionResult: null });
        return;
    } this.setState((prev) => { var _a; return ({ descriptionResult: result, events: [...prev.events, { stage: 'Описательная статистика', text: 'Рассчитано показателей: ' + (((_a = result.variables) === null || _a === void 0 ? void 0 : _a.length) || 0), at: new Date().toLocaleString('ru-RU') }] }); }); }
    downloadStudyReport(compact = false) {
        var _a, _b, _c, _d, _e, _f, _g, _h, _j, _k, _l, _m, _o, _p;
        const s = this.state, m = s.meta, a = this.props.audit;
        const title = (compact ? 'Краткий отчёт' : 'Полный протокол') + ' простого анализа · Stat_obr';
        const doc = document.implementation.createHTMLDocument(title);
        doc.documentElement.lang = 'ru';
        const body = doc.body;
        const heading = (level, value) => { const el = doc.createElement(level); el.textContent = value; body.appendChild(el); };
        const para = (value) => { const el = doc.createElement('p'); el.textContent = value; body.appendChild(el); };
        heading('h1', title);
        para('Создан: ' + new Date().toLocaleString('ru-RU'));
        para('Проект: ' + this.props.projectId + ' · таблица: ' + (((_a = this.props.datasets.find(d => d.id === s.datasetId)) === null || _a === void 0 ? void 0 : _a.name) || '—') + ' · версия: ' + ((_c = (_b = m === null || m === void 0 ? void 0 : m.dataset) === null || _b === void 0 ? void 0 : _b.current_version) !== null && _c !== void 0 ? _c : '—'));
        heading('h2', '1. Проверка качества');
        para('Подтверждена пользователем: ' + (s.qualityChecked ? 'да' : 'нет'));
        if (a) {
            para('Строк: ' + a.rows + ', пропусков: ' + ((_d = a.effective_missing) !== null && _d !== void 0 ? _d : a.missing) + ', полных дубликатов: ' + a.duplicates);
            if (!compact) {
                const table = doc.createElement('table');
                table.border = '1';
                const h = doc.createElement('tr');
                ['Поле', 'Предположительный тип', 'Пропуски', 'Уникальные'].forEach(t => { const c = doc.createElement('th'); c.textContent = t; h.appendChild(c); });
                table.appendChild(h);
                (a.friendly_columns || []).forEach((x) => { const row = doc.createElement('tr'); [x.name, x.friendly_type, x.missing, x.unique].forEach(v => { const c = doc.createElement('td'); c.textContent = String(v !== null && v !== void 0 ? v : ''); row.appendChild(c); }); table.appendChild(row); });
                body.appendChild(table);
            }
        }
        heading('h2', '2. Описательная статистика');
        if (s.descriptionResult) {
            const table = doc.createElement('table');
            table.border = '1';
            const header = doc.createElement('tr');
            const reportHeads = compact ? ['Показатель', 'Тип', 'N', 'Пропуски', 'Среднее', 'Медиана', 'SD'] : ['Показатель', 'Тип', 'N', 'Пропуски', 'Среднее', 'Медиана', 'SD', 'Минимум', 'Максимум', 'Q1', 'Q3', 'IQR', 'Нормальность'];
            reportHeads.forEach(t => { const cell = doc.createElement('th'); cell.textContent = t; header.appendChild(cell); });
            table.appendChild(header);
            s.descriptionResult.variables.forEach((v) => { var _a, _b; const row = doc.createElement('tr'); const q = v.result || {}, t = q.metrics || {}; const values = compact ? [v.column, v.kind, q.n, q.missing, t.mean, t.median, t.sd] : [v.column, v.kind, q.n, q.missing, t.mean, t.median, t.sd, t.min, t.max, t.q1, t.q3, t.iqr, (_b = (_a = q.normality) === null || _a === void 0 ? void 0 : _a.p_value) !== null && _b !== void 0 ? _b : '—']; values.forEach(value => { const cell = doc.createElement('td'); cell.textContent = String(value !== null && value !== void 0 ? value : '—'); row.appendChild(cell); }); table.appendChild(row); });
            body.appendChild(table);
            if (!compact) {
                heading('h3', 'Подробные характеристики и распределения');
                const labels = { n: 'Корректных наблюдений', missing: 'Пропуски', mean: 'Среднее', median: 'Медиана', mode: 'Мода', sd: 'Стандартное отклонение', variance: 'Дисперсия', min: 'Минимум', max: 'Максимум', range: 'Размах', q1: 'Первый квартиль', q3: 'Третий квартиль', iqr: 'Межквартильный размах', cv: 'Коэффициент вариации (%)', skewness: 'Асимметрия', kurtosis: 'Эксцесс', se: 'Стандартная ошибка', ci95_low: 'Нижняя граница 95% ДИ среднего', ci95_high: 'Верхняя граница 95% ДИ среднего' };
                for (const v of s.descriptionResult.variables) {
                    const q = v.result || {};
                    heading('h4', String(v.label || v.column) + ' · ' + (v.kind === 'numeric' ? 'количественная' : 'категориальная'));
                    para('Корректных наблюдений: ' + ((_e = q.n) !== null && _e !== void 0 ? _e : '—') + '; пропусков: ' + ((_f = q.missing) !== null && _f !== void 0 ? _f : '—') + '; ' + String(v.interpretation || ''));
                    if (v.kind === 'numeric') {
                        const mt = doc.createElement('table');
                        mt.border = '1';
                        for (const [key, label] of Object.entries(labels)) {
                            const row = doc.createElement('tr');
                            for (const value of [label, (_h = (_g = (q.metrics || {})[key]) !== null && _g !== void 0 ? _g : (key === 'n' ? q.n : key === 'missing' ? q.missing : null)) !== null && _h !== void 0 ? _h : '—']) {
                                const cell = doc.createElement('td');
                                cell.textContent = String(value);
                                row.appendChild(cell);
                            }
                            mt.appendChild(row);
                        }
                        body.appendChild(mt);
                        if (q.normality)
                            para('Нормальность: ' + (q.normality.method || 'не проводилась') + '; p = ' + ((_j = q.normality.p_value) !== null && _j !== void 0 ? _j : '—') + '. ' + (q.normality.conclusion || ''));
                    }
                    const frequencies = v.kind === 'numeric' ? q.distribution : q.frequencies;
                    if (Array.isArray(frequencies) && frequencies.length) {
                        const ft = doc.createElement('table');
                        ft.border = '1';
                        const cols = v.kind === 'numeric' ? ['left', 'right', 'n', 'percent', 'cumulative_percent'] : ['category', 'n', 'percent', 'valid_percent', 'cumulative_percent'];
                        const headings = v.kind === 'numeric' ? ['Интервал от', 'до', 'Число', '%', 'Накопл. %'] : ['Категория', 'Число', '% от всех', '% заполненных', 'Накопл. %'];
                        const h = doc.createElement('tr');
                        headings.forEach(t => { const c = doc.createElement('th'); c.textContent = t; h.appendChild(c); });
                        ft.appendChild(h);
                        frequencies.forEach((item) => { const row = doc.createElement('tr'); cols.forEach(key => { var _a; const cell = doc.createElement('td'); cell.textContent = String((_a = item[key]) !== null && _a !== void 0 ? _a : '—'); row.appendChild(cell); }); ft.appendChild(row); });
                        body.appendChild(ft);
                    }
                    (q.warnings || []).forEach((warning) => para('Предупреждение: ' + warning));
                }
                if (Array.isArray(s.descriptionResult.groups) && s.descriptionResult.groups.length) {
                    heading('h3', 'Сводки по исследовательским группам');
                    for (const g of s.descriptionResult.groups) {
                        heading('h4', String(g.group || 'Группа'));
                        for (const v of g.variables || []) {
                            para(String(v.column) + ': n = ' + v.n + '; пропуски = ' + v.missing + '; ' + (v.kind === 'numeric' ? Object.entries(v.metrics || {}).map(([k, v]) => (labels[k] || k) + ': ' + v).join('; ') : 'Категории: ' + (v.frequencies || []).map((f) => f.category + ' — ' + f.n).join(', ')));
                        }
                    }
                }
            }
        }
        else
            para('Не проводилась в этом сеансе.');
        heading('h2', '3. Аналитическая задача');
        para('Выбрано: ' + QUICK_GOALS[s.goal].title);
        if (s.preview) {
            if (compact) {
                const node = (_k = s.preview.nodes) === null || _k === void 0 ? void 0 : _k.find((v) => v.node_id === 'main');
                const stats = node === null || node === void 0 ? void 0 : node.statistics;
                if (s.goal === 'describe' && Array.isArray(stats))
                    stats.forEach((v) => { var _a; return para(String(v.column) + ': n = ' + ((_a = v.n) !== null && _a !== void 0 ? _a : '—') + ', среднее = ' + fmt(v.mean) + ', медиана = ' + fmt(v.median) + ', SD = ' + fmt(v.sd)); });
                else if (s.goal === 'correlation')
                    para('Коэффициент связи: ' + fmt(stats === null || stats === void 0 ? void 0 : stats.coefficient) + '; n = ' + ((_l = stats === null || stats === void 0 ? void 0 : stats.n) !== null && _l !== void 0 ? _l : '—') + '; p = ' + pFmt(stats === null || stats === void 0 ? void 0 : stats.p_value));
                else if (s.goal === 'welch' || s.goal === 'paired') {
                    const x = (stats === null || stats === void 0 ? void 0 : stats.result) || {};
                    para('Разница B − A: ' + fmt(x.difference_b_minus_a) + '; p = ' + pFmt(x.p_value) + '; размер эффекта: ' + fmt(x.effect_size) + '; nA = ' + ((_m = x.n_a) !== null && _m !== void 0 ? _m : '—') + '; nB = ' + ((_o = x.n_b) !== null && _o !== void 0 ? _o : '—'));
                }
                else
                    para('График рассчитан. Таблицу и параметры сохраните из полного протокола.');
                const warnings = [...(Array.isArray(stats === null || stats === void 0 ? void 0 : stats.warnings) ? stats.warnings : []), ...(Array.isArray((_p = stats === null || stats === void 0 ? void 0 : stats.assessment) === null || _p === void 0 ? void 0 : _p.warnings) ? stats.assessment.warnings : [])];
                warnings.forEach((w) => para('Предупреждение: ' + w));
            }
            else {
                const pre = doc.createElement('pre');
                pre.textContent = JSON.stringify({ spec: s.preview.spec, nodes: s.preview.nodes, comparisons: s.preview.comparisons || null }, null, 2);
                body.appendChild(pre);
            }
        }
        else
            para('Расчёт ещё не выполнен.');
        heading('h2', '4. История изменений исходных данных (версии)');
        (this.props.versions || []).slice().reverse().forEach((v) => para('Версия ' + v.number + ' · ' + (v.created_at || '') + ' · ' + (v.operation || v.description || 'Снимок набора данных')));
        heading('h2', '5. Ход работы в простом анализе');
        s.events.forEach((e) => para(e.at + ' · ' + e.stage + ' · ' + e.text));
        para('Автоматическая классификация шкал и замены пропусков требуют экспертной проверки. Другие изменения набора данных сохраняются в истории версий проекта.');
        const styles = doc.createElement('style');
        styles.textContent = 'body{font:14px/1.5 Arial,sans-serif;max-width:1100px;margin:32px auto;padding:15px;color:#243e43}table{border-collapse:collapse;width:100%;margin:14px 0}th,td{padding:6px 9px;text-align:left;border:1px solid #bbcaca}pre{white-space:pre-wrap;overflow-wrap:anywhere}h1,h2{color:#176b61}';
        doc.head.appendChild(styles);
        handoffFile(new Blob(['<!doctype html>', doc.documentElement.outerHTML], { type: 'text/html;charset=utf-8' }), compact ? 'Stat_obr_kratkii_otchet.html' : 'Stat_obr_protokol_issledovaniya.html');
    }
    async save() {
        const preview = this.state.preview;
        if (!preview)
            return;
        this.setState({ busy: true, error: '', message: '' });
        try {
            const base = u(this.props.projectId, undefined, '/workflows');
            const wf = await api(base, 'POST', { spec: preview.spec });
            const run = await api(base + '/' + wf.id + '/runs', 'POST', { expected_revision: wf.revision });
            this.setState((prev) => ({ saved: { id: wf.id, runId: run.id }, busy: false, message: 'Результат и схема сохранены в истории проекта.', events: [...prev.events, { stage: 'Сохранение', text: 'Workflow ' + wf.id + ' / запуск ' + run.id, at: new Date().toLocaleString('ru-RU') }] }));
        }
        catch (e) {
            this.setState({ busy: false, error: e.message || String(e) });
        }
    }
    confirmQuality() {
        var _a;
        const audit = this.props.audit;
        if (!audit)
            return;
        if (!this.state.qualityChecked) {
            const event = { stage: 'Качество', text: 'Проверено ' + audit.rows + ' записей, пропусков ' + ((_a = audit.effective_missing) !== null && _a !== void 0 ? _a : audit.missing) + ', дубликатов ' + audit.duplicates, at: new Date().toLocaleString('ru-RU') };
            this.setState((prev) => ({ qualityChecked: true, events: [...prev.events, event] }));
        }
        this.openStage('describe');
    }
    openStage(stage) { this.setState({ stage }); if (typeof window !== 'undefined')
        window.scrollTo(0, 0); }
    render() {
        var _a, _b, _c, _d, _e, _f, _g, _h, _j, _k, _l, _m, _o, _p, _q, _r, _s, _t, _u, _v, _w, _x, _y, _z;
        const s = this.state;
        const m = s.meta;
        const num = (m === null || m === void 0 ? void 0 : m.numeric) || [];
        const cols = (m === null || m === void 0 ? void 0 : m.columns) || [];
        const categories = (m === null || m === void 0 ? void 0 : m.categories) || [];
        const stat = (_b = (_a = s.preview) === null || _a === void 0 ? void 0 : _a.nodes) === null || _b === void 0 ? void 0 : _b.find((x) => x.node_id === 'main');
        const clean = (_d = (_c = s.preview) === null || _c === void 0 ? void 0 : _c.nodes) === null || _d === void 0 ? void 0 : _d.find((x) => x.node_id === 'sensitivity');
        const analysis = stat === null || stat === void 0 ? void 0 : stat.statistics;
        const cleanAnalysis = clean === null || clean === void 0 ? void 0 : clean.statistics;
        const grouping = ['welch', 'paired'].includes(s.goal);
        const options = (arr) => arr.map((c) => React.createElement("option", { key: c, value: c }, c));
        const measured = num;
        return React.createElement("div", { className: "quick-page" },
            React.createElement("div", { className: "quick-context" },
                React.createElement("span", null,
                    "\u0422\u0435\u043A\u0443\u0449\u0430\u044F \u0442\u0430\u0431\u043B\u0438\u0446\u0430: ",
                    React.createElement("strong", null, ((_e = this.props.datasets.find(d => d.id === s.datasetId)) === null || _e === void 0 ? void 0 : _e.name) || 'не выбрана'),
                    m ? ' · ' + m.total + ' строк' : ''),
                React.createElement("div", { className: "quick-view-actions" },
                    React.createElement("div", { className: "quick-detail-switch", role: "group", "aria-label": "\u041E\u0431\u044A\u0451\u043C \u0438\u043D\u0444\u043E\u0440\u043C\u0430\u0446\u0438\u0438 \u0432 \u043F\u0440\u043E\u0441\u0442\u043E\u043C \u0430\u043D\u0430\u043B\u0438\u0437\u0435" },
                        React.createElement("button", { type: "button", "aria-pressed": s.detailLevel === 'brief', className: s.detailLevel === 'brief' ? 'selected' : '', onClick: () => this.setState({ detailLevel: 'brief' }) }, "\u041A\u0440\u0430\u0442\u043A\u043E"),
                        React.createElement("button", { type: "button", "aria-pressed": s.detailLevel === 'full', className: s.detailLevel === 'full' ? 'selected' : '', onClick: () => this.setState({ detailLevel: 'full' }) }, "\u041F\u043E\u0434\u0440\u043E\u0431\u043D\u043E")),
                    React.createElement("button", { className: "btn subtle", onClick: this.props.onAdvanced },
                        "\u0420\u0430\u0441\u0448\u0438\u0440\u0435\u043D\u043D\u044B\u0439 \u0430\u043D\u0430\u043B\u0438\u0437 ",
                        React.createElement(I, { n: "arrow", size: 15 })))),
            this.props.datasets.length ? React.createElement("nav", { className: "quick-research-map", "aria-label": "\u042D\u0442\u0430\u043F\u044B \u043F\u0440\u043E\u0441\u0442\u043E\u0433\u043E \u0430\u043D\u0430\u043B\u0438\u0437\u0430" }, [[1, 'Выбор таблицы', 'data', true], [2, 'Проверка качества', 'quality', s.qualityChecked], [3, 'Описание показателей', 'describe', Boolean(s.descriptionResult)], [4, 'Дополнительный анализ', 'question', Boolean(s.preview)], [5, 'Результат и отчёт', 'result', Boolean(s.preview || s.descriptionResult)]].map((it) => React.createElement("a", { key: it[0], "data-stage": it[2], "aria-label": it[1], "aria-current": s.stage === it[2] ? 'step' : undefined, className: 'quick-map-link ' + (it[3] ? 'completed ' : '') + (s.stage === it[2] ? 'active' : ''), href: '#quick-step-' + it[2], onClick: () => this.openStage(it[2]) },
                React.createElement("span", { className: "quick-map-index", "aria-hidden": "true" }, it[3] ? '✓' : it[0]),
                React.createElement("span", null, it[1])))) : null,
            !this.props.datasets.length ? React.createElement("div", { className: "empty-card" },
                React.createElement("h2", null, "\u0421\u043D\u0430\u0447\u0430\u043B\u0430 \u043D\u0443\u0436\u043D\u0430 \u0442\u0430\u0431\u043B\u0438\u0446\u0430"),
                React.createElement("p", null, "\u0417\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u0435 CSV, Excel \u0438\u043B\u0438 JSON. \u0414\u0430\u043B\u0435\u0435 \u043F\u0440\u043E\u0433\u0440\u0430\u043C\u043C\u0430 \u043F\u043E\u043A\u0430\u0436\u0435\u0442 \u0434\u043E\u0441\u0442\u0443\u043F\u043D\u044B\u0435 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0438 \u0438 \u043F\u0440\u0435\u0434\u043B\u043E\u0436\u0438\u0442 \u0437\u0430\u0434\u0430\u0447\u0438."),
                React.createElement("button", { className: "btn primary", onClick: this.props.onData }, "\u0417\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u044C \u0434\u0430\u043D\u043D\u044B\u0435")) : React.createElement("div", { className: "quick-steps" },
                React.createElement("section", { hidden: s.stage !== 'data', id: "quick-step-data", className: "panel quick-step quick-step-data" },
                    React.createElement("div", { className: "quick-step-top" },
                        React.createElement("span", { className: "quick-num" }, "1"),
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u0418\u0441\u0445\u043E\u0434\u043D\u0430\u044F \u0442\u0430\u0431\u043B\u0438\u0446\u0430"),
                            React.createElement("p", null, "\u041F\u0440\u043E\u0432\u0435\u0440\u044C\u0442\u0435 \u043D\u0430\u0437\u0432\u0430\u043D\u0438\u0435 \u0442\u0430\u0431\u043B\u0438\u0446\u044B \u0438 \u043F\u0435\u0440\u0432\u044B\u0435 \u0441\u0442\u0440\u043E\u043A\u0438 \u043F\u0435\u0440\u0435\u0434 \u0430\u043D\u0430\u043B\u0438\u0437\u043E\u043C."))),
                    field('Таблица', React.createElement("select", { "aria-label": "\u0422\u0430\u0431\u043B\u0438\u0446\u0430 \u0431\u044B\u0441\u0442\u0440\u043E\u0433\u043E \u0430\u043D\u0430\u043B\u0438\u0437\u0430", value: s.datasetId, onChange: (e) => { this.load(e.target.value); this.props.onChooseDataset(e.target.value); } }, this.props.datasets.map(d => React.createElement("option", { key: d.id, value: d.id },
                        d.name,
                        " \u00B7 \u0432\u0435\u0440\u0441\u0438\u044F ",
                        d.current_version)))),
                    m ? React.createElement("div", { className: "quick-meta" },
                        chip(m.total + ' строк', 'teal'),
                        chip(cols.length + ' столбцов'),
                        chip(num.length + ' числовых показателей'),
                        !num.length ? React.createElement("span", { className: "stat-issue" }, "\u0410\u0432\u0442\u043E\u043C\u0430\u0442\u0438\u0447\u0435\u0441\u043A\u0438 \u043D\u0435 \u0440\u0430\u0441\u043F\u043E\u0437\u043D\u0430\u043D\u044B \u043A\u043E\u043B\u0438\u0447\u0435\u0441\u0442\u0432\u0435\u043D\u043D\u044B\u0435 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0438 \u2014 \u043F\u0440\u043E\u0432\u0435\u0440\u044C\u0442\u0435 \u0442\u0438\u043F\u044B \u0441\u0442\u043E\u043B\u0431\u0446\u043E\u0432.") : null) : React.createElement("p", { className: "text-note" }, "\u0417\u0430\u0433\u0440\u0443\u0436\u0430\u0435\u043C \u043F\u0430\u0441\u043F\u043E\u0440\u0442 \u0442\u0430\u0431\u043B\u0438\u0446\u044B\u2026"),
                    ((_f = m === null || m === void 0 ? void 0 : m.rows) === null || _f === void 0 ? void 0 : _f.length) ? React.createElement("details", { className: "quick-table-sample" },
                        React.createElement("summary", null, "\u041F\u043E\u0441\u043C\u043E\u0442\u0440\u0435\u0442\u044C \u043F\u0435\u0440\u0432\u044B\u0435 \u0441\u0442\u0440\u043E\u043A\u0438"),
                        React.createElement("div", { className: "data-scroll" },
                            React.createElement("table", { className: "data-table" },
                                React.createElement("thead", null,
                                    React.createElement("tr", null, cols.map(c => React.createElement("th", { key: c }, c)))),
                                React.createElement("tbody", null, m.rows.slice(0, 3).map((row, i) => React.createElement("tr", { key: i }, cols.map(c => React.createElement("td", { key: c }, exactCell(row[c]))))))))) : null),
                React.createElement("section", { hidden: s.stage !== 'quality', id: "quick-step-quality", className: "panel quick-step quick-step-quality" },
                    React.createElement("div", { className: "quick-step-top" },
                        React.createElement("span", { className: "quick-num" }, "2"),
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u041F\u0440\u043E\u0432\u0435\u0440\u044C\u0442\u0435 \u043A\u0430\u0447\u0435\u0441\u0442\u0432\u043E \u0434\u0430\u043D\u043D\u044B\u0445"),
                            React.createElement("p", null, "\u041F\u0440\u043E\u0432\u0435\u0440\u044C\u0442\u0435 \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u0438, \u043F\u043E\u0432\u0442\u043E\u0440\u044B \u0438 \u0442\u0438\u043F\u044B \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0435\u0439. \u0418\u0441\u043F\u0440\u0430\u0432\u043B\u044F\u0442\u044C \u0432\u0441\u0451 \u043D\u0435\u043E\u0431\u044F\u0437\u0430\u0442\u0435\u043B\u044C\u043D\u043E \u2014 \u0441\u043D\u0430\u0447\u0430\u043B\u0430 \u043E\u0446\u0435\u043D\u0438\u0442\u0435 \u0432\u043B\u0438\u044F\u043D\u0438\u0435 \u043D\u0430 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u0435."))),
                    this.props.audit ? React.createElement("div", null,
                        React.createElement("div", { className: "quick-meta" },
                            chip('Пропуски: ' + ((_g = this.props.audit.effective_missing) !== null && _g !== void 0 ? _g : this.props.audit.missing), ((_h = this.props.audit.effective_missing) !== null && _h !== void 0 ? _h : this.props.audit.missing) ? 'warning' : 'teal'),
                            chip('Полные дубли: ' + this.props.audit.duplicates, this.props.audit.duplicates ? 'warning' : 'teal'),
                            chip('Строк: ' + this.props.audit.rows)),
                        React.createElement("div", { className: "quick-quality-tools" }, this.props.qualityTools),
                        React.createElement("div", { className: "quick-quality-summary" },
                            React.createElement("div", null,
                                React.createElement("strong", null, "\u0427\u0442\u043E \u043D\u0443\u0436\u043D\u043E \u043F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C"),
                                React.createElement("small", null, "\u041F\u043E\u043D\u044F\u0442\u043D\u044B\u0435 \u043D\u0430\u0437\u0432\u0430\u043D\u0438\u044F \u0442\u0438\u043F\u043E\u0432 \u2014 \u043F\u0440\u0435\u0434\u0432\u0430\u0440\u0438\u0442\u0435\u043B\u044C\u043D\u0430\u044F \u043F\u043E\u0434\u0441\u043A\u0430\u0437\u043A\u0430, \u0430 \u043D\u0435 \u043E\u043A\u043E\u043D\u0447\u0430\u0442\u0435\u043B\u044C\u043D\u043E\u0435 \u0440\u0435\u0448\u0435\u043D\u0438\u0435.")),
                            (this.props.audit.friendly_columns || []).filter((x) => x.missing || x.warning).length === 0 ? React.createElement("p", null, "\u041F\u0440\u043E\u0431\u043B\u0435\u043C \u043F\u043E \u0430\u0432\u0442\u043E\u043C\u0430\u0442\u0438\u0447\u0435\u0441\u043A\u043E\u0439 \u043F\u0440\u043E\u0432\u0435\u0440\u043A\u0435 \u043D\u0435 \u043D\u0430\u0439\u0434\u0435\u043D\u043E. \u041F\u0440\u043E\u0432\u0435\u0440\u044C\u0442\u0435 \u0441\u043C\u044B\u0441\u043B \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0435\u0439.") : React.createElement("ul", null, (this.props.audit.friendly_columns || []).filter((x) => x.missing || x.warning).slice(0, s.detailLevel === 'brief' ? 4 : undefined).map((x) => React.createElement("li", { key: x.name },
                                React.createElement("strong", null, x.name),
                                " \u00B7 ",
                                x.friendly_type,
                                x.missing ? ' · ' + x.missing + ' пропусков' : '',
                                " ",
                                React.createElement("small", null, x.warning || 'Проверьте измерительную шкалу')))),
                            React.createElement("details", { className: "quick-type-details", open: s.detailLevel === 'full' || s.typeDetailsOpen, onToggle: (e) => { if (s.detailLevel === 'brief' && e.currentTarget.open !== s.typeDetailsOpen)
                                    this.setState({ typeDetailsOpen: e.currentTarget.open }); } },
                                React.createElement("summary", null,
                                    "\u041F\u043E\u043A\u0430\u0437\u0430\u0442\u044C \u0442\u0438\u043F\u044B \u0432\u0441\u0435\u0445 ",
                                    ((_j = this.props.audit.friendly_columns) === null || _j === void 0 ? void 0 : _j.length) || 0,
                                    " \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0435\u0439"),
                                React.createElement("div", { className: "data-scroll" },
                                    React.createElement("table", { className: "data-table" },
                                        React.createElement("thead", null,
                                            React.createElement("tr", null,
                                                React.createElement("th", null, "\u041F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C"),
                                                React.createElement("th", null, "\u041F\u0440\u0435\u0434\u043F\u043E\u043B\u0430\u0433\u0430\u0435\u043C\u044B\u0439 \u0442\u0438\u043F"),
                                                React.createElement("th", null, "\u041F\u0440\u043E\u043F\u0443\u0441\u043A\u0438"),
                                                React.createElement("th", null, "\u041F\u0440\u043E\u0432\u0435\u0440\u043A\u0430"))),
                                        React.createElement("tbody", null, (this.props.audit.friendly_columns || []).map((x) => React.createElement("tr", { key: x.name },
                                            React.createElement("td", null, x.name),
                                            React.createElement("td", null, x.friendly_type),
                                            React.createElement("td", null, x.missing),
                                            React.createElement("td", null, x.warning || 'Проверить смысл переменной'))))))))) : React.createElement("p", { className: "text-note" }, "\u041F\u043E\u0434\u0433\u043E\u0442\u0430\u0432\u043B\u0438\u0432\u0430\u0435\u043C \u0440\u0435\u043A\u043E\u043C\u0435\u043D\u0434\u0430\u0446\u0438\u0438 \u043F\u043E \u043A\u0430\u0447\u0435\u0441\u0442\u0432\u0443\u2026")),
                React.createElement("section", { hidden: s.stage !== 'describe', id: "quick-step-describe", className: "quick-description-stage quick-step quick-step-describe" },
                    React.createElement("div", { className: "quick-step-top" },
                        React.createElement("span", { className: "quick-num" }, "3"),
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u041E\u043F\u0438\u0441\u0430\u0442\u0435\u043B\u044C\u043D\u0430\u044F \u0441\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u043A\u0430"),
                            React.createElement("p", null, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u043D\u0443\u0436\u043D\u044B\u0435 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0438, \u043F\u043E\u043B\u0443\u0447\u0438\u0442\u0435 \u0445\u0430\u0440\u0430\u043A\u0442\u0435\u0440\u0438\u0441\u0442\u0438\u043A\u0438 \u0438 \u0433\u0440\u0430\u0444\u0438\u043A\u0438, \u043D\u0435 \u043F\u0435\u0440\u0435\u0445\u043E\u0434\u044F \u0432 \u0434\u0440\u0443\u0433\u043E\u0439 \u0440\u0430\u0437\u0434\u0435\u043B."))),
                    m ? React.createElement(DescriptiveStudioView, { key: s.datasetId + '|' + (((_k = m.dataset) === null || _k === void 0 ? void 0 : _k.current_version) || ''), projectId: this.props.projectId, datasets: this.props.datasets, defaultDatasetId: s.datasetId, compact: s.detailLevel === 'brief', onRequestFull: () => this.setState({ detailLevel: 'full' }), onResult: (v) => this.recordDescription(v) }) : null),
                React.createElement("section", { hidden: s.stage !== 'question', id: "quick-step-question", className: "panel quick-step quick-step-question" },
                    React.createElement("div", { className: "quick-step-top" },
                        React.createElement("span", { className: "quick-num" }, "4"),
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u0427\u0442\u043E \u0435\u0449\u0451 \u0445\u043E\u0442\u0438\u0442\u0435 \u0443\u0437\u043D\u0430\u0442\u044C?"),
                            React.createElement("p", null, "\u041D\u0435\u043E\u0431\u044F\u0437\u0430\u0442\u0435\u043B\u044C\u043D\u044B\u0439 \u044D\u0442\u0430\u043F: \u0441\u0440\u0430\u0432\u043D\u0438\u0442\u0435 \u0433\u0440\u0443\u043F\u043F\u044B, \u043F\u0440\u043E\u0432\u0435\u0440\u044C\u0442\u0435 \u0441\u0432\u044F\u0437\u044C \u0438\u043B\u0438 \u043F\u043E\u0441\u0442\u0440\u043E\u0439\u0442\u0435 \u0433\u0440\u0430\u0444\u0438\u043A."))),
                    React.createElement("div", { className: "quick-goals" }, Object.keys(QUICK_GOALS).map(goal => React.createElement("button", { className: 'quick-goal ' + (s.goal === goal ? 'active' : ''), key: goal, onClick: () => this.selected('goal', goal) },
                        React.createElement(I, { n: QUICK_GOALS[goal].icon, size: 17 }),
                        React.createElement("strong", null, QUICK_GOALS[goal].title)))),
                    React.createElement("p", { className: "quick-goal-explainer" }, QUICK_GOALS[s.goal].subtitle),
                    m ? React.createElement("div", { className: "quick-controls" },
                        field('Показатель', React.createElement("select", { "aria-label": "\u041F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C \u0431\u044B\u0441\u0442\u0440\u043E\u0433\u043E \u0430\u043D\u0430\u043B\u0438\u0437\u0430", value: s.outcome, onChange: (e) => this.selected('outcome', e.target.value) }, options(measured)), 'Показатели определены по всей таблице. Если поле отсутствует, проверьте его тип и пустые значения в паспорте переменных.'),
                        s.goal === 'correlation' ? field('Второй показатель', React.createElement("select", { "aria-label": "\u0412\u0442\u043E\u0440\u043E\u0439 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C", value: s.second, onChange: (e) => this.selected('second', e.target.value) },
                            React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C"),
                            options(measured.filter((c) => c !== s.outcome)))) : null,
                        grouping ? React.createElement("div", { className: "quick-group-fields" },
                            field('Столбец с группами / условиями', React.createElement("select", { "aria-label": "\u0421\u0442\u043E\u043B\u0431\u0435\u0446 \u0433\u0440\u0443\u043F\u043F \u0431\u044B\u0441\u0442\u0440\u043E\u0433\u043E \u0430\u043D\u0430\u043B\u0438\u0437\u0430", value: s.group, onChange: (e) => this.updateGroup(e.target.value) },
                                React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u043F\u043E\u043B\u0435"),
                                options(categories))),
                            field('Первая группа / до', React.createElement("select", { "aria-label": "\u0413\u0440\u0443\u043F\u043F\u0430 A \u0431\u044B\u0441\u0442\u0440\u043E\u0433\u043E \u0430\u043D\u0430\u043B\u0438\u0437\u0430", value: s.a, onChange: (e) => this.selected('a', e.target.value) }, options(this.categoryValues(s.group)))),
                            field('Вторая группа / после', React.createElement("select", { "aria-label": "\u0413\u0440\u0443\u043F\u043F\u0430 B \u0431\u044B\u0441\u0442\u0440\u043E\u0433\u043E \u0430\u043D\u0430\u043B\u0438\u0437\u0430", value: s.b, onChange: (e) => this.selected('b', e.target.value) }, options(this.categoryValues(s.group))))) : null,
                        s.goal === 'correlation' ? field('Метод связи', React.createElement("select", { "aria-label": "\u041C\u0435\u0442\u043E\u0434 \u0431\u044B\u0441\u0442\u0440\u043E\u0433\u043E \u0430\u043D\u0430\u043B\u0438\u0437\u0430", value: s.method, onChange: (e) => this.selected('method', e.target.value) },
                            React.createElement("option", { value: "pearson" }, "\u041F\u0438\u0440\u0441\u043E\u043D \u2014 \u043B\u0438\u043D\u0435\u0439\u043D\u0430\u044F \u0441\u0432\u044F\u0437\u044C"),
                            React.createElement("option", { value: "spearman" }, "\u0421\u043F\u0438\u0440\u043C\u0435\u043D \u2014 \u0440\u0430\u043D\u0433\u043E\u0432\u0430\u044F \u0441\u0432\u044F\u0437\u044C"))) : null,
                        (['correlation', 'welch', 'paired'].includes(s.goal)) ? field('ID наблюдения / участника', React.createElement("select", { "aria-label": "\u0418\u0434\u0435\u043D\u0442\u0438\u0444\u0438\u043A\u0430\u0442\u043E\u0440 \u0431\u044B\u0441\u0442\u0440\u043E\u0433\u043E \u0430\u043D\u0430\u043B\u0438\u0437\u0430", value: s.subject, onChange: (e) => this.selected('subject', e.target.value) },
                            React.createElement("option", { value: "" }, "\u041D\u0435 \u0443\u043A\u0430\u0437\u0430\u043D"),
                            options(cols)), 'Измеряли одних и тех же людей до и после? Выберите столбец, в котором у человека одинаковый ID в обоих визитах. Для независимых — рекомендуем.') : null) : null,
                    s.detailLevel === 'full' ? React.createElement("label", { className: "quick-optional" },
                        React.createElement("input", { type: "checkbox", checked: s.sensitivity, onChange: (e) => this.selected('sensitivity', e.target.checked) }),
                        React.createElement("span", null,
                            React.createElement("strong", null, "\u0421\u0440\u0430\u0432\u043D\u0438\u0442\u044C \u0441 \u043F\u043E\u043B\u043D\u043E\u0439 \u043E\u0447\u0438\u0441\u0442\u043A\u043E\u0439 \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u043E\u0432"),
                            React.createElement("small", null, "\u0414\u043E\u043F\u043E\u043B\u043D\u0438\u0442\u0435\u043B\u044C\u043D\u0430\u044F \u0432\u0435\u0442\u043A\u0430 \u0438\u0441\u043A\u043B\u044E\u0447\u0438\u0442 \u0441\u0442\u0440\u043E\u043A\u0438 \u0441 \u043B\u044E\u0431\u044B\u043C\u0438 \u043F\u0443\u0441\u0442\u044B\u043C\u0438 \u043F\u043E\u043B\u044F\u043C\u0438. \u042D\u0442\u043E \u0430\u043D\u0430\u043B\u0438\u0437 \u0447\u0443\u0432\u0441\u0442\u0432\u0438\u0442\u0435\u043B\u044C\u043D\u043E\u0441\u0442\u0438, \u0430 \u043D\u0435 \u0441\u043F\u043E\u0441\u043E\u0431 \u043F\u043E\u043B\u0443\u0447\u0438\u0442\u044C \u0431\u043E\u043B\u0435\u0435 \u0432\u044B\u0433\u043E\u0434\u043D\u043E\u0435 p-value."))) : s.sensitivity ? React.createElement("p", { className: "quick-brief-note" }, "\u0412\u043A\u043B\u044E\u0447\u0451\u043D \u0430\u043D\u0430\u043B\u0438\u0437 \u0447\u0443\u0432\u0441\u0442\u0432\u0438\u0442\u0435\u043B\u044C\u043D\u043E\u0441\u0442\u0438. \u0414\u043B\u044F \u0438\u0437\u043C\u0435\u043D\u0435\u043D\u0438\u044F \u043F\u0435\u0440\u0435\u0439\u0434\u0438\u0442\u0435 \u0432 \u0440\u0435\u0436\u0438\u043C \u00AB\u041F\u043E\u0434\u0440\u043E\u0431\u043D\u043E\u00BB.") : null),
                React.createElement("section", { hidden: s.stage !== 'result', id: "quick-step-result", className: "panel quick-step quick-step-result" },
                    React.createElement("div", { className: "quick-step-top" },
                        React.createElement("span", { className: "quick-num" }, "5"),
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u0420\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442 \u0438 \u043F\u0440\u043E\u0442\u043E\u043A\u043E\u043B"),
                            React.createElement("p", null, "\u0420\u0430\u0441\u0441\u0447\u0438\u0442\u0430\u0439\u0442\u0435 \u0432\u044B\u0431\u0440\u0430\u043D\u043D\u0443\u044E \u0437\u0430\u0434\u0430\u0447\u0443 \u0438\u043B\u0438 \u0441\u043A\u0430\u0447\u0430\u0439\u0442\u0435 \u043F\u0440\u043E\u0442\u043E\u043A\u043E\u043B \u0443\u0436\u0435 \u0432\u044B\u043F\u043E\u043B\u043D\u0435\u043D\u043D\u044B\u0445 \u044D\u0442\u0430\u043F\u043E\u0432."))),
                    React.createElement("div", { className: "form-actions" },
                        React.createElement("button", { className: "btn secondary", disabled: s.busy || !m, onClick: () => this.preview() },
                            s.busy ? 'Вычисляем…' : s.preview ? 'Повторить расчёт' : 'Рассчитать',
                            " ",
                            React.createElement(I, { n: "arrow", size: 15 })),
                        s.preview ? React.createElement("button", { className: "btn secondary", disabled: s.busy || Boolean(s.saved), onClick: () => this.save() }, s.saved ? 'Сохранено' : 'Сохранить расчёт и схему') : null),
                    s.error ? React.createElement("div", { className: "stat-issue critical", role: "alert" },
                        React.createElement(I, { n: "alert", size: 17 }),
                        React.createElement("div", null,
                            React.createElement("strong", null, "\u041D\u0435 \u0443\u0434\u0430\u043B\u043E\u0441\u044C \u0432\u044B\u043F\u043E\u043B\u043D\u0438\u0442\u044C \u0440\u0430\u0441\u0447\u0451\u0442."),
                            React.createElement("p", null, typeof s.error === 'string' ? s.error : 'Ошибка обработки ответа сервера.'),
                            React.createElement("small", null, "\u041F\u0440\u043E\u0432\u0435\u0440\u044C\u0442\u0435 \u0432\u044B\u0431\u0440\u0430\u043D\u043D\u044B\u0435 \u043F\u043E\u043B\u044F, \u043D\u0430\u043B\u0438\u0447\u0438\u0435 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0439 \u0438 \u0441\u0442\u0440\u0443\u043A\u0442\u0443\u0440\u0443 \u043F\u043E\u0432\u0442\u043E\u0440\u043D\u044B\u0445 \u0438\u0437\u043C\u0435\u0440\u0435\u043D\u0438\u0439. \u0414\u0430\u043D\u043D\u044B\u0435 \u043D\u0435 \u0438\u0437\u043C\u0435\u043D\u0435\u043D\u044B."))) : null,
                    s.message ? React.createElement("div", { className: "note-strip", role: "status" },
                        React.createElement(I, { n: "check" }),
                        s.message) : null,
                    stat ? React.createElement("div", { className: "quick-result", "data-testid": "quick-result" },
                        React.createElement("h3", null, "\u041E\u0441\u043D\u043E\u0432\u043D\u043E\u0439 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442"),
                        React.createElement("p", null, (_l = this.props.datasets.find(d => d.id === s.datasetId)) === null || _l === void 0 ? void 0 :
                            _l.name,
                            " \u00B7 \u0432\u0435\u0440\u0441\u0438\u044F ", (_m = m === null || m === void 0 ? void 0 : m.dataset) === null || _m === void 0 ? void 0 :
                            _m.current_version,
                            " \u00B7 \u0441\u0442\u0440\u043E\u043A \u0432 \u0442\u0430\u0431\u043B\u0438\u0446\u0435 ", m === null || m === void 0 ? void 0 :
                            m.total),
                        s.goal === 'describe' ? React.createElement("div", { className: "data-scroll" },
                            React.createElement("table", { className: "data-table" },
                                React.createElement("thead", null,
                                    React.createElement("tr", null,
                                        React.createElement("th", null, "\u041F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C"),
                                        React.createElement("th", null, "\u0427\u0438\u0441\u043B\u043E \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0439"),
                                        React.createElement("th", null, "\u0421\u0440\u0435\u0434\u043D\u0435\u0435"),
                                        React.createElement("th", null, "\u041C\u0435\u0434\u0438\u0430\u043D\u0430"),
                                        React.createElement("th", null, "\u0421\u0442\u0430\u043D\u0434\u0430\u0440\u0442\u043D\u043E\u0435 \u043E\u0442\u043A\u043B\u043E\u043D\u0435\u043D\u0438\u0435"),
                                        React.createElement("th", null, "\u041F\u0440\u043E\u043F\u0443\u0441\u043A\u043E\u0432"))),
                                React.createElement("tbody", null, (Array.isArray(analysis) ? analysis : []).map((a) => React.createElement("tr", { key: a.column },
                                    React.createElement("td", null, a.column),
                                    React.createElement("td", null, a.n),
                                    React.createElement("td", null, fmt(a.mean)),
                                    React.createElement("td", null, fmt(a.median)),
                                    React.createElement("td", null, fmt(a.sd)),
                                    React.createElement("td", null, a.missing)))))) : null,
                        s.goal === 'correlation' ? React.createElement("div", { className: "quick-metrics" },
                            React.createElement("div", null,
                                React.createElement("small", null, "\u041A\u043E\u0440\u0440\u0435\u043B\u044F\u0446\u0438\u044F"),
                                React.createElement("strong", null, fmt(analysis === null || analysis === void 0 ? void 0 : analysis.coefficient))),
                            React.createElement("div", null,
                                React.createElement("small", null, "\u0427\u0438\u0441\u043B\u043E \u043F\u043E\u043B\u043D\u044B\u0445 \u043F\u0430\u0440"),
                                React.createElement("strong", null, (_o = analysis === null || analysis === void 0 ? void 0 : analysis.n) !== null && _o !== void 0 ? _o : '—')),
                            React.createElement("div", null,
                                React.createElement("small", null, "p-value"),
                                React.createElement("strong", null, pFmt(analysis === null || analysis === void 0 ? void 0 : analysis.p_value)))) : null,
                        s.goal === 'correlation' && (analysis === null || analysis === void 0 ? void 0 : analysis.method) === 'spearman' && !(analysis === null || analysis === void 0 ? void 0 : analysis.p_method) ? React.createElement("p", { className: "text-note" }, "\u0418\u0441\u0442\u043E\u0440\u0438\u0447\u0435\u0441\u043A\u0438\u0439 \u0440\u0430\u0441\u0447\u0451\u0442: \u043C\u0435\u0442\u043E\u0434 p-value \u043D\u0435 \u0437\u0430\u0444\u0438\u043A\u0441\u0438\u0440\u043E\u0432\u0430\u043D. \u041F\u0435\u0440\u0435\u0441\u0447\u0438\u0442\u0430\u0439\u0442\u0435 \u043F\u043E \u0438\u0441\u0445\u043E\u0434\u043D\u044B\u043C \u0434\u0430\u043D\u043D\u044B\u043C.") : null,
                        grouping ? React.createElement("div", { className: "quick-metrics" },
                            React.createElement("div", null,
                                React.createElement("small", null, "\u0420\u0430\u0437\u043D\u0438\u0446\u0430 B \u2212 A"),
                                React.createElement("strong", null, fmt((_p = analysis === null || analysis === void 0 ? void 0 : analysis.result) === null || _p === void 0 ? void 0 : _p.difference_b_minus_a))),
                            s.detailLevel === 'full' ? React.createElement("div", null,
                                React.createElement("small", null, "95% \u0414\u0418: \u043D\u0438\u0436\u043D\u044F\u044F \u0433\u0440\u0430\u043D\u0438\u0446\u0430"),
                                React.createElement("strong", null, fmt((_q = analysis === null || analysis === void 0 ? void 0 : analysis.result) === null || _q === void 0 ? void 0 : _q.ci_low))) : null,
                            s.detailLevel === 'full' ? React.createElement("div", null,
                                React.createElement("small", null, "95% \u0414\u0418: \u0432\u0435\u0440\u0445\u043D\u044F\u044F \u0433\u0440\u0430\u043D\u0438\u0446\u0430"),
                                React.createElement("strong", null, fmt((_r = analysis === null || analysis === void 0 ? void 0 : analysis.result) === null || _r === void 0 ? void 0 : _r.ci_high))) : null,
                            React.createElement("div", null,
                                React.createElement("small", null, "p-value"),
                                React.createElement("strong", null, pFmt((_s = analysis === null || analysis === void 0 ? void 0 : analysis.result) === null || _s === void 0 ? void 0 : _s.p_value))),
                            React.createElement("div", null,
                                React.createElement("small", null, "\u0420\u0430\u0437\u043C\u0435\u0440 \u044D\u0444\u0444\u0435\u043A\u0442\u0430"),
                                React.createElement("strong", null, fmt((_t = analysis === null || analysis === void 0 ? void 0 : analysis.result) === null || _t === void 0 ? void 0 : _t.effect_size)))) : null,
                        grouping && (analysis === null || analysis === void 0 ? void 0 : analysis.assessment) ? React.createElement("div", { className: "quick-method-notes" },
                            React.createElement("strong", null, "\u041F\u0440\u043E\u0432\u0435\u0440\u043A\u0430 \u0441\u0442\u0440\u0443\u043A\u0442\u0443\u0440\u044B \u0441\u0440\u0430\u0432\u043D\u0435\u043D\u0438\u044F"),
                            React.createElement("div", { className: "quick-meta" },
                                chip('Группа A: ' + ((_u = analysis.result) === null || _u === void 0 ? void 0 : _u.n_a)),
                                chip('Группа B: ' + ((_v = analysis.result) === null || _v === void 0 ? void 0 : _v.n_b)),
                                ((_w = analysis.result) === null || _w === void 0 ? void 0 : _w.n_pairs) ? chip('Пар: ' + analysis.result.n_pairs, 'teal') : null),
                            (Array.isArray(analysis.assessment.warnings) ? analysis.assessment.warnings : []).map((w, i) => React.createElement("p", { key: i },
                                React.createElement(I, { n: "alert", size: 15 }),
                                " ",
                                w))) : null,
                        s.goal === 'correlation' && ((_x = analysis === null || analysis === void 0 ? void 0 : analysis.warnings) === null || _x === void 0 ? void 0 : _x.length) ? React.createElement("div", { className: "quick-method-notes" },
                            React.createElement("strong", null, "\u041D\u0430 \u0447\u0442\u043E \u043E\u0431\u0440\u0430\u0442\u0438\u0442\u044C \u0432\u043D\u0438\u043C\u0430\u043D\u0438\u0435"),
                            (Array.isArray(analysis.warnings) ? analysis.warnings : []).map((w, i) => React.createElement("p", { key: i },
                                React.createElement(I, { n: "alert", size: 15 }),
                                " ",
                                w))) : null,
                        s.goal === 'chart' && Array.isArray((_y = stat.chart) === null || _y === void 0 ? void 0 : _y.items) ? React.createElement("div", { className: "wf-chart" },
                            React.createElement("h4", null, stat.chart.title),
                            React.createElement("div", { className: "wf-chart-bars" }, stat.chart.items.slice(0, 200).map((x, i) => React.createElement("div", { className: "wf-chart-row", key: i },
                                React.createElement("span", null, x.label),
                                React.createElement("div", { className: "wf-chart-track" },
                                    React.createElement("div", { className: "wf-chart-fill", style: { width: Math.max(0, 100 * x.value / Math.max(1, ...stat.chart.items.map((v) => v.value))) + '%' } })),
                                React.createElement("strong", null, x.value))))) : null,
                        clean ? React.createElement("div", { className: "quick-metrics" },
                            React.createElement("div", null,
                                React.createElement("small", null, "\u0421\u0442\u0440\u043E\u043A \u043F\u043E\u0441\u043B\u0435 \u0441\u0442\u0440\u043E\u0433\u043E\u0439 \u043E\u0447\u0438\u0441\u0442\u043A\u0438"),
                                React.createElement("strong", null, clean.rows)),
                            React.createElement("div", null,
                                React.createElement("small", null, "\u0423\u0434\u0430\u043B\u0435\u043D\u043E \u0441\u0442\u0440\u043E\u043A"),
                                React.createElement("strong", null, m.total - clean.rows))) : null,
                        (s.detailLevel === 'full' ? (Array.isArray((_z = s.preview.comparisons) === null || _z === void 0 ? void 0 : _z.groups) ? s.preview.comparisons.groups : []) : []).filter((g) => g && Array.isArray(g.scenarios)).map((g, i) => React.createElement("div", { className: "quick-comparison", key: i },
                            React.createElement("h4", null,
                                "\u0421\u0440\u0430\u0432\u043D\u0435\u043D\u0438\u0435 \u0441\u0446\u0435\u043D\u0430\u0440\u0438\u0435\u0432: ",
                                g.metric),
                            React.createElement("div", { className: "data-scroll" },
                                React.createElement("table", { className: "data-table" },
                                    React.createElement("thead", null,
                                        React.createElement("tr", null,
                                            React.createElement("th", null, "\u0412\u0435\u0442\u043A\u0430"),
                                            React.createElement("th", null, "N"),
                                            React.createElement("th", null, "\u041E\u0446\u0435\u043D\u043A\u0430"),
                                            React.createElement("th", null, "p-value"))),
                                    React.createElement("tbody", null, g.scenarios.map((v) => { var _a; return React.createElement("tr", { key: v.node_id },
                                        React.createElement("td", null, v.label),
                                        React.createElement("td", null, (_a = v.n) !== null && _a !== void 0 ? _a : '—'),
                                        React.createElement("td", null, fmt(v.estimate)),
                                        React.createElement("td", null, v.p_value === null ? '—' : pFmt(v.p_value))); })))),
                            React.createElement("p", { className: "text-note" }, s.preview.comparisons.notice))),
                        React.createElement("div", { className: "form-actions" },
                            React.createElement("button", { className: "btn secondary", onClick: () => this.downloadResult() }, "\u0421\u043A\u0430\u0447\u0430\u0442\u044C \u044D\u0442\u043E\u0442 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442"),
                            s.detailLevel === 'full' ? React.createElement("button", { className: "btn secondary", onClick: () => this.excludedRows(1) }, "\u041F\u043E\u0441\u043C\u043E\u0442\u0440\u0435\u0442\u044C \u0438\u0441\u043A\u043B\u044E\u0447\u0451\u043D\u043D\u044B\u0435 \u0441\u0442\u0440\u043E\u043A\u0438") : null),
                        s.detailLevel === 'full' && s.excluded ? React.createElement("div", { className: "quick-exclusions" },
                            React.createElement("p", null,
                                "\u0418\u0441\u043A\u043B\u044E\u0447\u0435\u043D\u043E \u0438\u0437 \u043E\u0441\u043D\u043E\u0432\u043D\u043E\u0433\u043E \u0440\u0430\u0441\u0447\u0451\u0442\u0430: ",
                                s.excluded.total,
                                " \u0441\u0442\u0440\u043E\u043A."),
                            s.excluded.rows.map((r) => React.createElement("p", { key: r.row },
                                "\u0421\u0442\u0440\u043E\u043A\u0430 \u0434\u0430\u043D\u043D\u044B\u0445 ",
                                r.row,
                                " \u00B7 ",
                                r.reason)),
                            s.excluded.page > 1 ? React.createElement("button", { onClick: () => this.excludedRows(s.excluded.page - 1) }, "\u041D\u0430\u0437\u0430\u0434") : null,
                            s.excluded.page * 50 < s.excluded.total ? React.createElement("button", { onClick: () => this.excludedRows(s.excluded.page + 1) }, "\u0414\u0430\u043B\u0435\u0435") : null) : null,
                        React.createElement("details", { className: "quick-explain" },
                            React.createElement("summary", null, "\u0427\u0442\u043E \u043E\u0437\u043D\u0430\u0447\u0430\u044E\u0442 \u044D\u0442\u0438 \u0447\u0438\u0441\u043B\u0430?"),
                            React.createElement("p", null, "p-value \u043D\u0435 \u044F\u0432\u043B\u044F\u0435\u0442\u0441\u044F \u0432\u0435\u0440\u043E\u044F\u0442\u043D\u043E\u0441\u0442\u044C\u044E \u0438\u0441\u0442\u0438\u043D\u043D\u043E\u0441\u0442\u0438 \u0433\u0438\u043F\u043E\u0442\u0435\u0437\u044B. \u0414\u043E\u0432\u0435\u0440\u0438\u0442\u0435\u043B\u044C\u043D\u044B\u0439 \u0438\u043D\u0442\u0435\u0440\u0432\u0430\u043B \u0445\u0430\u0440\u0430\u043A\u0442\u0435\u0440\u0438\u0437\u0443\u0435\u0442 \u0442\u043E\u0447\u043D\u043E\u0441\u0442\u044C \u043E\u0446\u0435\u043D\u043A\u0438 \u0432 \u0440\u0430\u043C\u043A\u0430\u0445 \u0432\u044B\u0431\u0440\u0430\u043D\u043D\u043E\u0439 \u043C\u043E\u0434\u0435\u043B\u0438. \u0420\u0430\u0437\u043B\u0438\u0447\u0438\u0435 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u043E\u0432 \u043F\u043E\u0441\u043B\u0435 \u043E\u0447\u0438\u0441\u0442\u043A\u0438 \u043C\u043E\u0436\u0435\u0442 \u0431\u044B\u0442\u044C \u0441\u0432\u044F\u0437\u0430\u043D\u043E \u0441 \u0438\u0437\u043C\u0435\u043D\u0435\u043D\u0438\u0435\u043C \u0441\u043E\u0441\u0442\u0430\u0432\u0430 \u043D\u0430\u0431\u043B\u044E\u0434\u0435\u043D\u0438\u0439."),
                            React.createElement("p", null, "\u041F\u0440\u043E\u0433\u0440\u0430\u043C\u043C\u0430 \u043D\u0435 \u0434\u043E\u043A\u0430\u0437\u044B\u0432\u0430\u0435\u0442 \u043F\u0440\u0438\u0447\u0438\u043D\u043D\u043E\u0441\u0442\u044C, \u043F\u0440\u0438\u043C\u0435\u043D\u0438\u043C\u043E\u0441\u0442\u044C \u043C\u0435\u0442\u043E\u0434\u0430 \u043A \u0432\u0430\u0448\u0435\u043C\u0443 \u0434\u0438\u0437\u0430\u0439\u043D\u0443 \u0438\u043B\u0438 \u044D\u043A\u0432\u0438\u0432\u0430\u043B\u0435\u043D\u0442\u043D\u043E\u0441\u0442\u044C \u0433\u0440\u0443\u043F\u043F. \u041F\u0440\u043E\u0432\u0435\u0440\u044C\u0442\u0435 \u043F\u0440\u0435\u0434\u043F\u043E\u0441\u044B\u043B\u043A\u0438 \u0438 \u043E\u043F\u0438\u0441\u0430\u043D\u0438\u0435 \u043F\u0435\u0440\u0435\u043C\u0435\u043D\u043D\u044B\u0445 \u0434\u043E \u043F\u0443\u0431\u043B\u0438\u043A\u0430\u0446\u0438\u0438.")),
                        s.saved ? React.createElement("p", { className: "text-note" }, "\u0421\u0445\u0435\u043C\u0430 \u0441\u043E\u0445\u0440\u0430\u043D\u0435\u043D\u0430 \u0432 Workflow Studio. \u0414\u043B\u044F \u0438\u0437\u043C\u0435\u043D\u0435\u043D\u0438\u044F \u043F\u0430\u0440\u0430\u043C\u0435\u0442\u0440\u043E\u0432 \u043E\u0442\u043A\u0440\u043E\u0439\u0442\u0435 \u0440\u0430\u0441\u0448\u0438\u0440\u0435\u043D\u043D\u044B\u0439 \u0440\u0435\u0434\u0430\u043A\u0442\u043E\u0440 \u0438 \u0432\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u0441\u043E\u0445\u0440\u0430\u043D\u0451\u043D\u043D\u0443\u044E \u0441\u0445\u0435\u043C\u0443.") : null) : React.createElement("div", { className: "quick-placeholder" },
                        React.createElement(I, { n: "analysis", size: 23 }),
                        " ",
                        s.descriptionResult ? 'В отчёт включена описательная статистика. Показателей: ' + s.descriptionResult.variables.length + '.' : 'Отчёт можно скачать по выполненным этапам. Для числового результата выберите задачу на предыдущем шаге.'),
                    React.createElement("div", { className: "form-actions" },
                        React.createElement("button", { className: "btn secondary", onClick: () => this.downloadStudyReport(true) }, "\u041A\u0440\u0430\u0442\u043A\u0438\u0439 \u043E\u0442\u0447\u0451\u0442 (HTML)"),
                        React.createElement("button", { className: "btn secondary", onClick: () => this.downloadStudyReport() }, "\u0421\u043A\u0430\u0447\u0430\u0442\u044C \u0438\u0442\u043E\u0433\u043E\u0432\u044B\u0439 \u043F\u0440\u043E\u0442\u043E\u043A\u043E\u043B \u0432\u0441\u0435\u0445 \u044D\u0442\u0430\u043F\u043E\u0432 (HTML)"))),
                React.createElement("div", { className: "quick-stage-footer", "aria-label": "\u041D\u0430\u0432\u0438\u0433\u0430\u0446\u0438\u044F \u043C\u0435\u0436\u0434\u0443 \u044D\u0442\u0430\u043F\u0430\u043C\u0438" },
                    React.createElement("button", { className: "btn secondary", disabled: s.stage === 'data', onClick: () => this.openStage({ quality: 'data', describe: 'quality', question: 'describe', result: 'question' }[s.stage] || 'data') },
                        React.createElement(I, { n: "arrow", size: 14 }),
                        " \u041D\u0430\u0437\u0430\u0434"),
                    s.stage === 'quality' ? React.createElement("div", { className: "quick-footer-options" },
                        React.createElement("button", { className: "btn subtle", onClick: () => this.openStage('describe') }, "\u041F\u0440\u043E\u043F\u0443\u0441\u0442\u0438\u0442\u044C \u043F\u0440\u043E\u0432\u0435\u0440\u043A\u0443"),
                        React.createElement("button", { className: "btn primary", disabled: !this.props.audit, onClick: () => this.confirmQuality() }, "\u041F\u0440\u043E\u0432\u0435\u0440\u0435\u043D\u043E \u00B7 \u043A \u043E\u043F\u0438\u0441\u0430\u043D\u0438\u044E")) : null,
                    s.stage === 'data' ? React.createElement("button", { className: "btn primary", onClick: () => this.openStage('quality') },
                        "\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u043A\u0430\u0447\u0435\u0441\u0442\u0432\u043E ",
                        React.createElement(I, { n: "arrow", size: 14 })) : null,
                    s.stage === 'describe' ? React.createElement("button", { className: "btn primary", onClick: () => this.openStage('question') },
                        "\u041A \u0432\u044B\u0431\u043E\u0440\u0443 \u0437\u0430\u0434\u0430\u0447\u0438 ",
                        React.createElement(I, { n: "arrow", size: 14 })) : null,
                    s.stage === 'question' ? React.createElement("div", { className: "quick-footer-options" },
                        React.createElement("button", { className: "btn secondary", onClick: () => this.openStage('result') }, "\u041A \u043E\u0442\u0447\u0451\u0442\u0443 \u0431\u0435\u0437 \u0440\u0430\u0441\u0447\u0451\u0442\u0430"),
                        React.createElement("button", { className: "btn primary", disabled: s.busy || !m, onClick: () => { this.openStage('result'); this.preview(); } },
                            "\u0420\u0430\u0441\u0441\u0447\u0438\u0442\u0430\u0442\u044C \u0438 \u043F\u043E\u0441\u043C\u043E\u0442\u0440\u0435\u0442\u044C \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442 ",
                            React.createElement(I, { n: "arrow", size: 14 }))) : null)));
    }
}
class WorkflowStudioView extends React.Component {
    constructor(props) {
        super(props);
        this.dragMove = null;
        this.dragStop = null;
        this.state = { items: [], workflowId: '', revision: 0, name: 'Новый исследовательский процесс', description: '', nodes: [], selected: '', result: null, runs: [], lastRun: null, busy: false, error: '', notice: '', previewNode: '', publishName: 'Набор после обработки', showHelp: false, programs: [], programId: '', hypotheses: [], hypothesisId: '', researchLink: null };
    }
    componentDidMount() { this.reload(); this.loadResearch(); }
    componentDidUpdate(old) { if (old.projectId !== this.props.projectId) {
        this.setState({ workflowId: '', revision: 0, nodes: [], selected: '', result: null, lastRun: null, programId: '', hypothesisId: '', researchLink: null }, () => { this.reload(); this.loadResearch(); });
    } }
    componentWillUnmount() { if (this.dragMove)
        window.removeEventListener('mousemove', this.dragMove); if (this.dragStop)
        window.removeEventListener('mouseup', this.dragStop); }
    base() { return u(this.props.projectId, undefined, '/workflows'); }
    async task(fn, success) { this.setState({ busy: true, error: '', notice: '' }); try {
        const r = await fn();
        this.setState({ busy: false, notice: success || '' });
        return r;
    }
    catch (e) {
        this.setState({ busy: false, error: e.message || String(e) });
        return null;
    } }
    async loadResearch() { try {
        const res = await api(u(this.props.projectId, undefined, '/research'));
        this.setState({ programs: res.programs || [] });
    }
    catch (e) {
        this.setState({ programs: [] });
    } }
    async selectProgram(programId, selected = '') { if (!programId) {
        this.setState({ programId: '', hypothesisId: '', hypotheses: [] });
        return;
    } try {
        const result = await api(u(this.props.projectId, undefined, '/research/') + programId);
        this.setState({ programId, hypothesisId: selected, hypotheses: result.hypotheses || [] });
    }
    catch (e) {
        this.setState({ error: String(e) });
    } }
    async attachResearch() { const s = this.state; if (!s.workflowId || !s.programId)
        return; const res = await this.task(() => api(this.base() + '/' + s.workflowId + '/research-link', 'POST', { program_id: s.programId, hypothesis_id: s.hypothesisId || null }), 'Схема привязана к исследовательской программе'); if (res)
        this.setState({ researchLink: res }); }
    async reload() { const res = await this.task(() => api(this.base())); if (res)
        this.setState({ items: res.workflows }); }
    async open(id) {
        var _a;
        if (!id) {
            this.setState({ workflowId: '', revision: 0, name: 'Новый исследовательский процесс', description: '', nodes: [], selected: '', lastRun: null, result: null, runs: [], error: '', programId: '', hypothesisId: '', hypotheses: [], researchLink: null });
            return;
        }
        const res = await this.task(() => api(this.base() + '/' + id));
        if (!res)
            return;
        const runs = await this.task(() => api(this.base() + '/' + id + '/runs'));
        this.setState({ workflowId: id, revision: res.revision, name: res.spec.name, description: res.spec.description, nodes: res.spec.nodes, selected: ((_a = res.spec.nodes[0]) === null || _a === void 0 ? void 0 : _a.id) || '', runs: (runs === null || runs === void 0 ? void 0 : runs.runs) || [], result: null, lastRun: null, researchLink: res.research_link || null });
        if (res.research_link) {
            await this.selectProgram(res.research_link.program_id, res.research_link.hypothesis_id || '');
        }
    }
    spec() { return { name: this.state.name, description: this.state.description, nodes: this.state.nodes }; }
    changeNode(id, updates) { this.setState((s) => ({ nodes: s.nodes.map((n) => n.id === id ? { ...n, ...updates } : n), result: null, lastRun: null })); }
    changeCfg(id, key, value) { this.setState((s) => ({ nodes: s.nodes.map((n) => n.id === id ? { ...n, config: { ...n.config, [key]: value } } : n), result: null, lastRun: null })); }
    add(kind) {
        var _a;
        const n = this.state.nodes;
        const id = 'n' + (Math.max(0, ...n.map((e) => Number(String(e.id).replace(/^n/, '')) || 0)) + 1);
        const first = this.props.datasets[0];
        const config = kind === 'source' ? { dataset_id: (first === null || first === void 0 ? void 0 : first.id) || '', version: (first === null || first === void 0 ? void 0 : first.current_version) || 1 } : { ...WF_CONFIG[kind] };
        const previous = n.length ? (((_a = [...n].reverse().find((x) => !['welch', 'paired', 'correlation', 'describe', 'chart'].includes(x.kind))) === null || _a === void 0 ? void 0 : _a.id) || '') : '';
        const inputs = kind === 'source' ? [] : kind === 'merge' ? [previous, ''] : [previous];
        const node = { id, kind, label: WF_KINDS[kind], inputs, config, x: 35 + Math.floor(n.length / 3) * 245, y: 35 + (n.length % 3) * 170 };
        this.setState({ nodes: [...n, node], selected: id, result: null, lastRun: null });
    }
    remove(id) { this.setState((s) => ({ nodes: s.nodes.filter((n) => n.id !== id).map((n) => ({ ...n, inputs: n.inputs.map((x) => x === id ? '' : x) })), selected: s.selected === id ? '' : s.selected, result: null, lastRun: null })); }
    updateInput(node, index, value) { const inputs = [...node.inputs]; inputs[index] = value; this.changeNode(node.id, { inputs }); }
    drag(id, e) {
        if (e.button !== 0)
            return;
        e.preventDefault();
        const node = this.state.nodes.find((n) => n.id === id);
        if (!node)
            return;
        const xx = e.clientX, yy = e.clientY, x = node.x, y = node.y;
        if (this.dragMove)
            window.removeEventListener('mousemove', this.dragMove);
        if (this.dragStop)
            window.removeEventListener('mouseup', this.dragStop);
        this.dragMove = (ev) => { this.changeNode(id, { x: Math.max(0, Math.min(3000, Math.round(x + ev.clientX - xx))), y: Math.max(0, Math.min(3000, Math.round(y + ev.clientY - yy))) }); };
        this.dragStop = () => { window.removeEventListener('mousemove', this.dragMove); window.removeEventListener('mouseup', this.dragStop); this.dragMove = null; this.dragStop = null; };
        window.addEventListener('mousemove', this.dragMove);
        window.addEventListener('mouseup', this.dragStop);
    }
    async preview() { var _a; const res = await this.task(() => api(this.base() + '/preview', 'POST', { spec: this.spec() }), 'Граф проверен: вычисления выполнены без сохранения'); if (res)
        this.setState({ result: res, lastRun: null, previewNode: ((_a = res.nodes[res.nodes.length - 1]) === null || _a === void 0 ? void 0 : _a.node_id) || '' }); }
    async save() { const id = this.state.workflowId; const res = await this.task(() => api(id ? this.base() + '/' + id : this.base(), id ? 'PUT' : 'POST', id ? { expected_revision: this.state.revision, spec: this.spec() } : { spec: this.spec() }), 'Схема сохранена с новой ревизией'); if (res) {
        this.setState({ workflowId: res.id, revision: res.revision, result: null, lastRun: null });
        await this.reload();
        this.setState({ notice: 'Схема сохранена с новой ревизией' });
    } }
    async run() { var _a; if (!this.state.workflowId)
        return; const res = await this.task(() => api(this.base() + '/' + this.state.workflowId + '/runs', 'POST', { expected_revision: this.state.revision }), 'Запуск сохранён в истории'); if (res) {
        this.setState({ result: res, lastRun: res, previewNode: ((_a = res.nodes[res.nodes.length - 1]) === null || _a === void 0 ? void 0 : _a.node_id) || '' });
        const history = await api(this.base() + '/' + this.state.workflowId + '/runs');
        this.setState({ runs: history.runs });
    } }
    async publish() {
        const s = this.state;
        if (!s.workflowId || !s.lastRun || !s.previewNode)
            return;
        const res = await this.task(() => api(this.base() + '/' + s.workflowId + '/publish', 'POST', { run_id: s.lastRun.id, node_id: s.previewNode, name: s.publishName }), 'Результат сохранён отдельной таблицей');
        if (res)
            await this.props.onPublished();
    }
    async rebase() { const changed = this.state.nodes.map((n) => { var _a; return n.kind === 'source' ? { ...n, config: { ...n.config, version: ((_a = this.props.datasets.find(d => d.id === n.config.dataset_id)) === null || _a === void 0 ? void 0 : _a.current_version) || n.config.version } } : n; }); this.setState({ nodes: changed, result: null, lastRun: null, notice: 'Новые версии источников выбраны. Проверьте и сохраните новую ревизию перед запуском.' }); }
    viewField(label, value, onChange, placeholder = '') { return field(label, React.createElement("input", { value: wfString(value), placeholder: placeholder, onChange: (e) => onChange(e.target.value) })); }
    configEditor(node) {
        const c = node.config, k = node.kind;
        const change = (key, value) => this.changeCfg(node.id, key, value);
        const val = (key, txt, placeholder = '') => this.viewField(txt, c[key], (v) => change(key, v), placeholder);
        const cols = (key, txt) => this.viewField(txt, c[key], (v) => change(key, wfComma(v)), 'Поле A, Поле B');
        if (k === 'source')
            return React.createElement("div", { className: "wf-settings-grid" },
                field('Набор данных', React.createElement("select", { "aria-label": "\u0418\u0441\u0442\u043E\u0447\u043D\u0438\u043A workflow", value: c.dataset_id || '', onChange: (e) => { const d = this.props.datasets.find(x => x.id === e.target.value); this.changeNode(node.id, { config: { dataset_id: e.target.value, version: (d === null || d === void 0 ? void 0 : d.current_version) || 1 } }); } }, this.props.datasets.map(d => React.createElement("option", { key: d.id, value: d.id },
                    d.name,
                    " \u00B7 v",
                    d.current_version)))),
                field('Закреплённая версия', React.createElement("input", { type: "number", min: "1", value: c.version || 1, onChange: (e) => change('version', Number(e.target.value)) })));
        if (k === 'select')
            return cols('columns', 'Оставить столбцы (через запятую)');
        if (k === 'filter')
            return React.createElement("div", { className: "wf-settings-grid" },
                val('column', 'Столбец'),
                field('Оператор', React.createElement("select", { value: c.operator || 'eq', onChange: (e) => change('operator', e.target.value) },
                    React.createElement("option", { value: "eq" }, "\u0420\u0430\u0432\u043D\u043E"),
                    React.createElement("option", { value: "ne" }, "\u041D\u0435 \u0440\u0430\u0432\u043D\u043E"),
                    React.createElement("option", { value: "gt" }, "\u0411\u043E\u043B\u044C\u0448\u0435"),
                    React.createElement("option", { value: "ge" }, "\u0411\u043E\u043B\u044C\u0448\u0435 \u0438\u043B\u0438 \u0440\u0430\u0432\u043D\u043E"),
                    React.createElement("option", { value: "lt" }, "\u041C\u0435\u043D\u044C\u0448\u0435"),
                    React.createElement("option", { value: "le" }, "\u041C\u0435\u043D\u044C\u0448\u0435 \u0438\u043B\u0438 \u0440\u0430\u0432\u043D\u043E"),
                    React.createElement("option", { value: "contains" }, "\u0421\u043E\u0434\u0435\u0440\u0436\u0438\u0442 \u0442\u0435\u043A\u0441\u0442"),
                    React.createElement("option", { value: "missing" }, "\u041E\u0442\u0441\u0443\u0442\u0441\u0442\u0432\u0443\u0435\u0442"),
                    React.createElement("option", { value: "present" }, "\u0417\u0430\u043F\u043E\u043B\u043D\u0435\u043D\u043E"))),
                !['missing', 'present'].includes(c.operator) ? val('value', 'Значение фильтра') : null);
        if (k === 'drop_missing')
            return React.createElement("div", { className: "wf-settings-grid" },
                cols('columns', 'Поля для проверки'),
                field('Удалять строку', React.createElement("select", { value: c.mode || 'any', onChange: (e) => change('mode', e.target.value) },
                    React.createElement("option", { value: "any" }, "\u0415\u0441\u043B\u0438 \u043F\u0443\u0441\u0442\u043E \u0445\u043E\u0442\u044F \u0431\u044B \u043E\u0434\u043D\u043E \u043F\u043E\u043B\u0435"),
                    React.createElement("option", { value: "all" }, "\u0415\u0441\u043B\u0438 \u043F\u0443\u0441\u0442\u044B \u0432\u0441\u0435 \u043F\u043E\u043B\u044F"))),
                React.createElement("label", { className: "wf-check" },
                    React.createElement("input", { type: "checkbox", checked: c.include_blank !== false, onChange: (e) => change('include_blank', e.target.checked) }),
                    " \u0421\u0447\u0438\u0442\u0430\u0442\u044C \u043F\u0440\u043E\u0431\u0435\u043B\u044B \u0438 \u043F\u0443\u0441\u0442\u044B\u0435 \u0441\u0442\u0440\u043E\u043A\u0438 \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u0430\u043C\u0438"));
        if (k === 'derive')
            return React.createElement("div", { className: "wf-settings-grid" },
                val('target', 'Новый столбец'),
                val('formula', 'Формула', 'col("score") * 2'));
        if (k === 'merge')
            return React.createElement("div", { className: "wf-settings-grid" },
                val('left_key', 'Ключ слева'),
                val('right_key', 'Ключ справа'),
                field('Тип объединения', React.createElement("select", { value: c.how || 'inner', onChange: (e) => change('how', e.target.value) },
                    React.createElement("option", { value: "inner" }, "\u0422\u043E\u043B\u044C\u043A\u043E \u0441\u043E\u0432\u043F\u0430\u0434\u0435\u043D\u0438\u044F"),
                    React.createElement("option", { value: "left" }, "\u0412\u0441\u0435 \u0441\u0442\u0440\u043E\u043A\u0438 \u0441\u043B\u0435\u0432\u0430"))),
                React.createElement("p", { className: "text-note" }, "\u0422\u0440\u0435\u0431\u0443\u044E\u0442\u0441\u044F \u0443\u043D\u0438\u043A\u0430\u043B\u044C\u043D\u044B\u0435 \u043D\u0435\u043F\u0443\u0441\u0442\u044B\u0435 \u043A\u043B\u044E\u0447\u0438 \u0432 \u043E\u0431\u043E\u0438\u0445 \u0438\u0441\u0442\u043E\u0447\u043D\u0438\u043A\u0430\u0445. \u041D\u0435\u043E\u0434\u043D\u043E\u0437\u043D\u0430\u0447\u043D\u044B\u0435 \u0441\u043E\u0432\u043F\u0430\u0434\u0435\u043D\u0438\u044F \u0431\u043B\u043E\u043A\u0438\u0440\u0443\u044E\u0442\u0441\u044F."));
        if (k === 'describe')
            return cols('columns', 'Числовые показатели');
        if (k === 'welch' || k === 'paired')
            return React.createElement("div", { className: "wf-settings-grid" },
                val('outcome', 'Измеряемый показатель'),
                val('condition', 'Столбец групп'),
                val('level_a', 'Группа A'),
                val('level_b', 'Группа B'),
                val('subject', 'Ключ участника (рекомендуется)'),
                field('Уровень α', React.createElement("select", { value: c.alpha || 0.05, onChange: (e) => change('alpha', Number(e.target.value)) },
                    React.createElement("option", { value: "0.01" }, "0,01"),
                    React.createElement("option", { value: "0.05" }, "0,05"),
                    React.createElement("option", { value: "0.1" }, "0,10"))));
        if (k === 'correlation')
            return React.createElement("div", { className: "wf-settings-grid" },
                val('x', 'Показатель X'),
                val('y', 'Показатель Y'),
                val('subject', 'Уникальный ID наблюдения (рекомендуется)'),
                field('Метод', React.createElement("select", { "aria-label": "\u041C\u0435\u0442\u043E\u0434 \u043A\u043E\u0440\u0440\u0435\u043B\u044F\u0446\u0438\u0438", value: c.method || 'pearson', onChange: (e) => change('method', e.target.value) },
                    React.createElement("option", { value: "pearson" }, "\u041F\u0438\u0440\u0441\u043E\u043D"),
                    React.createElement("option", { value: "spearman" }, "\u0421\u043F\u0438\u0440\u043C\u0435\u043D"))),
                React.createElement("p", { className: "text-note" }, "\u041F\u0430\u0440\u044B \u0441 \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u0430\u043C\u0438 \u0438\u0441\u043A\u043B\u044E\u0447\u0430\u044E\u0442\u0441\u044F. \u041D\u0435 \u0438\u0441\u043F\u043E\u043B\u044C\u0437\u0443\u0439\u0442\u0435 \u043F\u043E\u0432\u0442\u043E\u0440\u043D\u044B\u0435 \u0438\u0437\u043C\u0435\u0440\u0435\u043D\u0438\u044F \u0431\u0435\u0437 \u0441\u043F\u0435\u0446\u0438\u0430\u043B\u044C\u043D\u043E\u0439 \u043C\u043E\u0434\u0435\u043B\u0438."));
        if (k === 'chart')
            return React.createElement("div", { className: "wf-settings-grid" },
                field('Тип графика', React.createElement("select", { "aria-label": "\u0422\u0438\u043F \u0433\u0440\u0430\u0444\u0438\u043A\u0430", value: c.chart_type || 'histogram', onChange: (e) => change('chart_type', e.target.value) },
                    React.createElement("option", { value: "histogram" }, "\u0413\u0438\u0441\u0442\u043E\u0433\u0440\u0430\u043C\u043C\u0430"),
                    React.createElement("option", { value: "group_mean" }, "\u0421\u0440\u0435\u0434\u043D\u0438\u0435 \u043F\u043E \u0433\u0440\u0443\u043F\u043F\u0430\u043C"))),
                val('column', 'Числовой показатель'),
                c.chart_type === 'group_mean' ? val('group', 'Категория / группа') : field('Интервалов', React.createElement("input", { "aria-label": "\u041A\u043E\u043B\u0438\u0447\u0435\u0441\u0442\u0432\u043E \u0438\u043D\u0442\u0435\u0440\u0432\u0430\u043B\u043E\u0432", type: "number", min: "3", max: "24", value: c.bins || 10, onChange: (e) => change('bins', Number(e.target.value)) })),
                React.createElement("p", { className: "text-note" }, "\u0412 \u0438\u0441\u0442\u043E\u0440\u0438\u0438 \u0441\u043E\u0445\u0440\u0430\u043D\u044F\u044E\u0442\u0441\u044F \u0442\u043E\u043B\u044C\u043A\u043E \u0430\u0433\u0440\u0435\u0433\u0438\u0440\u043E\u0432\u0430\u043D\u043D\u044B\u0435 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u044F \u0433\u0440\u0430\u0444\u0438\u043A\u0430, \u043D\u0435 \u043F\u0435\u0440\u0441\u043E\u043D\u0430\u043B\u044C\u043D\u044B\u0435 \u0437\u0430\u043F\u0438\u0441\u0438."));
        return null;
    }
    render() {
        var _a, _b, _c, _d, _e;
        const s = this.state;
        const current = s.nodes.find((n) => n.id === s.selected);
        const nodes = s.nodes;
        const maxX = Math.max(920, ...nodes.map((n) => n.x + 245));
        const maxY = Math.max(480, ...nodes.map((n) => n.y + 155));
        const graph = s.result;
        const selectedReport = (_a = graph === null || graph === void 0 ? void 0 : graph.nodes) === null || _a === void 0 ? void 0 : _a.find((n) => n.node_id === s.previewNode);
        const example = (_b = graph === null || graph === void 0 ? void 0 : graph.previews) === null || _b === void 0 ? void 0 : _b[s.previewNode];
        const canPublish = Boolean(s.lastRun && example && selectedReport && ['source', 'select', 'filter', 'drop_missing', 'derive', 'merge'].includes(selectedReport.kind));
        return React.createElement("div", { className: "wf-page" },
            React.createElement("section", { className: "panel wf-header" },
                React.createElement("div", { className: "wf-heading" },
                    React.createElement("div", null,
                        React.createElement("h3", null, "\u0418\u0441\u043F\u043E\u043B\u043D\u044F\u0435\u043C\u044B\u0435 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u0442\u0435\u043B\u044C\u0441\u043A\u0438\u0435 \u043F\u0440\u043E\u0446\u0435\u0441\u0441\u044B"),
                        React.createElement("p", null, "\u0421\u0432\u044F\u0437\u044B\u0432\u0430\u0439\u0442\u0435 \u0438\u0441\u0442\u043E\u0447\u043D\u0438\u043A\u0438, \u043F\u0440\u0435\u043E\u0431\u0440\u0430\u0437\u043E\u0432\u0430\u043D\u0438\u044F \u0438 \u0441\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u043A\u0443. \u0421\u0445\u0435\u043C\u0430 \u043D\u0435 \u0438\u0437\u043C\u0435\u043D\u044F\u0435\u0442 \u0438\u0441\u0445\u043E\u0434\u043D\u044B\u0435 \u0444\u0430\u0439\u043B\u044B.")),
                    chip(s.workflowId ? 'Ревизия ' + s.revision : 'Новый процесс', 'teal')),
                React.createElement("div", { className: "wf-header-fields" },
                    field('Открыть сохранённую схему', React.createElement("select", { "aria-label": "\u0421\u043E\u0445\u0440\u0430\u043D\u0451\u043D\u043D\u044B\u0435 workflows", value: s.workflowId, onChange: (e) => this.open(e.target.value) },
                        React.createElement("option", { value: "" }, "\u041D\u043E\u0432\u0430\u044F \u0441\u0445\u0435\u043C\u0430"),
                        s.items.map((x) => React.createElement("option", { value: x.id, key: x.id },
                            x.spec.name,
                            " \u00B7 r",
                            x.revision,
                            x.stale ? ' · устарела' : '')))),
                    this.viewField('Название workflow', s.name, (v) => this.setState({ name: v, result: null }), 'Название исследования'),
                    this.viewField('Назначение', s.description, (v) => this.setState({ description: v, result: null }))),
                React.createElement("div", { className: "form-actions" },
                    React.createElement("button", { className: "btn subtle", onClick: () => this.open('') }, "\u041D\u043E\u0432\u0430\u044F \u0441\u0445\u0435\u043C\u0430"),
                    React.createElement("button", { className: "btn secondary", disabled: s.busy || !nodes.length, onClick: () => this.preview() }, "\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u0438 \u0432\u044B\u0447\u0438\u0441\u043B\u0438\u0442\u044C"),
                    React.createElement("button", { className: "btn primary", disabled: s.busy || !nodes.length, onClick: () => this.save() }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u0441\u0445\u0435\u043C\u0443"),
                    React.createElement("button", { className: "btn primary", disabled: s.busy || !s.workflowId || !nodes.length, onClick: () => this.run() }, "\u0417\u0430\u043F\u0443\u0441\u0442\u0438\u0442\u044C \u0438 \u0437\u0430\u043F\u0438\u0441\u0430\u0442\u044C \u0432 \u0438\u0441\u0442\u043E\u0440\u0438\u044E")),
                s.error ? React.createElement("div", { className: "stat-issue critical", role: "alert" },
                    React.createElement(I, { n: "alert", size: 16 }),
                    s.error) : null,
                s.notice ? React.createElement("div", { className: "note-strip", role: "status" },
                    React.createElement(I, { n: "check", size: 16 }),
                    s.notice) : null),
            React.createElement("section", { className: "panel wf-research-link" },
                React.createElement("header", { className: "panel-head" },
                    React.createElement("div", null,
                        React.createElement("h3", null, "\u0421\u0432\u044F\u0437\u044C \u0441 \u043D\u0430\u0443\u0447\u043D\u044B\u043C \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u0435\u043C"),
                        React.createElement("p", null, "\u041D\u0435\u043E\u0431\u044F\u0437\u0430\u0442\u0435\u043B\u044C\u043D\u0430\u044F \u043F\u0440\u0438\u0432\u044F\u0437\u043A\u0430 \u0438\u0441\u043F\u043E\u043B\u043D\u044F\u0435\u043C\u043E\u0439 \u0441\u0445\u0435\u043C\u044B \u043A \u043F\u0440\u043E\u0442\u043E\u043A\u043E\u043B\u0443 \u0438 \u0433\u0438\u043F\u043E\u0442\u0435\u0437\u0435 \u2014 \u0431\u0435\u0437 \u043E\u0431\u044A\u044F\u0432\u043B\u0435\u043D\u0438\u044F \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u0430 \u0434\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C\u0441\u0442\u0432\u043E\u043C.")),
                    s.researchLink ? (s.researchLink.stale ? chip('Связь устарела', 'warning') : chip('Связано', 'teal')) : chip('Не связано')),
                React.createElement("div", { className: "wf-header-fields" },
                    field('Исследовательская программа', React.createElement("select", { "aria-label": "\u041F\u0440\u043E\u0433\u0440\u0430\u043C\u043C\u0430 Workflow", value: s.programId, onChange: (e) => this.selectProgram(e.target.value) },
                        React.createElement("option", { value: "" }, "\u0411\u0435\u0437 \u043F\u0440\u0438\u0432\u044F\u0437\u043A\u0438"),
                        s.programs.map((x) => React.createElement("option", { key: x.id, value: x.id }, x.name)))),
                    field('Научная гипотеза', React.createElement("select", { "aria-label": "\u0413\u0438\u043F\u043E\u0442\u0435\u0437\u0430 Workflow", value: s.hypothesisId, onChange: (e) => this.setState({ hypothesisId: e.target.value }) },
                        React.createElement("option", { value: "" }, "\u0418\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u0435 \u0432 \u0446\u0435\u043B\u043E\u043C"),
                        s.hypotheses.map((h) => { var _a, _b; return React.createElement("option", { key: h.id, value: h.id },
                            ((_a = h.spec) === null || _a === void 0 ? void 0 : _a.code) || 'H',
                            " \u00B7 ",
                            ((_b = h.spec) === null || _b === void 0 ? void 0 : _b.statement) || ''); }))),
                    React.createElement("button", { className: "btn secondary", disabled: !s.workflowId || !s.programId || s.busy, onClick: () => this.attachResearch() }, "\u041F\u0440\u0438\u0432\u044F\u0437\u0430\u0442\u044C \u043A \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u044E"))),
            React.createElement("div", { className: "wf-layout" },
                React.createElement("section", { className: "panel wf-canvas-panel" },
                    React.createElement("header", { className: "panel-head" },
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u0421\u0445\u0435\u043C\u0430 \u043E\u0431\u0440\u0430\u0431\u043E\u0442\u043A\u0438"),
                            React.createElement("p", null, "\u041D\u0430\u0436\u043C\u0438\u0442\u0435 \u043D\u0430 \u0431\u043B\u043E\u043A \u0434\u043B\u044F \u043D\u0430\u0441\u0442\u0440\u043E\u0439\u043A\u0438; \u043F\u0435\u0440\u0435\u0442\u0430\u0441\u043A\u0438\u0432\u0430\u0439\u0442\u0435 \u0431\u043B\u043E\u043A \u0437\u0430 \u0432\u0435\u0440\u0445\u043D\u044E\u044E \u043F\u043E\u043B\u043E\u0441\u0443")),
                        React.createElement("span", { className: "text-note" },
                            nodes.length,
                            " / 24 \u0443\u0437\u043B\u043E\u0432")),
                    React.createElement("div", { className: "wf-toolbox" }, Object.keys(WF_KINDS).map(kind => React.createElement("button", { key: kind, disabled: nodes.length >= 24 || (kind === 'source' && !this.props.datasets.length) || (kind !== 'source' && !nodes.length), onClick: () => this.add(kind), className: "wf-tool", title: WF_KINDS[kind] },
                        "+ ",
                        WF_KINDS[kind]))),
                    React.createElement("div", { className: "wf-board-scroll" },
                        React.createElement("div", { className: "wf-board", style: { width: maxX, height: maxY } },
                            React.createElement("svg", { width: maxX, height: maxY, className: "wf-edges", "aria-hidden": "true" },
                                React.createElement("defs", null,
                                    React.createElement("marker", { id: "wfArrow", viewBox: "0 0 10 10", refX: "9", refY: "5", markerWidth: "5", markerHeight: "5", orient: "auto-start-reverse" },
                                        React.createElement("path", { d: "M 0 0 L 10 5 L 0 10 z", fill: "#529388" }))),
                                nodes.map((n) => n.inputs.map((source, j) => { const start = nodes.find((x) => x.id === source); return start ? React.createElement("path", { key: n.id + '_' + j, d: 'M ' + (start.x + 205) + ' ' + (start.y + 50) + ' C ' + (start.x + 230) + ' ' + (start.y + 50) + ', ' + (n.x - 20) + ' ' + (n.y + 52 + j * 16) + ', ' + n.x + ' ' + (n.y + 52 + j * 16), stroke: "#529388", strokeWidth: "2", fill: "none", markerEnd: "url(#wfArrow)" }) : null; }))),
                            nodes.map((n) => {
                                var _a;
                                const r = (_a = graph === null || graph === void 0 ? void 0 : graph.nodes) === null || _a === void 0 ? void 0 : _a.find((x) => x.node_id === n.id);
                                return React.createElement("button", { key: n.id, onClick: () => this.setState({ selected: n.id, previewNode: n.id }), style: { left: n.x, top: n.y }, className: 'wf-node ' + (s.selected === n.id ? 'selected' : '') },
                                    React.createElement("span", { className: "wf-node-handle", onMouseDown: (e) => this.drag(n.id, e) },
                                        React.createElement(I, { n: n.kind === 'source' ? 'data' : n.kind === 'welch' ? 'analysis' : 'settings', size: 14 }),
                                        " ",
                                        WF_KINDS[n.kind]),
                                    React.createElement("strong", null, n.label || n.id),
                                    React.createElement("small", null,
                                        n.id,
                                        " \u00B7 ",
                                        n.inputs.length ? '← ' + n.inputs.join(', ') : 'Исходные данные'),
                                    r ? React.createElement("span", { className: "wf-node-result" },
                                        r.rows,
                                        " \u0441\u0442\u0440\u043E\u043A \u00B7 ",
                                        r.columns,
                                        " \u043F\u043E\u043B\u0435\u0439") : null);
                            }),
                            !nodes.length ? React.createElement("div", { className: "wf-board-empty" }, "\u0414\u043E\u0431\u0430\u0432\u044C\u0442\u0435 \u0438\u0441\u0442\u043E\u0447\u043D\u0438\u043A, \u0437\u0430\u0442\u0435\u043C \u043D\u0430\u0441\u0442\u0440\u043E\u0439\u0442\u0435 \u043F\u0440\u0435\u043E\u0431\u0440\u0430\u0437\u043E\u0432\u0430\u043D\u0438\u044F. \u0412\u0435\u0442\u043A\u0430 \u043C\u043E\u0436\u0435\u0442 \u0432\u044B\u0445\u043E\u0434\u0438\u0442\u044C \u0438\u0437 \u043B\u044E\u0431\u043E\u0433\u043E \u0443\u0437\u043B\u0430.") : null))),
                React.createElement("section", { className: "panel wf-editor" },
                    React.createElement("header", { className: "panel-head" },
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u041D\u0430\u0441\u0442\u0440\u043E\u0439\u043A\u0438 \u0443\u0437\u043B\u0430"),
                            React.createElement("p", null, "\u041F\u0430\u0440\u0430\u043C\u0435\u0442\u0440\u044B \u043F\u0440\u0438\u043C\u0435\u043D\u044F\u044E\u0442\u0441\u044F \u043A \u0432\u044B\u0434\u0435\u043B\u0435\u043D\u043D\u043E\u043C\u0443 \u0431\u043B\u043E\u043A\u0443"))),
                    current ? React.createElement("div", { className: "wf-editor-content" },
                        this.viewField('Подпись узла', current.label, (v) => this.changeNode(current.id, { label: v })),
                        current.inputs.map((input, i) => field('Вход ' + (i + 1), React.createElement("select", { "aria-label": 'Вход ' + (i + 1), value: input, onChange: (e) => this.updateInput(current, i, e.target.value) },
                            React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0440\u0430\u0442\u044C \u0438\u0441\u0442\u043E\u0447\u043D\u0438\u043A"),
                            nodes.filter((n) => n.id !== current.id && !['welch', 'paired', 'correlation', 'describe', 'chart'].includes(n.kind)).map((n) => React.createElement("option", { key: n.id, value: n.id },
                                n.id,
                                " \u00B7 ",
                                n.label))))),
                        this.configEditor(current),
                        React.createElement("button", { className: "btn subtle wf-delete", onClick: () => this.remove(current.id) },
                            React.createElement(I, { n: "close", size: 16 }),
                            " \u0423\u0434\u0430\u043B\u0438\u0442\u044C \u0443\u0437\u0435\u043B")) : React.createElement("div", { className: "panel-empty" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u0431\u043B\u043E\u043A \u043D\u0430 \u0441\u0445\u0435\u043C\u0435 \u0438\u043B\u0438 \u0434\u043E\u0431\u0430\u0432\u044C\u0442\u0435 \u043D\u043E\u0432\u044B\u0439"))),
            React.createElement("section", { className: "panel wf-results" },
                React.createElement("header", { className: "panel-head" },
                    React.createElement("div", null,
                        React.createElement("h3", null, "\u0420\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u044B \u0438 \u0438\u0441\u0442\u043E\u0440\u0438\u044F"),
                        React.createElement("p", null, "\u0412 \u0431\u0430\u0437\u0435 \u0441\u043E\u0445\u0440\u0430\u043D\u044F\u044E\u0442\u0441\u044F \u0441\u0432\u043E\u0434\u043D\u044B\u0435 \u0440\u0430\u0441\u0447\u0451\u0442\u044B \u0438 \u043F\u0440\u043E\u0438\u0441\u0445\u043E\u0436\u0434\u0435\u043D\u0438\u0435, \u043D\u043E \u043D\u0435 \u043F\u0440\u0435\u0434\u043F\u0440\u043E\u0441\u043C\u043E\u0442\u0440 \u043E\u0442\u0434\u0435\u043B\u044C\u043D\u044B\u0445 \u0437\u0430\u043F\u0438\u0441\u0435\u0439"))),
                s.workflowId ? React.createElement("div", { className: "wf-history" },
                    React.createElement("strong", null,
                        "\u0418\u0441\u0442\u043E\u0440\u0438\u044F \u0437\u0430\u043F\u0443\u0441\u043A\u043E\u0432: ",
                        s.runs.length),
                    s.runs.slice(0, 5).map((r) => { var _a; return React.createElement("button", { type: "button", className: "wf-run-link", disabled: !r.integrity_ok, key: r.id, onClick: () => { var _a, _b; return this.setState({ result: { ...r, persisted: true }, previewNode: ((_b = (_a = r.nodes) === null || _a === void 0 ? void 0 : _a[r.nodes.length - 1]) === null || _b === void 0 ? void 0 : _b.node_id) || '', lastRun: null }); } }, (_a = r.created_at) === null || _a === void 0 ? void 0 :
                        _a.slice(0, 16),
                        " \u00B7 r",
                        r.revision,
                        " \u00B7 ",
                        r.stale ? 'Требует пересмотра' : r.integrity_ok ? 'Просмотреть' : 'Ошибка целостности'); })) : null,
                graph ? React.createElement("div", { className: "wf-output" },
                    React.createElement("div", { className: "wf-node-selector" },
                        field('Узел для просмотра', React.createElement("select", { "aria-label": "\u0420\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442 \u0443\u0437\u043B\u0430", value: s.previewNode, onChange: (e) => this.setState({ previewNode: e.target.value }) }, graph.nodes.map((r) => React.createElement("option", { key: r.node_id, value: r.node_id },
                            r.node_id,
                            " \u00B7 ",
                            r.label,
                            " \u00B7 ",
                            r.rows,
                            " \u0441\u0442\u0440\u043E\u043A")))),
                        chip(graph.persisted ? 'Запуск записан' : 'Только предпросмотр', graph.persisted ? 'teal' : 'neutral')),
                    selectedReport ? React.createElement("div", { className: "wf-report" },
                        React.createElement("div", { className: "metrics compact" },
                            React.createElement("div", { className: "metric" },
                                React.createElement("span", null, "\u0421\u0442\u0440\u043E\u043A"),
                                React.createElement("strong", null, selectedReport.rows)),
                            React.createElement("div", { className: "metric" },
                                React.createElement("span", null, "\u0421\u0442\u043E\u043B\u0431\u0446\u043E\u0432"),
                                React.createElement("strong", null, selectedReport.columns)),
                            selectedReport.removed !== undefined ? React.createElement("div", { className: "metric" },
                                React.createElement("span", null, "\u0418\u0441\u043A\u043B\u044E\u0447\u0435\u043D\u043E"),
                                React.createElement("strong", null, selectedReport.removed)) : null),
                        Array.isArray(selectedReport.statistics) ? React.createElement("div", { className: "data-scroll" },
                            React.createElement("table", { className: "data-table" },
                                React.createElement("thead", null,
                                    React.createElement("tr", null,
                                        React.createElement("th", null, "\u041F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C"),
                                        React.createElement("th", null, "N"),
                                        React.createElement("th", null, "\u041F\u0440\u043E\u043F\u0443\u0441\u043A\u0438"),
                                        React.createElement("th", null, "\u0421\u0440\u0435\u0434\u043D\u0435\u0435"),
                                        React.createElement("th", null, "SD"),
                                        React.createElement("th", null, "\u041C\u0435\u0434\u0438\u0430\u043D\u0430"))),
                                React.createElement("tbody", null, selectedReport.statistics.map((r) => React.createElement("tr", { key: r.column },
                                    React.createElement("td", null, r.column),
                                    React.createElement("td", null, r.n),
                                    React.createElement("td", null, r.missing),
                                    React.createElement("td", null, fmt(r.mean)),
                                    React.createElement("td", null, fmt(r.sd)),
                                    React.createElement("td", null, fmt(r.median))))))) : null,
                        ((_c = selectedReport.statistics) === null || _c === void 0 ? void 0 : _c.result) ? React.createElement("div", { className: "wf-stat" },
                            React.createElement("h4", null,
                                "\u0420\u0430\u0437\u043D\u0438\u0446\u0430 \u0441\u0440\u0435\u0434\u043D\u0438\u0445 B \u2212 A: ",
                                fmt(selectedReport.statistics.result.difference_b_minus_a)),
                            React.createElement("p", null,
                                "95% \u0414\u0418: [",
                                fmt(selectedReport.statistics.result.ci_low),
                                "; ",
                                fmt(selectedReport.statistics.result.ci_high),
                                "] \u00B7 p = ",
                                pFmt(selectedReport.statistics.result.p_value)),
                            React.createElement("p", { className: "text-note" }, "\u0421\u0440\u0430\u0432\u043D\u0435\u043D\u0438\u0435 \u043D\u0435 \u043F\u043E\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0430\u0435\u0442 \u043F\u0440\u0438\u0447\u0438\u043D\u043D\u043E\u0441\u0442\u044C; \u0438\u0437\u0443\u0447\u0438\u0442\u0435 \u0434\u043E\u043F\u0443\u0449\u0435\u043D\u0438\u044F \u043C\u0435\u0442\u043E\u0434\u0430 \u0438 \u0441\u0442\u0440\u0443\u043A\u0442\u0443\u0440\u0443 \u043D\u0430\u0431\u043B\u044E\u0434\u0435\u043D\u0438\u0439.")) : null,
                        selectedReport.kind === 'correlation' && selectedReport.statistics ? React.createElement("div", { className: "wf-stat" },
                            React.createElement("h4", null,
                                "\u041A\u043E\u0440\u0440\u0435\u043B\u044F\u0446\u0438\u044F ",
                                selectedReport.statistics.method === 'spearman' ? 'Спирмена' : 'Пирсона',
                                ": ",
                                fmt(selectedReport.statistics.coefficient)),
                            React.createElement("p", null,
                                "N = ",
                                selectedReport.statistics.n,
                                " \u00B7 p = ",
                                pFmt(selectedReport.statistics.p_value),
                                " \u00B7 \u043F\u043E\u043B\u043D\u044B\u0445 \u043F\u0430\u0440: ",
                                selectedReport.statistics.n),
                            selectedReport.statistics.ci_95_approx ? React.createElement("p", null,
                                "\u041F\u0440\u0438\u0431\u043B\u0438\u0436\u0451\u043D\u043D\u044B\u0439 95% \u0414\u0418: [",
                                fmt(selectedReport.statistics.ci_95_approx[0]),
                                "; ",
                                fmt(selectedReport.statistics.ci_95_approx[1]),
                                "]") : null,
                            (selectedReport.statistics.warnings || []).map((w, i) => React.createElement("p", { key: i },
                                "\u26A0 ",
                                w))) : null,
                        selectedReport.chart ? React.createElement("div", { className: "wf-chart", role: "img", "aria-label": selectedReport.chart.title },
                            React.createElement("h4", null, selectedReport.chart.title),
                            React.createElement("p", { className: "text-note" },
                                selectedReport.chart.chart_type === 'histogram' ? 'Гистограмма' : 'Среднее по категориям',
                                " \u00B7 \u0430\u0433\u0440\u0435\u0433\u0438\u0440\u043E\u0432\u0430\u043D\u043D\u044B\u0435 \u0434\u0430\u043D\u043D\u044B\u0435, \u0431\u0435\u0437 \u0438\u043D\u0434\u0438\u0432\u0438\u0434\u0443\u0430\u043B\u044C\u043D\u044B\u0445 \u0437\u0430\u043F\u0438\u0441\u0435\u0439"),
                            React.createElement("div", { className: "wf-chart-bars" }, selectedReport.chart.items.map((item, i) => { const vals = selectedReport.chart.items.map((v) => Number(v.value)); const max = Math.max(1, ...vals.map((v) => Math.abs(v))); const mixed = vals.some((v) => v < 0); const barWidth = item.value === 0 ? 0 : Math.max(2, Math.abs(item.value) / max * (mixed ? 50 : 100)); const offset = mixed ? (item.value < 0 ? 50 - barWidth : 50) : 0; return React.createElement("div", { className: "wf-chart-row", key: i },
                                React.createElement("span", { title: item.label }, item.label),
                                React.createElement("div", { className: 'wf-chart-track ' + (mixed ? 'wf-zero-axis' : '') },
                                    React.createElement("div", { className: "wf-chart-fill", style: { marginLeft: offset + '%', width: barWidth + '%', background: item.value < 0 ? '#c77361' : undefined } })),
                                React.createElement("strong", null, fmt(item.value))); })),
                            selectedReport.chart.missing ? React.createElement("p", { className: "text-note" },
                                "\u041F\u0440\u043E\u043F\u0443\u0449\u0435\u043D\u043D\u044B\u0445 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0439: ",
                                selectedReport.chart.missing) : null) : null,
                        selectedReport.contract ? React.createElement("details", { className: "wf-contract" },
                            React.createElement("summary", null,
                                "\u041A\u043E\u043D\u0442\u0440\u0430\u043A\u0442 \u0434\u0430\u043D\u043D\u044B\u0445 \u00B7 ",
                                selectedReport.contract.columns.length,
                                " \u0441\u0442\u043E\u043B\u0431\u0446\u043E\u0432"),
                            React.createElement("div", { className: "wf-contract-columns" }, selectedReport.contract.columns.map((v) => React.createElement("span", { key: v.name },
                                v.name,
                                ": ",
                                v.type === 'numeric' ? 'числовой' : 'категориальный',
                                " \u00B7 \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u043E\u0432 ",
                                v.missing)))) : null,
                        example ? React.createElement("div", { className: "data-scroll" },
                            React.createElement("table", { className: "data-table" },
                                React.createElement("thead", null,
                                    React.createElement("tr", null, example.columns.map((c) => React.createElement("th", { key: c }, c)))),
                                React.createElement("tbody", null, example.rows.map((r, i) => React.createElement("tr", { key: i }, example.columns.map((c) => React.createElement("td", { key: c }, exactCell(r[c])))))))) : null,
                        canPublish ? React.createElement("div", { className: "wf-publish" },
                            this.viewField('Опубликовать как отдельную таблицу', s.publishName, (v) => this.setState({ publishName: v })),
                            React.createElement("button", { className: "btn primary", disabled: s.busy, onClick: () => this.publish() }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u043D\u043E\u0432\u0443\u044E \u0442\u0430\u0431\u043B\u0438\u0446\u0443")) : null) : null) : React.createElement("div", { className: "panel-empty" }, "\u041D\u0430\u0436\u043C\u0438\u0442\u0435 \u00AB\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u0438 \u0432\u044B\u0447\u0438\u0441\u043B\u0438\u0442\u044C\u00BB \u0438\u043B\u0438 \u0437\u0430\u043F\u0443\u0441\u0442\u0438\u0442\u0435 \u0441\u043E\u0445\u0440\u0430\u043D\u0451\u043D\u043D\u0443\u044E \u0441\u0445\u0435\u043C\u0443. \u0412\u0441\u0435 \u0432\u0435\u0442\u0432\u0438 \u0431\u0443\u0434\u0443\u0442 \u0432\u044B\u043F\u043E\u043B\u043D\u0435\u043D\u044B \u0432 \u0442\u043E\u043F\u043E\u043B\u043E\u0433\u0438\u0447\u0435\u0441\u043A\u043E\u043C \u043F\u043E\u0440\u044F\u0434\u043A\u0435."),
                ((_e = (_d = graph === null || graph === void 0 ? void 0 : graph.comparisons) === null || _d === void 0 ? void 0 : _d.groups) === null || _e === void 0 ? void 0 : _e.length) ? React.createElement("div", { className: "wf-comparisons" },
                    React.createElement("h3", null, "\u0421\u0440\u0430\u0432\u043D\u0435\u043D\u0438\u0435 \u0430\u043D\u0430\u043B\u0438\u0442\u0438\u0447\u0435\u0441\u043A\u0438\u0445 \u0432\u0435\u0442\u0432\u0435\u0439"),
                    React.createElement("p", { className: "text-note" }, "\u0413\u0440\u0443\u043F\u043F\u0438\u0440\u0443\u044E\u0442\u0441\u044F \u0442\u043E\u043B\u044C\u043A\u043E \u043E\u0434\u0438\u043D\u0430\u043A\u043E\u0432\u044B\u0435 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0438 \u0438 \u043C\u0435\u0442\u043E\u0434\u044B \u043D\u0430 \u043E\u0434\u043D\u0438\u0445 \u0438 \u0442\u0435\u0445 \u0436\u0435 \u0438\u0441\u0445\u043E\u0434\u043D\u044B\u0445 \u0432\u0435\u0440\u0441\u0438\u044F\u0445."),
                    graph.comparisons.groups.map((g, i) => React.createElement("div", { key: i, className: "quick-comparison" },
                        React.createElement("h4", null, g.metric),
                        React.createElement("div", { className: "data-scroll" },
                            React.createElement("table", { className: "data-table" },
                                React.createElement("thead", null,
                                    React.createElement("tr", null,
                                        React.createElement("th", null, "\u0421\u0446\u0435\u043D\u0430\u0440\u0438\u0439"),
                                        React.createElement("th", null, "N"),
                                        React.createElement("th", null, "\u042D\u0444\u0444\u0435\u043A\u0442 \u0438\u043B\u0438 \u0441\u0440\u0435\u0434\u043D\u0435\u0435"),
                                        React.createElement("th", null, "p-value"))),
                                React.createElement("tbody", null, g.scenarios.map((r) => { var _a; return React.createElement("tr", { key: r.node_id },
                                    React.createElement("td", null, r.label),
                                    React.createElement("td", null, (_a = r.n) !== null && _a !== void 0 ? _a : '—'),
                                    React.createElement("td", null, fmt(r.estimate)),
                                    React.createElement("td", null, r.p_value === null ? '—' : pFmt(r.p_value))); })))))),
                    React.createElement("div", { className: "note-strip" },
                        React.createElement(I, { n: "alert", size: 15 }),
                        graph.comparisons.notice)) : null,
                React.createElement("div", { className: "note-strip" },
                    React.createElement(I, { n: "shield", size: 16 }),
                    React.createElement("span", null, "\u041D\u0435 \u0438\u0441\u043F\u043E\u043B\u044C\u0437\u0443\u0439\u0442\u0435 workflow \u0434\u043B\u044F \u0432\u044B\u0431\u043E\u0440\u0430 \u043D\u0430\u0438\u0431\u043E\u043B\u0435\u0435 \u0432\u044B\u0433\u043E\u0434\u043D\u043E\u0433\u043E p-value. \u041F\u043E\u043F\u0440\u0430\u0432\u043A\u0438 \u043D\u0430 \u043C\u043D\u043E\u0436\u0435\u0441\u0442\u0432\u0435\u043D\u043D\u044B\u0435 \u0441\u0440\u0430\u0432\u043D\u0435\u043D\u0438\u044F \u0438 \u043E\u0446\u0435\u043D\u043A\u0430 \u0441\u043C\u0435\u0449\u0435\u043D\u0438\u0439 \u043E\u0441\u0442\u0430\u044E\u0442\u0441\u044F \u043E\u0442\u0432\u0435\u0442\u0441\u0442\u0432\u0435\u043D\u043D\u043E\u0441\u0442\u044C\u044E \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u0442\u0435\u043B\u044F."))));
    }
}
/* Descriptive Statistics Studio 2.8 — selectable indicators, multifactor groups and safe reports. */
const DS_METRICS = { n: 'n', missing: 'Пропусков', mean: 'Среднее', median: 'Медиана', mode: 'Мода', sd: 'SD', variance: 'Дисперсия', min: 'Min', max: 'Max', range: 'Размах', q1: 'Q1', q3: 'Q3', iqr: 'IQR', cv: 'CV, %', skewness: 'Асимметрия', kurtosis: 'Эксцесс', se: 'SE', ci95_low: 'ДИ 95%: ниж.', ci95_high: 'ДИ 95%: верх.' };
const DS_BASE = ['n', 'missing', 'mean', 'sd', 'median', 'q1', 'q3', 'min', 'max'];
/* Plots are built exclusively from aggregates returned by the server. */
function DescriptiveShape({ result, kind }) {
    const box = result.box;
    if (!box)
        return React.createElement("div", { className: "panel-empty" }, "\u0414\u043B\u044F \u0434\u0438\u0430\u0433\u0440\u0430\u043C\u043C\u044B \u043D\u0435\u0442 \u043A\u043E\u0440\u0440\u0435\u043A\u0442\u043D\u044B\u0445 \u0447\u0438\u0441\u043B\u043E\u0432\u044B\u0445 \u043D\u0430\u0431\u043B\u044E\u0434\u0435\u043D\u0438\u0439.");
    if (kind === 'box') {
        const lo = box.min, hi = box.max, den = hi - lo || 1;
        const X = (v) => 50 + 450 * (v - lo) / den;
        return React.createElement("div", { className: "ds-shape" },
            React.createElement("svg", { viewBox: "0 0 550 200", role: "img", "aria-label": "Boxplot: \u043A\u0432\u0430\u0440\u0442\u0438\u043B\u044C\u043D\u044B\u0439 \u0438\u043D\u0442\u0435\u0440\u0432\u0430\u043B, \u043C\u0435\u0434\u0438\u0430\u043D\u0430, \u0443\u0441\u044B \u0438 \u043A\u043E\u043B\u0438\u0447\u0435\u0441\u0442\u0432\u043E \u043F\u043E\u0442\u0435\u043D\u0446\u0438\u0430\u043B\u044C\u043D\u044B\u0445 \u0432\u044B\u0431\u0440\u043E\u0441\u043E\u0432" },
                React.createElement("line", { x1: X(box.whisker_low), y1: "94", x2: X(box.whisker_high), y2: "94", stroke: "#13847b", strokeWidth: "3" }),
                React.createElement("line", { x1: X(box.whisker_low), y1: "70", x2: X(box.whisker_low), y2: "118", stroke: "#13847b", strokeWidth: "3" }),
                React.createElement("line", { x1: X(box.whisker_high), y1: "70", x2: X(box.whisker_high), y2: "118", stroke: "#13847b", strokeWidth: "3" }),
                React.createElement("rect", { x: X(box.q1), y: "62", width: Math.max(1, X(box.q3) - X(box.q1)), height: "64", fill: "#d6eee7", stroke: "#13847b", strokeWidth: "2", rx: "3" }),
                React.createElement("line", { x1: X(box.median), y1: "62", x2: X(box.median), y2: "126", stroke: "#165a53", strokeWidth: "4" }),
                React.createElement("text", { x: "50", y: "158", fill: "#628383", fontSize: "13" },
                    "min: ",
                    fmt(lo)),
                React.createElement("text", { x: "500", y: "158", textAnchor: "end", fill: "#628383", fontSize: "13" },
                    "max: ",
                    fmt(hi)),
                React.createElement("text", { x: "275", y: "30", textAnchor: "middle", fontSize: "14", fill: "#265a56" },
                    "\u041C\u0435\u0434\u0438\u0430\u043D\u0430 ",
                    fmt(box.median),
                    " \u00B7 Q1\u2013Q3 ",
                    fmt(box.q1),
                    "\u2013",
                    fmt(box.q3))),
            React.createElement("p", null,
                "\u0423\u0441\u044B \u2014 \u043A\u0440\u0430\u0439\u043D\u0438\u0435 \u043D\u0430\u0431\u043B\u044E\u0434\u0435\u043D\u0438\u044F \u0432 \u043F\u0440\u0435\u0434\u0435\u043B\u0430\u0445 1,5 IQR. \u041F\u043E\u0442\u0435\u043D\u0446\u0438\u0430\u043B\u044C\u043D\u044B\u0445 \u0432\u044B\u0431\u0440\u043E\u0441\u043E\u0432: ",
                React.createElement("strong", null, box.outlier_count),
                ". \u0417\u043D\u0430\u0447\u0435\u043D\u0438\u044F \u043E\u0442\u0434\u0435\u043B\u044C\u043D\u044B\u0445 \u043D\u0430\u0431\u043B\u044E\u0434\u0435\u043D\u0438\u0439 \u043D\u0435 \u043F\u0435\u0440\u0435\u0434\u0430\u044E\u0442\u0441\u044F \u043D\u0430 \u0433\u0440\u0430\u0444\u0438\u043A."));
    }
    if (!result.density || !result.density.length)
        return React.createElement("div", { className: "panel-empty" }, "Violin plot \u043D\u0435\u0434\u043E\u0441\u0442\u0443\u043F\u0435\u043D: \u0434\u043B\u044F \u043E\u0446\u0435\u043D\u043A\u0438 \u043F\u043B\u043E\u0442\u043D\u043E\u0441\u0442\u0438 \u043D\u0443\u0436\u043D\u044B \u043D\u0435\u0441\u043A\u043E\u043B\u044C\u043A\u043E \u0440\u0430\u0437\u043B\u0438\u0447\u0430\u044E\u0449\u0438\u0445\u0441\u044F \u0447\u0438\u0441\u043B\u043E\u0432\u044B\u0445 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0439.");
    const data = result.density, min = data[0].value, max = data[data.length - 1].value, span = max - min || 1, maxD = Math.max(...data.map((d) => d.density), 1e-12);
    const Y = (v) => 20 + (max - v) / span * 220;
    const left = data.map((d) => [270 - 140 * d.density / maxD, Y(d.value)]), right = data.slice().reverse().map((d) => [270 + 140 * d.density / maxD, Y(d.value)]);
    const path = 'M ' + [...left, ...right].map(x => x.join(',')).join(' L ') + ' Z';
    return React.createElement("div", { className: "ds-shape" },
        React.createElement("svg", { viewBox: "0 0 550 275", role: "img", "aria-label": "Violin plot \u2014 \u0441\u0433\u043B\u0430\u0436\u0435\u043D\u043D\u0430\u044F \u043E\u0446\u0435\u043D\u043A\u0430 \u043F\u043B\u043E\u0442\u043D\u043E\u0441\u0442\u0438 \u0440\u0430\u0441\u043F\u0440\u0435\u0434\u0435\u043B\u0435\u043D\u0438\u044F" },
            React.createElement("line", { x1: "270", y1: "20", x2: "270", y2: "240", stroke: "#b6d7d0", strokeWidth: "2" }),
            React.createElement("path", { d: path, fill: "#79cbb6", fillOpacity: ".57", stroke: "#148778", strokeWidth: "2" }),
            React.createElement("line", { x1: "194", x2: "346", y1: Y(box.median), y2: Y(box.median), stroke: "#1d5e56", strokeWidth: "3" }),
            React.createElement("text", { x: "405", y: "30", fill: "#496c72", fontSize: "13" },
                "max ",
                fmt(box.max)),
            React.createElement("text", { x: "405", y: "245", fill: "#496c72", fontSize: "13" },
                "min ",
                fmt(box.min)),
            React.createElement("text", { x: "405", y: Y(box.median) - 6, fill: "#234f4a", fontSize: "12" },
                "\u041C\u0435\u0434\u0438\u0430\u043D\u0430 ",
                fmt(box.median))),
        React.createElement("p", null, "\u0428\u0438\u0440\u0438\u043D\u0430 \u0444\u0438\u0433\u0443\u0440\u044B \u043E\u0442\u0440\u0430\u0436\u0430\u0435\u0442 \u043E\u0446\u0435\u043D\u0451\u043D\u043D\u0443\u044E \u043F\u043B\u043E\u0442\u043D\u043E\u0441\u0442\u044C (KDE). \u0421\u0433\u043B\u0430\u0436\u0438\u0432\u0430\u043D\u0438\u0435 \u0438\u043B\u043B\u044E\u0441\u0442\u0440\u0430\u0442\u0438\u0432\u043D\u043E\u0435 \u0438 \u043D\u0435 \u044F\u0432\u043B\u044F\u0435\u0442\u0441\u044F \u0442\u0435\u0441\u0442\u043E\u043C \u043D\u043E\u0440\u043C\u0430\u043B\u044C\u043D\u043E\u0441\u0442\u0438."));
}
function DescriptiveGroupBoxes({ groups, column }) {
    const points = groups.map((g) => ({ label: g.group, info: g.variables.find((v) => v.column === column) })).filter((v) => { var _a; return (_a = v.info) === null || _a === void 0 ? void 0 : _a.box; });
    if (!points.length)
        return React.createElement("p", { className: "text-note" }, "\u041D\u0435\u0442 \u0447\u0438\u0441\u043B\u043E\u0432\u044B\u0445 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0439 \u0432 \u0433\u0440\u0443\u043F\u043F\u0430\u0445 \u0434\u043B\u044F \u043F\u043E\u0441\u0442\u0440\u043E\u0435\u043D\u0438\u044F boxplot.");
    const low = Math.min(...points.map((v) => v.info.box.min));
    const high = Math.max(...points.map((v) => v.info.box.max));
    const range = high - low || 1;
    const X = (v) => 12 + (v - low) / range * 568;
    return React.createElement("div", { className: "ds-group-boxes" },
        React.createElement("div", { className: "ds-group-axis" },
            "\u0428\u043A\u0430\u043B\u0430: ",
            fmt(low),
            " \u2014 ",
            fmt(high),
            " \u00B7 \u0443\u0441\u044B \u043F\u043E \u043F\u0440\u0430\u0432\u0438\u043B\u0443 1,5 IQR \u00B7 \u0431\u0435\u0437 \u0441\u044B\u0440\u044B\u0445 \u0434\u0430\u043D\u043D\u044B\u0445"),
        points.map((g, i) => {
            const b = g.info.box;
            return React.createElement("div", { className: "ds-group-box-row", key: i },
                React.createElement("span", { title: g.label }, g.label),
                React.createElement("svg", { viewBox: "0 0 592 40", role: "img", "aria-label": 'Boxplot для ' + g.label },
                    React.createElement("line", { x1: X(b.whisker_low), y1: "20", x2: X(b.whisker_high), y2: "20", stroke: "#328c81", strokeWidth: "2" }),
                    React.createElement("line", { x1: X(b.whisker_low), y1: "10", x2: X(b.whisker_low), y2: "30", stroke: "#328c81", strokeWidth: "2" }),
                    React.createElement("line", { x1: X(b.whisker_high), y1: "10", x2: X(b.whisker_high), y2: "30", stroke: "#328c81", strokeWidth: "2" }),
                    React.createElement("rect", { x: X(b.q1), y: "6", width: Math.max(1, X(b.q3) - X(b.q1)), height: "28", rx: "3", fill: "#bce2d9", stroke: "#148b7f", strokeWidth: "2" }),
                    React.createElement("line", { x1: X(b.median), y1: "6", x2: X(b.median), y2: "34", stroke: "#175a53", strokeWidth: "3" })),
                React.createElement("small", null,
                    "n=",
                    b.n,
                    "; \u0432\u044B\u0431\u0440\u043E\u0441\u043E\u0432: ",
                    b.outlier_count));
        }));
}
class DescriptiveStudioView extends React.Component {
    componentWillUnmount() { ++this.request; }
    constructor(props) {
        var _a;
        super(props);
        this.request = 0;
        this.state = { datasetId: props.defaultDatasetId || ((_a = props.datasets[0]) === null || _a === void 0 ? void 0 : _a.id) || '', meta: null, selected: [], types: {}, orders: {}, orderDraft: {}, groupBy: '', groupExtra: [], groupFocus: '', plotKind: 'hist', bins: 'auto', normality: true, result: null, focus: '', tab: 'summary', showAdvanced: false, search: '', metricKeys: props.compact === undefined ? DS_BASE : Object.keys(DS_METRICS), showAllColumns: false, presets: [], presetName: '', presetId: '', busy: false, error: '', notice: '' };
    }
    componentDidMount() { if (this.state.datasetId)
        this.openDataset(this.state.datasetId); }
    componentDidUpdate(old, previous) { var _a, _b; if (old.projectId !== this.props.projectId && this.props.datasets.length)
        this.openDataset(this.props.datasets[0].id); if (previous.result && !this.state.result)
        (_b = (_a = this.props).onResult) === null || _b === void 0 ? void 0 : _b.call(_a, null); }
    base() { return u(this.props.projectId, this.state.datasetId) + '/descriptive'; }
    async task(fn) {
        const token = ++this.request;
        this.setState({ busy: true, error: '', notice: '' });
        try {
            const value = await fn();
            if (token !== this.request)
                return null;
            this.setState({ busy: false });
            return value;
        }
        catch (e) {
            if (token === this.request)
                this.setState({ busy: false, error: e.message || String(e) });
            return null;
        }
    }
    async openDataset(did) {
        this.setState({ datasetId: did, meta: null, selected: [], types: {}, orders: {}, orderDraft: {}, groupBy: '', groupExtra: [], groupFocus: '', plotKind: 'hist', result: null, focus: '', presets: [], presetId: '' });
        if (!did)
            return;
        const result = await this.task(() => Promise.all([api(u(this.props.projectId, did) + '/descriptive/metadata'), api(u(this.props.projectId, did) + '/descriptive/presets')]));
        if (result && this.state.datasetId === did) {
            this.setState({ meta: result[0], selected: result[0].columns.filter((x) => x.selected).map((x) => x.name), presets: result[1].presets });
        }
    }
    spec() { var _a; const s = this.state; return { expected_version: (_a = s.meta) === null || _a === void 0 ? void 0 : _a.version, columns: s.selected, types: Object.fromEntries(Object.entries(s.types).map(([key, value]) => [key, value === 'ordinal' ? 'categorical' : value])), orders: Object.fromEntries(Object.entries(s.orders).filter(([key]) => s.types[key] === 'ordinal' && s.selected.includes(key))), group_by: s.groupBy ? [s.groupBy, ...s.groupExtra.filter((v) => v && v !== s.groupBy)].filter((v, i, a) => a.indexOf(v) === i) : null, bins: s.bins === 'auto' ? 'auto' : Number(s.bins), normality: s.normality }; }
    setSelection(cols) { this.setState({ selected: cols, result: null, focus: '' }); }
    changeType(name, kind) { this.setState({ types: { ...this.state.types, [name]: kind }, result: null }); }
    async calculate() {
        var _a, _b, _c, _d, _e;
        if (!this.state.selected.length) {
            this.setState({ error: 'Выберите хотя бы один показатель' });
            return;
        }
        const emptyOrder = this.state.selected.find((name) => this.state.types[name] === 'ordinal' && !(this.state.orders[name] || []).length);
        if (emptyOrder) {
            this.setState({ error: 'Для порядковой шкалы «' + emptyOrder + '» укажите порядок категорий через запятую.' });
            return;
        }
        const base = this.base(), spec = this.spec(), name = (_a = this.props.datasets.find(d => d.id === this.state.datasetId)) === null || _a === void 0 ? void 0 : _a.name;
        const r = await this.task(() => api(base + '/preview', 'POST', spec));
        if (r && base === this.base() && JSON.stringify(spec) === JSON.stringify(this.spec())) {
            this.setState({ result: r, pinned: { base, spec, name }, focus: ((_b = r.variables[0]) === null || _b === void 0 ? void 0 : _b.column) || '', tab: 'summary', groupFocus: ((_c = r.variables.find((v) => v.kind === 'numeric')) === null || _c === void 0 ? void 0 : _c.column) || '', notice: 'Полная сводка рассчитана по всей таблице; исходные данные не изменены.' });
            (_e = (_d = this.props).onResult) === null || _e === void 0 ? void 0 : _e.call(_d, r);
        }
    }
    async exportReport(kind) {
        if (!this.state.result)
            return;
        const { base, spec } = this.state.pinned;
        const shown = this.state.result;
        const transferId = transferStart('Отчёт ' + kind.toUpperCase(), 'export');
        transferChange(transferId, { phase: 'processing', detail: 'Формирование отчёта…' });
        const payload = await this.task(() => api(base + '/export', 'POST', { spec, format: kind, signature: shown.signature }));
        if (!payload || this.state.result !== shown) {
            transferChange(transferId, { phase: 'failed', detail: 'Отчёт не получен или исходный результат изменился.' });
            return;
        }
        try {
            const raw = atob(payload.data_base64);
            const bytes = new Uint8Array(raw.length);
            for (let i = 0; i < raw.length; i++)
                bytes[i] = raw.charCodeAt(i);
            handoffFile(new Blob([bytes], { type: payload.mime }), payload.filename, transferId);
        }
        catch (e) {
            transferChange(transferId, { phase: 'failed', detail: String(e) });
            this.setState({ error: String(e) });
            return;
        }
        this.setState({ notice: 'Отчёт ' + kind.toUpperCase() + ' сформирован из текущей закреплённой версии данных.' });
    }
    async savePreset() {
        const name = this.state.presetName.trim();
        if (!name) {
            this.setState({ error: 'Введите название набора показателей' });
            return;
        }
        const r = await this.task(() => api(this.base() + '/presets', 'POST', { name, spec: this.spec() }));
        if (r) {
            const all = await api(this.base() + '/presets');
            this.setState({ presets: all.presets, presetId: r.id, presetName: '', notice: 'Набор показателей сохранён.' });
        }
    }
    async removePreset() {
        const id = this.state.presetId;
        if (!id)
            return;
        const r = await this.task(() => api(this.base() + '/presets/' + encodeURIComponent(id), 'DELETE'));
        if (r) {
            const all = await api(this.base() + '/presets');
            this.setState({ presets: all.presets, presetId: '', notice: 'Набор удалён.' });
        }
    }
    loadPreset(id) {
        const p = this.state.presets.find((x) => x.id === id);
        if (!p)
            return;
        const allowed = this.state.meta.columns.map((c) => c.name);
        this.setState({ presetId: id, selected: (p.spec.columns || []).filter((x) => allowed.includes(x)), types: { ...(p.spec.types || {}), ...Object.fromEntries(Object.keys(p.spec.orders || {}).map(k => [k, 'ordinal'])) }, orders: p.spec.orders || {}, orderDraft: {}, groupBy: allowed.includes(Array.isArray(p.spec.group_by) ? p.spec.group_by[0] : p.spec.group_by) ? (Array.isArray(p.spec.group_by) ? p.spec.group_by[0] : p.spec.group_by) : '', groupExtra: (Array.isArray(p.spec.group_by) ? p.spec.group_by.slice(1) : []).filter((v) => allowed.includes(v)), bins: p.spec.bins || 'auto', normality: p.spec.normality !== false, result: null, notice: 'Набор загружен. Нажмите «Рассчитать», чтобы проверить текущую версию данных.' });
    }
    exportCsv() {
        const r = this.state.result;
        if (!r)
            return;
        const keys = this.state.metricKeys;
        const csvCell = (v) => { let t = v === null || v === undefined ? '' : String(v); if (typeof v === 'string' && /^[=+@\-]/.test(t))
            t = "'" + t; return '"' + t.replace(/"/g, '""') + '"'; };
        const lines = [['Показатель', 'Шкала', ...keys.map((k) => DS_METRICS[k])]];
        r.variables.forEach((v) => { const m = v.kind === 'numeric' ? v.result.metrics : {}; lines.push([v.column, v.kind, ...keys.map((k) => { var _a; return k === 'n' ? v.result.n : k === 'missing' ? v.result.missing : ((_a = m[k]) !== null && _a !== void 0 ? _a : ''); })]); });
        const csv = '\ufeff' + lines.map(row => row.map(csvCell).join(';')).join('\r\n');
        handoffFile(new Blob([csv], { type: 'text/csv;charset=utf-8' }), 'statobr_descriptive_v' + r.dataset_version + '.csv');
    }
    render() {
        var _a, _b, _c;
        const s = this.state, m = s.meta, r = s.result;
        const compact = this.props.compact === true;
        const visibleColumns = m ? m.columns.filter((x) => x.name.toLowerCase().includes(s.search.toLowerCase())) : [];
        const limitedColumns = compact && !s.search && !s.showAllColumns ? visibleColumns.slice(0, 7) : visibleColumns;
        const summaryKeys = compact ? ['n', 'missing', 'mean', 'sd', 'median'] : s.metricKeys;
        const activeTab = compact && ['distribution', 'groups'].includes(s.tab) ? 'summary' : s.tab;
        return React.createElement("div", { className: 'ds-page ' + (compact ? 'ds-compact' : 'ds-detailed') },
            !this.props.onResult ? React.createElement("section", { className: "ds-hero" },
                React.createElement("div", null,
                    React.createElement("span", { className: "eyebrow" }, "DESCRIPTIVE STATISTICS STUDIO"),
                    React.createElement("h2", null, "\u041E\u043F\u0438\u0441\u0430\u0442\u044C \u0432\u0441\u044E \u0442\u0430\u0431\u043B\u0438\u0446\u0443 \u0437\u0430 \u043E\u0434\u0438\u043D \u0440\u0430\u0441\u0447\u0451\u0442"),
                    React.createElement("p", null, "\u041F\u043E \u0443\u043C\u043E\u043B\u0447\u0430\u043D\u0438\u044E \u0432\u044B\u0431\u0440\u0430\u043D\u044B \u0432\u0441\u0435 \u043F\u043E\u0434\u0445\u043E\u0434\u044F\u0449\u0438\u0435 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0438. \u041C\u043E\u0436\u043D\u043E \u0441\u043E\u0431\u0440\u0430\u0442\u044C \u0441\u043E\u0431\u0441\u0442\u0432\u0435\u043D\u043D\u044B\u0439 \u043D\u0430\u0431\u043E\u0440, \u0438\u0437\u043C\u0435\u043D\u0438\u0442\u044C \u0448\u043A\u0430\u043B\u044B \u0438\u043B\u0438 \u0440\u0430\u0437\u0431\u0438\u0442\u044C \u0432\u044B\u0431\u043E\u0440\u043A\u0443 \u043D\u0430 \u0433\u0440\u0443\u043F\u043F\u044B.")),
                React.createElement("div", { className: "ds-hero-metric" },
                    React.createElement("strong", null, m ? m.rows : '—'),
                    React.createElement("span", null, "\u0437\u0430\u043F\u0438\u0441\u0435\u0439 \u0432 \u0442\u0430\u0431\u043B\u0438\u0446\u0435"))) : null,
            React.createElement("section", { className: "panel ds-controls" },
                React.createElement("header", { className: "panel-head" },
                    React.createElement("div", null,
                        React.createElement("h3", null, this.props.onResult ? 'Выберите показатели' : '1. Выберите данные и показатели'),
                        React.createElement("p", null, "\u0421\u0438\u0441\u0442\u0435\u043C\u0430 \u0430\u0432\u0442\u043E\u043C\u0430\u0442\u0438\u0447\u0435\u0441\u043A\u0438 \u043F\u0440\u0435\u0434\u043B\u0430\u0433\u0430\u0435\u0442 \u0448\u043A\u0430\u043B\u044B, \u043D\u043E \u043E\u043A\u043E\u043D\u0447\u0430\u0442\u0435\u043B\u044C\u043D\u043E\u0435 \u0440\u0435\u0448\u0435\u043D\u0438\u0435 \u0437\u0430 \u0432\u0430\u043C\u0438."))),
                React.createElement("div", { className: "ds-pick-row" },
                    !this.props.onResult ? field('Таблица', React.createElement("select", { "aria-label": "\u0422\u0430\u0431\u043B\u0438\u0446\u0430 \u043E\u043F\u0438\u0441\u0430\u0442\u0435\u043B\u044C\u043D\u043E\u0439 \u0441\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u043A\u0438", value: s.datasetId, onChange: (e) => this.openDataset(e.target.value) }, this.props.datasets.map((d) => React.createElement("option", { key: d.id, value: d.id },
                        d.name,
                        " \u00B7 \u0432\u0435\u0440\u0441\u0438\u044F ",
                        d.current_version)))) : null,
                    field('Сохранённый набор показателей', React.createElement("select", { "aria-label": "\u041D\u0430\u0431\u043E\u0440 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0435\u0439", value: s.presetId, onChange: (e) => this.loadPreset(e.target.value) },
                        React.createElement("option", { value: "" }, "\u0412\u0441\u0435 / \u0442\u0435\u043A\u0443\u0449\u0438\u0439 \u0432\u044B\u0431\u043E\u0440"),
                        s.presets.map((x) => React.createElement("option", { key: x.id, value: x.id }, x.name)))),
                    s.presetId ? React.createElement("button", { className: "btn subtle ds-delete", onClick: () => this.removePreset(), disabled: s.busy }, "\u0423\u0434\u0430\u043B\u0438\u0442\u044C \u043D\u0430\u0431\u043E\u0440") : null),
                m ? React.createElement("div", { className: "ds-select-top" },
                    React.createElement("strong", null,
                        "\u041F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0438: ",
                        s.selected.length,
                        " \u0438\u0437 ",
                        m.columns.length),
                    React.createElement("div", null,
                        React.createElement("button", { className: "link-btn", onClick: () => this.setSelection(m.columns.filter((x) => x.kind !== 'identifier').map((x) => x.name)) }, "\u0412\u0441\u0435 \u043F\u043E\u0434\u0445\u043E\u0434\u044F\u0449\u0438\u0435"),
                        React.createElement("button", { className: "link-btn", onClick: () => this.setSelection(m.columns.filter((x) => x.kind === 'numeric').map((x) => x.name)) }, "\u0422\u043E\u043B\u044C\u043A\u043E \u043A\u043E\u043B\u0438\u0447\u0435\u0441\u0442\u0432\u0435\u043D\u043D\u044B\u0435"),
                        React.createElement("button", { className: "link-btn", onClick: () => this.setSelection(m.columns.filter((x) => x.kind === 'categorical').map((x) => x.name)) }, "\u0422\u043E\u043B\u044C\u043A\u043E \u043A\u0430\u0442\u0435\u0433\u043E\u0440\u0438\u0438"),
                        React.createElement("button", { className: "link-btn", onClick: () => this.setSelection([]) }, "\u0421\u043D\u044F\u0442\u044C \u0432\u044B\u0431\u043E\u0440"))) : null,
                React.createElement("input", { className: "ds-search", "aria-label": "\u041F\u043E\u0438\u0441\u043A \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044F", placeholder: "\u041D\u0430\u0439\u0442\u0438 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C \u043F\u043E \u043D\u0430\u0437\u0432\u0430\u043D\u0438\u044E\u2026", value: s.search, onChange: (e) => this.setState({ search: e.target.value }) }),
                m ? React.createElement("div", { className: "ds-column-list" }, limitedColumns.map((x) => {
                    var _a;
                    const selected = s.selected.includes(x.name);
                    const kind = s.types[x.name] || x.kind;
                    return React.createElement("div", { className: 'ds-column ' + (selected ? 'chosen' : ''), key: x.name },
                        React.createElement("label", { title: x.warning || '' },
                            React.createElement("input", { type: "checkbox", checked: selected, onChange: (e) => this.setSelection(e.target.checked ? [...s.selected, x.name] : s.selected.filter((v) => v !== x.name)) }),
                            React.createElement("span", { className: "ds-column-title" },
                                React.createElement("strong", null, x.label),
                                React.createElement("small", null,
                                    x.name !== x.label ? x.name + ' · ' : '',
                                    x.missing,
                                    " \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u043E\u0432 \u00B7 ",
                                    x.unique,
                                    " \u0443\u043D\u0438\u043A\u0430\u043B\u044C\u043D\u044B\u0445"))),
                        React.createElement("select", { "aria-label": 'Шкала ' + x.name, value: kind, onChange: (e) => this.changeType(x.name, e.target.value) },
                            React.createElement("option", { value: "numeric" }, "\u0427\u0438\u0441\u043B\u043E\u0432\u043E\u0439"),
                            React.createElement("option", { value: "categorical" }, "\u041A\u0430\u0442\u0435\u0433\u043E\u0440\u0438\u0438"),
                            React.createElement("option", { value: "ordinal" }, "\u041F\u043E\u0440\u044F\u0434\u043A\u043E\u0432\u0430\u044F"),
                            x.kind === 'identifier' ? React.createElement("option", { value: "identifier" }, "\u0418\u0434\u0435\u043D\u0442\u0438\u0444\u0438\u043A\u0430\u0442\u043E\u0440") : null),
                        kind === 'ordinal' && selected ? React.createElement("input", { className: "ds-order-input", "aria-label": 'Порядок категорий ' + x.name, placeholder: "\u041F\u043E\u0440\u044F\u0434\u043E\u043A: \u043D\u0438\u0437\u043A\u0438\u0439, \u0441\u0440\u0435\u0434\u043D\u0438\u0439, \u0432\u044B\u0441\u043E\u043A\u0438\u0439", value: (_a = s.orderDraft[x.name]) !== null && _a !== void 0 ? _a : (s.orders[x.name] || []).join(', '), onChange: (e) => this.setState({ orderDraft: { ...s.orderDraft, [x.name]: e.target.value }, orders: { ...s.orders, [x.name]: e.target.value.split(',').map((v) => v.trim()).filter(Boolean) }, result: null }) }) : null);
                })) : React.createElement("div", { className: "panel-empty" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u0442\u0430\u0431\u043B\u0438\u0446\u0443 \u0434\u043B\u044F \u0430\u043D\u0430\u043B\u0438\u0437\u0430."),
                compact && !s.search && visibleColumns.length > 7 ? React.createElement("button", { type: "button", className: "link-btn ds-show-columns", onClick: () => this.setState({ showAllColumns: !s.showAllColumns }) }, s.showAllColumns ? 'Свернуть список' : `Показать все ${visibleColumns.length} показателей`) : null,
                React.createElement("div", { className: "ds-pick-row ds-after-selection" },
                    field('Разделить данные по группам (необязательно)', React.createElement("select", { "aria-label": "\u0413\u0440\u0443\u043F\u043F\u0438\u0440\u043E\u0432\u0430\u0442\u044C \u043E\u043F\u0438\u0441\u0430\u0442\u0435\u043B\u044C\u043D\u0443\u044E \u0441\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u043A\u0443", value: s.groupBy, onChange: (e) => this.setState({ groupBy: e.target.value, groupExtra: [], result: null }) },
                        React.createElement("option", { value: "" }, "\u0411\u0435\u0437 \u0433\u0440\u0443\u043F\u043F\u0438\u0440\u043E\u0432\u043A\u0438 \u2014 \u0432\u0441\u044F \u0442\u0430\u0431\u043B\u0438\u0446\u0430"), m === null || m === void 0 ? void 0 :
                        m.columns.filter((x) => x.unique >= 1 && x.unique <= 16).map((x) => React.createElement("option", { key: x.name, value: x.name }, x.name))), 'Например, регион, экспериментальная группа или период.'),
                    s.groupBy ? field('Дополнительная группировка (необязательно)', React.createElement("select", { "aria-label": "\u0414\u043E\u043F\u043E\u043B\u043D\u0438\u0442\u0435\u043B\u044C\u043D\u044B\u0439 \u043F\u0440\u0438\u0437\u043D\u0430\u043A \u0433\u0440\u0443\u043F\u043F\u0438\u0440\u043E\u0432\u043A\u0438", value: s.groupExtra[0] || '', onChange: (e) => this.setState({ groupExtra: e.target.value ? [e.target.value] : [], result: null }) },
                        React.createElement("option", { value: "" }, "\u0422\u043E\u043B\u044C\u043A\u043E \u043E\u0434\u0438\u043D \u043F\u0440\u0438\u0437\u043D\u0430\u043A"), m === null || m === void 0 ? void 0 :
                        m.columns.filter((x) => x.name !== s.groupBy && x.unique >= 1 && x.unique <= 16).map((x) => React.createElement("option", { value: x.name, key: x.name }, x.name))), 'Вместе с первым признаком, например регион × период. Максимум 24 сочетания.') : null,
                    s.groupBy && s.groupExtra[0] ? field('Третий признак (по желанию)', React.createElement("select", { "aria-label": "\u0422\u0440\u0435\u0442\u0438\u0439 \u043F\u0440\u0438\u0437\u043D\u0430\u043A \u0433\u0440\u0443\u043F\u043F\u0438\u0440\u043E\u0432\u043A\u0438", value: s.groupExtra[1] || '', onChange: (e) => this.setState({ groupExtra: e.target.value ? [s.groupExtra[0], e.target.value] : [s.groupExtra[0]], result: null }) },
                        React.createElement("option", { value: "" }, "\u041D\u0435 \u0434\u043E\u0431\u0430\u0432\u043B\u044F\u0442\u044C"), m === null || m === void 0 ? void 0 :
                        m.columns.filter((x) => x.name !== s.groupBy && x.name !== s.groupExtra[0] && x.unique >= 1 && x.unique <= 16).map((x) => React.createElement("option", { value: x.name, key: x.name }, x.name))), 'До трёх признаков; не более 24 непустых сочетаний.') : null,
                    React.createElement("label", { className: "ds-check" },
                        React.createElement("input", { type: "checkbox", checked: s.normality, onChange: (e) => this.setState({ normality: e.target.checked, result: null }) }),
                        " \u041F\u0440\u043E\u0432\u0435\u0440\u044F\u0442\u044C \u043D\u043E\u0440\u043C\u0430\u043B\u044C\u043D\u043E\u0441\u0442\u044C \u043A\u043E\u043B\u0438\u0447\u0435\u0441\u0442\u0432\u0435\u043D\u043D\u044B\u0445 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0435\u0439")),
                !compact ? React.createElement("details", { className: "ds-details" },
                    React.createElement("summary", null, "\u0414\u043E\u043F\u043E\u043B\u043D\u0438\u0442\u0435\u043B\u044C\u043D\u044B\u0435 \u043D\u0430\u0441\u0442\u0440\u043E\u0439\u043A\u0438"),
                    React.createElement("div", { className: "ds-pick-row" },
                        field('Интервалы гистограммы', React.createElement("select", { "aria-label": "\u0418\u043D\u0442\u0435\u0440\u0432\u0430\u043B\u044B \u0433\u0438\u0441\u0442\u043E\u0433\u0440\u0430\u043C\u043C\u044B", value: s.bins, onChange: (e) => this.setState({ bins: e.target.value, result: null }) },
                            React.createElement("option", { value: "auto" }, "\u0410\u0432\u0442\u043E\u043C\u0430\u0442\u0438\u0447\u0435\u0441\u043A\u0438"),
                            [5, 8, 10, 12, 16, 20, 30, 40].map(i => React.createElement("option", { key: i, value: i }, i)))),
                        React.createElement("div", { className: "ds-metric-toggle" },
                            React.createElement("strong", null, "\u0421\u0442\u043E\u043B\u0431\u0446\u044B \u0438\u0442\u043E\u0433\u043E\u0432\u043E\u0439 \u0441\u0432\u043E\u0434\u043A\u0438"),
                            React.createElement("div", null, Object.keys(DS_METRICS).map(k => React.createElement("label", { key: k },
                                React.createElement("input", { type: "checkbox", checked: s.metricKeys.includes(k), onChange: (e) => this.setState({ metricKeys: e.target.checked ? [...s.metricKeys, k] : s.metricKeys.filter((v) => v !== k) }) }),
                                DS_METRICS[k])))))) : null,
                React.createElement("div", { className: "ds-actions" },
                    React.createElement("button", { className: "btn primary", disabled: !m || !s.selected.length || s.busy, onClick: () => this.calculate() }, s.busy ? 'Вычисляем…' : 'Рассчитать описательную статистику'),
                    React.createElement("span", null, m ? `Все ${m.rows} строк · выбранные показатели: ${s.selected.length}` : '')),
                s.error ? React.createElement("div", { className: "toast error", role: "alert" }, s.error) : null,
                s.notice ? React.createElement("div", { className: "note-strip" },
                    React.createElement(I, { n: "check" }),
                    " ",
                    s.notice) : null),
            r ? React.createElement("div", { className: "ds-results", "data-testid": "descriptive-results" },
                React.createElement("section", { className: "ds-results-top" },
                    React.createElement("div", null,
                        React.createElement("span", { className: "eyebrow" }, (_a = s.pinned) === null || _a === void 0 ? void 0 :
                            _a.name,
                            " \u00B7 \u0412\u0415\u0420\u0421\u0418\u042F ",
                            r.dataset_version),
                        React.createElement("h2", null,
                            r.variables.length,
                            " \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0435\u0439 \u043E\u043F\u0438\u0441\u0430\u043D\u044B"),
                        React.createElement("p", null,
                            r.rows,
                            " \u0441\u0442\u0440\u043E\u043A \u0432 \u0442\u0430\u0431\u043B\u0438\u0446\u0435 \u00B7 ",
                            r.variables.filter((v) => v.kind === 'numeric').length,
                            " \u043A\u043E\u043B\u0438\u0447\u0435\u0441\u0442\u0432\u0435\u043D\u043D\u044B\u0445 \u00B7 ",
                            r.variables.filter((v) => v.kind === 'categorical').length,
                            " \u043A\u0430\u0442\u0435\u0433\u043E\u0440\u0438\u0430\u043B\u044C\u043D\u044B\u0445")),
                    React.createElement("div", { className: "ds-export-actions" },
                        React.createElement("button", { className: "btn secondary", onClick: () => this.exportCsv() }, "CSV"),
                        React.createElement("button", { className: "btn secondary", disabled: s.busy, onClick: () => this.exportReport('docx') }, "\u041E\u0442\u0447\u0451\u0442 Word"),
                        React.createElement("button", { className: "btn secondary", disabled: s.busy, onClick: () => this.exportReport('pdf') }, "\u041E\u0442\u0447\u0451\u0442 PDF"))),
                r.warnings.map((x, i) => React.createElement("div", { className: "stat-issue", key: i },
                    React.createElement(I, { n: "alert" }),
                    x)),
                React.createElement("div", { className: "ds-result-tabs" }, (compact ? [['summary', 'Сводная таблица'], ['interpretation', 'Выводы']] : [['summary', 'Сводная таблица'], ['distribution', 'Распределения'], ['groups', 'По группам'], ['interpretation', 'Описание результатов']]).map((x) => React.createElement("button", { key: x[0], className: activeTab === x[0] ? 'active' : '', onClick: () => this.setState({ tab: x[0] }) }, x[1]))),
                activeTab === 'summary' ? React.createElement("section", { className: "panel ds-summary" },
                    React.createElement("div", { className: "data-scroll" },
                        React.createElement("table", { className: "data-table striped" },
                            React.createElement("thead", null,
                                React.createElement("tr", null,
                                    React.createElement("th", null, "\u041F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C"),
                                    React.createElement("th", null, "\u0422\u0438\u043F"),
                                    summaryKeys.map((k) => React.createElement("th", { key: k }, DS_METRICS[k])))),
                            React.createElement("tbody", null, r.variables.map((x) => React.createElement("tr", { key: x.column },
                                React.createElement("td", null,
                                    React.createElement("button", { className: "link-btn", onClick: () => { var _a, _b; if (compact)
                                            (_b = (_a = this.props).onRequestFull) === null || _b === void 0 ? void 0 : _b.call(_a); this.setState({ tab: 'distribution', focus: x.column }); } }, x.label)),
                                React.createElement("td", null, x.kind === 'numeric' ? 'Число' : 'Категории'),
                                summaryKeys.map((k) => React.createElement("td", { key: k }, fmt(k === 'n' ? x.result.n : k === 'missing' ? x.result.missing : x.kind === 'numeric' ? x.result.metrics[k] : null)))))))),
                    React.createElement("p", { className: "text-note" },
                        compact ? 'Нажмите на название показателя, чтобы открыть его распределение и подробные параметры. ' : 'Для категорий отдельная таблица частот находится на вкладке «Распределения». ',
                        "\u041F\u0443\u0441\u0442\u044B\u0435 \u043A\u043B\u0435\u0442\u043A\u0438 \u043E\u0437\u043D\u0430\u0447\u0430\u044E\u0442 \u043D\u0435\u043F\u0440\u0438\u043C\u0435\u043D\u0438\u043C\u044B\u0439 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C, \u0430 \u043D\u0435 \u043D\u0443\u043B\u0435\u0432\u043E\u0435 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0435.")) : null,
                activeTab === 'distribution' ? React.createElement("section", { className: "panel ds-distribution" },
                    field('Подробнее о показателе', React.createElement("select", { "aria-label": "\u041F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C \u0434\u043B\u044F \u0440\u0430\u0441\u043F\u0440\u0435\u0434\u0435\u043B\u0435\u043D\u0438\u044F", value: s.focus, onChange: (e) => this.setState({ focus: e.target.value }) }, r.variables.map((x) => React.createElement("option", { key: x.column, value: x.column }, x.label)))),
                    r.variables.filter((x) => x.column === s.focus).map((x) => React.createElement("div", { key: x.column },
                        React.createElement("div", { className: "ds-focus-title" },
                            React.createElement("h3", null,
                                x.label,
                                " ",
                                x.unit ? '(' + x.unit + ')' : ''),
                            React.createElement("span", null,
                                x.result.n,
                                " \u043A\u043E\u0440\u0440\u0435\u043A\u0442\u043D\u044B\u0445 \u00B7 ",
                                x.result.missing,
                                " \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u043E\u0432")),
                        x.kind === 'numeric' ? React.createElement("div", null,
                            React.createElement("div", { className: "ds-plot-select" },
                                React.createElement("strong", null, "\u0422\u0438\u043F \u0434\u0438\u0430\u0433\u0440\u0430\u043C\u043C\u044B"),
                                React.createElement("select", { "aria-label": "\u0412\u0438\u0434 \u0440\u0430\u0441\u043F\u0440\u0435\u0434\u0435\u043B\u0435\u043D\u0438\u044F", value: s.plotKind, onChange: (e) => this.setState({ plotKind: e.target.value }) },
                                    React.createElement("option", { value: "hist" }, "\u0413\u0438\u0441\u0442\u043E\u0433\u0440\u0430\u043C\u043C\u0430 \u0438 Q\u2013Q"),
                                    React.createElement("option", { value: "box" }, "Boxplot \u2014 \u043A\u0432\u0430\u0440\u0442\u0438\u043B\u0438 \u0438 \u0432\u044B\u0431\u0440\u043E\u0441\u044B"),
                                    React.createElement("option", { value: "violin" }, "Violin \u2014 \u0444\u043E\u0440\u043C\u0430 \u0440\u0430\u0441\u043F\u0440\u0435\u0434\u0435\u043B\u0435\u043D\u0438\u044F"))),
                            React.createElement("div", { className: "ds-plot-grid" },
                                React.createElement("div", null, s.plotKind === 'hist' ? React.createElement("div", null,
                                    React.createElement("strong", null, "\u0420\u0430\u0441\u043F\u0440\u0435\u0434\u0435\u043B\u0435\u043D\u0438\u0435 \u043F\u043E \u0438\u043D\u0442\u0435\u0440\u0432\u0430\u043B\u0430\u043C"),
                                    React.createElement("div", { className: "ds-bars" }, x.result.distribution.map((b, i) => { const max = Math.max(1, ...x.result.distribution.map((a) => a.n)); return React.createElement("div", { key: i, className: "ds-bar", title: `${fmt(b.left)}–${fmt(b.right)}: ${b.n} (${fmt(b.percent)}%)` },
                                        React.createElement("div", { style: { height: Math.max(2, 135 * b.n / max) + 'px' } }),
                                        React.createElement("span", null, i === 0 || i === x.result.distribution.length - 1 ? fmt(b.left) : '')); })),
                                    React.createElement("p", { className: "text-note" }, "\u0412\u044B\u0441\u043E\u0442\u0430 \u2014 \u0447\u0438\u0441\u043B\u043E \u043D\u0430\u0431\u043B\u044E\u0434\u0435\u043D\u0438\u0439. \u041D\u0430\u0432\u0435\u0434\u0438\u0442\u0435 \u043A\u0443\u0440\u0441\u043E\u0440 \u0434\u043B\u044F \u0433\u0440\u0430\u043D\u0438\u0446 \u0438 \u043F\u0440\u043E\u0446\u0435\u043D\u0442\u043E\u0432 \u0438\u043D\u0442\u0435\u0440\u0432\u0430\u043B\u0430."),
                                    x.result.qq.length ? React.createElement("div", { className: "ds-qq" },
                                        React.createElement("strong", null, "Q\u2013Q: \u0444\u0430\u043A\u0442\u0438\u0447\u0435\u0441\u043A\u0438\u0435 \u0438 \u0442\u0435\u043E\u0440\u0435\u0442\u0438\u0447\u0435\u0441\u043A\u0438\u0435 \u043A\u0432\u0430\u043D\u0442\u0438\u043B\u0438"),
                                        React.createElement("svg", { viewBox: "0 0 340 190", role: "img", "aria-label": "Q-Q plot \u0434\u043B\u044F \u043E\u0446\u0435\u043D\u043A\u0438 \u043E\u0442\u043A\u043B\u043E\u043D\u0435\u043D\u0438\u0439 \u043E\u0442 \u043D\u043E\u0440\u043C\u0430\u043B\u044C\u043D\u043E\u0433\u043E \u0440\u0430\u0441\u043F\u0440\u0435\u0434\u0435\u043B\u0435\u043D\u0438\u044F" },
                                            React.createElement("line", { x1: "38", x2: "318", y1: "160", y2: "160", stroke: "#aac7c2" }),
                                            React.createElement("line", { x1: "38", x2: "38", y1: "14", y2: "160", stroke: "#aac7c2" }),
                                            x.result.qq.map((pt, i) => { const qq = x.result.qq; const lo = qq[0].observed, hi = qq[qq.length - 1].observed; const xmax = qq[qq.length - 1].theoretical, xmin = qq[0].theoretical; return React.createElement("circle", { key: i, cx: 38 + 280 * (pt.theoretical - xmin) / (xmax - xmin), cy: 160 - 146 * (pt.observed - lo) / (hi - lo || 1), r: "3", fill: "#168a7f", opacity: ".72" }); })),
                                        React.createElement("small", null, "\u041B\u0438\u043D\u0435\u0439\u043D\u043E\u0435 \u0440\u0430\u0441\u043F\u043E\u043B\u043E\u0436\u0435\u043D\u0438\u0435 \u0442\u043E\u0447\u0435\u043A \u0441\u043E\u0432\u043C\u0435\u0441\u0442\u0438\u043C\u043E \u0441 \u043D\u043E\u0440\u043C\u0430\u043B\u044C\u043D\u043E\u0439 \u0444\u043E\u0440\u043C\u043E\u0439, \u043D\u043E \u0441\u0430\u043C\u043E \u043F\u043E \u0441\u0435\u0431\u0435 \u043D\u0438\u0447\u0435\u0433\u043E \u043D\u0435 \u0434\u043E\u043A\u0430\u0437\u044B\u0432\u0430\u0435\u0442.")) : null) : React.createElement(DescriptiveShape, { result: x.result, kind: s.plotKind })),
                                React.createElement("div", null,
                                    React.createElement("strong", null, "\u041D\u043E\u0440\u043C\u0430\u043B\u044C\u043D\u043E\u0441\u0442\u044C \u0438 \u043F\u0430\u0440\u0430\u043C\u0435\u0442\u0440\u044B"),
                                    React.createElement("div", { className: "ds-figures" }, ['mean', 'median', 'sd', 'q1', 'q3', 'iqr', 'skewness', 'kurtosis', 'cv'].map(k => React.createElement("div", { key: k },
                                        React.createElement("small", null, DS_METRICS[k]),
                                        React.createElement("strong", null, fmt(x.result.metrics[k]))))),
                                    x.result.normality ? React.createElement("div", { className: "ds-normality" },
                                        React.createElement("strong", null, x.result.normality.method || 'Проверка нормальности недоступна'),
                                        React.createElement("span", null,
                                            "\u0421\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u043A\u0430: ",
                                            fmt(x.result.normality.statistic),
                                            " \u00B7 p: ",
                                            pFmt(x.result.normality.p_value)),
                                        React.createElement("p", null, x.result.normality.conclusion)) : null))) : React.createElement("div", { className: "ds-frequency" },
                            React.createElement("h3", null, "\u0422\u0430\u0431\u043B\u0438\u0446\u0430 \u0447\u0430\u0441\u0442\u043E\u0442"),
                            React.createElement("div", { className: "ds-category-bars" }, x.result.frequencies.slice(0, 12).map((v, i) => { const mx = Math.max(1, ...x.result.frequencies.map((a) => a.n)); return React.createElement("div", { key: i },
                                React.createElement("span", { title: v.category }, v.category),
                                React.createElement("div", null,
                                    React.createElement("div", { style: { width: 100 * v.n / mx + '%' } })),
                                React.createElement("strong", null,
                                    v.n,
                                    " \u00B7 ",
                                    fmt(v.valid_percent),
                                    "%")); })),
                            React.createElement("div", { className: "data-scroll" },
                                React.createElement("table", { className: "data-table striped" },
                                    React.createElement("thead", null,
                                        React.createElement("tr", null,
                                            React.createElement("th", null, "\u041A\u0430\u0442\u0435\u0433\u043E\u0440\u0438\u044F"),
                                            React.createElement("th", null, "\u0427\u0430\u0441\u0442\u043E\u0442\u0430"),
                                            React.createElement("th", null, "% \u043E\u0442 \u0432\u0441\u0435\u0445"),
                                            React.createElement("th", null, "Valid %"),
                                            React.createElement("th", null, "\u041D\u0430\u043A\u043E\u043F\u043B. %"))),
                                    React.createElement("tbody", null, x.result.frequencies.map((v, i) => React.createElement("tr", { key: i },
                                        React.createElement("td", null, v.category),
                                        React.createElement("td", null, v.n),
                                        React.createElement("td", null, fmt(v.percent)),
                                        React.createElement("td", null, fmt(v.valid_percent)),
                                        React.createElement("td", null, fmt(v.cumulative_percent)))))))),
                        x.result.warnings.map((w, i) => React.createElement("p", { className: "research-warning", key: i }, w))))) : null,
                activeTab === 'groups' ? React.createElement("section", { className: "panel" }, r.groups.length ? React.createElement("div", null,
                    React.createElement("p", { className: "text-note" }, "\u041E\u043F\u0438\u0441\u0430\u0442\u0435\u043B\u044C\u043D\u044B\u0435 \u0445\u0430\u0440\u0430\u043A\u0442\u0435\u0440\u0438\u0441\u0442\u0438\u043A\u0438 \u043F\u0440\u0435\u0434\u0441\u0442\u0430\u0432\u043B\u0435\u043D\u044B \u043E\u0442\u0434\u0435\u043B\u044C\u043D\u043E \u0434\u043B\u044F \u043A\u0430\u0436\u0434\u043E\u0439 \u0433\u0440\u0443\u043F\u043F\u044B. \u0421\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u0447\u0435\u0441\u043A\u0430\u044F \u0437\u043D\u0430\u0447\u0438\u043C\u043E\u0441\u0442\u044C \u0440\u0430\u0437\u043B\u0438\u0447\u0438\u0439 \u0437\u0434\u0435\u0441\u044C \u043D\u0435 \u043E\u0446\u0435\u043D\u0438\u0432\u0430\u0435\u0442\u0441\u044F."),
                    r.variables.some((v) => v.kind === 'numeric') ? React.createElement("div", { className: "ds-group-charts" },
                        React.createElement("h3", null, "Boxplot \u043F\u043E \u0433\u0440\u0443\u043F\u043F\u0430\u043C"),
                        React.createElement("p", { className: "text-note" }, "\u0421\u043E\u043F\u043E\u0441\u0442\u0430\u0432\u043B\u0435\u043D\u0438\u0435 \u0440\u0430\u0441\u043F\u0440\u0435\u0434\u0435\u043B\u0435\u043D\u0438\u0439, \u0431\u0435\u0437 \u043F\u0440\u043E\u0432\u0435\u0440\u043A\u0438 \u0437\u043D\u0430\u0447\u0438\u043C\u043E\u0441\u0442\u0438 \u0440\u0430\u0437\u043B\u0438\u0447\u0438\u0439."),
                        field('Выбрать показатель для сравнения', React.createElement("select", { "aria-label": "\u041F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C \u0434\u043B\u044F \u0433\u0440\u0443\u043F\u043F\u043E\u0432\u043E\u0433\u043E boxplot", value: s.groupFocus || ((_b = r.variables.find((v) => v.kind === 'numeric')) === null || _b === void 0 ? void 0 : _b.column), onChange: (e) => this.setState({ groupFocus: e.target.value }) }, r.variables.filter((v) => v.kind === 'numeric').map((v) => React.createElement("option", { key: v.column, value: v.column }, v.label)))),
                        React.createElement(DescriptiveGroupBoxes, { groups: r.groups, column: s.groupFocus || ((_c = r.variables.find((v) => v.kind === 'numeric')) === null || _c === void 0 ? void 0 : _c.column) })) : null,
                    React.createElement("div", { className: "data-scroll" },
                        React.createElement("table", { className: "data-table striped" },
                            React.createElement("thead", null,
                                React.createElement("tr", null,
                                    React.createElement("th", null, "\u0413\u0440\u0443\u043F\u043F\u0430"),
                                    React.createElement("th", null, "\u041F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C"),
                                    React.createElement("th", null, "n"),
                                    React.createElement("th", null, "\u041F\u0440\u043E\u043F\u0443\u0441\u043A\u0438"),
                                    React.createElement("th", null, "\u0421\u0440\u0435\u0434\u043D\u0435\u0435"),
                                    React.createElement("th", null, "SD"),
                                    React.createElement("th", null, "\u041C\u0435\u0434\u0438\u0430\u043D\u0430"),
                                    React.createElement("th", null, "Q1"),
                                    React.createElement("th", null, "Q3"))),
                            React.createElement("tbody", null, r.groups.map((g) => g.variables.map((v) => React.createElement("tr", { key: g.group + '|' + v.column },
                                React.createElement("td", null, g.group),
                                React.createElement("td", null, v.column),
                                React.createElement("td", null, v.n),
                                React.createElement("td", null, v.missing),
                                ['mean', 'sd', 'median', 'q1', 'q3'].map(k => React.createElement("td", { key: k }, fmt(v.kind === 'numeric' ? v.metrics[k] : null))))))))),
                    r.groups.some((g) => g.variables.some((v) => v.kind === 'categorical')) ? React.createElement("div", { className: "ds-group-categories" },
                        React.createElement("h3", null, "\u0427\u0430\u0441\u0442\u043E\u0442\u044B \u043A\u0430\u0442\u0435\u0433\u043E\u0440\u0438\u0439 \u043F\u043E \u0433\u0440\u0443\u043F\u043F\u0430\u043C"),
                        React.createElement("div", { className: "data-scroll" },
                            React.createElement("table", { className: "data-table striped" },
                                React.createElement("thead", null,
                                    React.createElement("tr", null,
                                        React.createElement("th", null, "\u0413\u0440\u0443\u043F\u043F\u0430"),
                                        React.createElement("th", null, "\u041F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C"),
                                        React.createElement("th", null, "\u041A\u0430\u0442\u0435\u0433\u043E\u0440\u0438\u044F"),
                                        React.createElement("th", null, "n"),
                                        React.createElement("th", null, "Valid %"))),
                                React.createElement("tbody", null, r.groups.flatMap((g) => g.variables.filter((v) => v.kind === 'categorical').flatMap((v) => v.frequencies.map((f) => ({ group: g.group, column: v.column, ...f })))).slice(0, 1200).map((v, i) => React.createElement("tr", { key: i },
                                    React.createElement("td", null, v.group),
                                    React.createElement("td", null, v.column),
                                    React.createElement("td", null, v.category),
                                    React.createElement("td", null, v.n),
                                    React.createElement("td", null, fmt(v.valid_percent))))))),
                        React.createElement("p", { className: "text-note" }, "\u0414\u043B\u044F \u0443\u0434\u043E\u0431\u0441\u0442\u0432\u0430 \u043F\u043E\u043A\u0430\u0437\u0430\u043D\u044B \u043F\u0435\u0440\u0432\u044B\u0435 1200 \u0441\u0442\u0440\u043E\u043A \u0433\u0440\u0443\u043F\u043F\u043E\u0432\u044B\u0445 \u0447\u0430\u0441\u0442\u043E\u0442. \u041F\u0440\u043E\u0446\u0435\u043D\u0442\u044B \u0440\u0430\u0441\u0441\u0447\u0438\u0442\u044B\u0432\u0430\u044E\u0442\u0441\u044F \u0441\u0440\u0435\u0434\u0438 \u0437\u0430\u043F\u043E\u043B\u043D\u0435\u043D\u043D\u044B\u0445 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0439 \u0432 \u043A\u0430\u0436\u0434\u043E\u0439 \u0433\u0440\u0443\u043F\u043F\u0435.")) : null) : React.createElement("div", { className: "panel-empty" }, "\u0413\u0440\u0443\u043F\u043F\u0438\u0440\u043E\u0432\u043A\u0430 \u043D\u0435 \u0432\u044B\u0431\u0440\u0430\u043D\u0430. \u0412\u0435\u0440\u043D\u0438\u0442\u0435\u0441\u044C \u043A \u043D\u0430\u0441\u0442\u0440\u043E\u0439\u043A\u0430\u043C \u0438 \u0443\u043A\u0430\u0436\u0438\u0442\u0435, \u043D\u0430\u043F\u0440\u0438\u043C\u0435\u0440, \u0440\u0435\u0433\u0438\u043E\u043D \u0438\u043B\u0438 \u044D\u043A\u0441\u043F\u0435\u0440\u0438\u043C\u0435\u043D\u0442\u0430\u043B\u044C\u043D\u0443\u044E \u0433\u0440\u0443\u043F\u043F\u0443.")) : null,
                activeTab === 'interpretation' ? React.createElement("section", { className: "panel ds-prose" },
                    React.createElement("p", { className: "text-note" }, "\u0422\u0435\u043A\u0441\u0442 \u0441\u0442\u0440\u043E\u0438\u0442\u0441\u044F \u043F\u043E \u0432\u044B\u0447\u0438\u0441\u043B\u0435\u043D\u043D\u044B\u043C \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u044F\u043C \u0431\u0435\u0437 \u0441\u0432\u043E\u0431\u043E\u0434\u043D\u043E\u0439 \u0433\u0435\u043D\u0435\u0440\u0430\u0446\u0438\u0438 \u043F\u0440\u0438\u0447\u0438\u043D\u043D\u044B\u0445 \u0438\u043B\u0438 \u0434\u0438\u0430\u0433\u043D\u043E\u0441\u0442\u0438\u0447\u0435\u0441\u043A\u0438\u0445 \u0443\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043D\u0438\u0439."),
                    r.variables.map((v) => React.createElement("p", { key: v.column }, v.interpretation)),
                    React.createElement("div", { className: "note-strip" },
                        React.createElement(I, { n: "alert" }),
                        " ",
                        r.notice)) : null,
                !compact ? React.createElement("section", { className: "panel ds-preset" },
                    React.createElement("h3", null, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u0432\u044B\u0431\u0440\u0430\u043D\u043D\u0443\u044E \u0433\u0440\u0443\u043F\u043F\u0443 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0435\u0439"),
                    React.createElement("p", { className: "text-note" }, "\u041C\u043E\u0436\u043D\u043E \u043F\u043E\u0432\u0442\u043E\u0440\u043D\u043E \u0438\u0441\u043F\u043E\u043B\u044C\u0437\u043E\u0432\u0430\u0442\u044C \u044D\u0442\u043E\u0442 \u043D\u0430\u0431\u043E\u0440 \u0438 \u043D\u0430\u0441\u0442\u0440\u043E\u0439\u043A\u0438 \u043D\u0430 \u0441\u043B\u0435\u0434\u0443\u044E\u0449\u0438\u0445 \u0432\u0435\u0440\u0441\u0438\u044F\u0445 \u0434\u0430\u043D\u043D\u043E\u0439 \u0442\u0430\u0431\u043B\u0438\u0446\u044B."),
                    React.createElement("div", { className: "ds-save-row" },
                        React.createElement("input", { "aria-label": "\u041D\u0430\u0437\u0432\u0430\u043D\u0438\u0435 \u043D\u0430\u0431\u043E\u0440\u0430 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0435\u0439", placeholder: "\u041D\u0430\u043F\u0440\u0438\u043C\u0435\u0440: \u041E\u0441\u043D\u043E\u0432\u043D\u044B\u0435 \u0445\u0430\u0440\u0430\u043A\u0442\u0435\u0440\u0438\u0441\u0442\u0438\u043A\u0438", value: s.presetName, onChange: (e) => this.setState({ presetName: e.target.value }) }),
                        React.createElement("button", { className: "btn secondary", disabled: s.busy, onClick: () => this.savePreset() }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u043D\u0430\u0431\u043E\u0440"))) : null) : null);
    }
}
class ScreenContents extends React.Component {
    render() { return this.props.renderContent(); }
}
class ScreenGuard extends React.Component {
    constructor(props) { super(props); this.state = { failed: false, message: '', attempt: 0 }; }
    componentDidCatch(error, info) {
        // Do not include source dataset values or stack traces in the user-facing panel.
        console.error('[Stat_obr] Render error in section', error, info);
        this.setState({ failed: true, message: (error === null || error === void 0 ? void 0 : error.name) === 'TypeError' ? 'Ошибка обработки данных интерфейсом.' :
                'Ошибка отображения раздела.', attempt: this.state.attempt });
    }
    render() {
        if (this.state.failed)
            return React.createElement("div", { className: "ui-crash-panel", role: "alert", "data-testid": "ui-screen-recovery" },
                React.createElement("div", { className: "ui-crash-sign" }, "!"),
                React.createElement("div", { className: "ui-crash-copy" },
                    React.createElement("h2", null, "\u041D\u0435 \u0443\u0434\u0430\u043B\u043E\u0441\u044C \u043E\u0442\u043E\u0431\u0440\u0430\u0437\u0438\u0442\u044C \u044D\u0442\u043E\u0442 \u0440\u0430\u0437\u0434\u0435\u043B"),
                    React.createElement("p", null, "\u0412 \u0438\u043D\u0442\u0435\u0440\u0444\u0435\u0439\u0441\u0435 \u043F\u0440\u043E\u0438\u0437\u043E\u0448\u043B\u0430 \u043E\u0448\u0438\u0431\u043A\u0430. \u041F\u0440\u043E\u0435\u043A\u0442 \u0438 \u0441\u043E\u0445\u0440\u0430\u043D\u0451\u043D\u043D\u044B\u0435 \u0432\u0435\u0440\u0441\u0438\u0438 \u0442\u0430\u0431\u043B\u0438\u0446 \u043D\u0435 \u0443\u0434\u0430\u043B\u0435\u043D\u044B. \u041C\u043E\u0436\u043D\u043E \u043F\u043E\u0432\u0442\u043E\u0440\u0438\u0442\u044C \u043E\u0442\u043A\u0440\u044B\u0442\u0438\u0435 \u0440\u0430\u0437\u0434\u0435\u043B\u0430 \u0438\u043B\u0438 \u0432\u0435\u0440\u043D\u0443\u0442\u044C\u0441\u044F \u043A \u043E\u0431\u0437\u043E\u0440\u0443."),
                    React.createElement("small", null,
                        this.state.message,
                        " \u0415\u0441\u043B\u0438 \u043F\u0440\u043E\u0431\u043B\u0435\u043C\u0430 \u043F\u043E\u0432\u0442\u043E\u0440\u044F\u0435\u0442\u0441\u044F, \u0441\u043E\u043E\u0431\u0449\u0438\u0442\u0435 \u043D\u0430\u0437\u0432\u0430\u043D\u0438\u0435 \u0440\u0430\u0437\u0434\u0435\u043B\u0430 \u0438 \u0434\u0435\u0439\u0441\u0442\u0432\u0438\u0435 \u043F\u0435\u0440\u0435\u0434 \u043E\u0448\u0438\u0431\u043A\u043E\u0439."),
                    React.createElement("div", { className: "ui-crash-buttons" },
                        React.createElement("button", { className: "btn primary", onClick: () => this.setState(s => ({ failed: false, message: '', attempt: s.attempt + 1 })) }, "\u041F\u043E\u0432\u0442\u043E\u0440\u0438\u0442\u044C \u043E\u0442\u043A\u0440\u044B\u0442\u0438\u0435"),
                        React.createElement("button", { className: "btn secondary", onClick: () => this.props.onBack() }, "\u0412\u0435\u0440\u043D\u0443\u0442\u044C\u0441\u044F \u043A \u043E\u0431\u0437\u043E\u0440\u0443"))));
        return React.createElement(ScreenContents, { key: this.state.attempt, renderContent: this.props.renderContent });
    }
}
class RootGuard extends React.Component {
    constructor(props) { super(props); this.state = { failed: false }; }
    componentDidCatch(error, info) { console.error('[Stat_obr] Application error', error, info); this.setState({ failed: true }); }
    render() {
        if (this.state.failed)
            return React.createElement("div", { className: "ui-crash-root" },
                React.createElement("div", { className: "ui-crash-panel", role: "alert", "data-testid": "ui-root-recovery" },
                    React.createElement("div", { className: "ui-crash-sign" }, "!"),
                    React.createElement("div", { className: "ui-crash-copy" },
                        React.createElement("h2", null, "Stat_obr \u0441\u0442\u043E\u043B\u043A\u043D\u0443\u043B\u0430\u0441\u044C \u0441 \u043E\u0448\u0438\u0431\u043A\u043E\u0439 \u0438\u043D\u0442\u0435\u0440\u0444\u0435\u0439\u0441\u0430"),
                        React.createElement("p", null, "\u0412\u043C\u0435\u0441\u0442\u043E \u043F\u0443\u0441\u0442\u043E\u0433\u043E \u043E\u043A\u043D\u0430 \u043E\u0442\u043E\u0431\u0440\u0430\u0436\u0430\u0435\u0442\u0441\u044F \u0431\u0435\u0437\u043E\u043F\u0430\u0441\u043D\u0430\u044F \u0441\u0442\u0440\u0430\u043D\u0438\u0446\u0430 \u0432\u043E\u0441\u0441\u0442\u0430\u043D\u043E\u0432\u043B\u0435\u043D\u0438\u044F. \u0423\u0436\u0435 \u0441\u043E\u0445\u0440\u0430\u043D\u0451\u043D\u043D\u044B\u0435 \u043F\u0440\u043E\u0435\u043A\u0442\u044B \u0438 \u0432\u0435\u0440\u0441\u0438\u0438 \u0434\u0430\u043D\u043D\u044B\u0445 \u043E\u0441\u0442\u0430\u044E\u0442\u0441\u044F \u043D\u0430 \u0434\u0438\u0441\u043A\u0435."),
                        React.createElement("p", null, "\u041E\u0431\u043D\u043E\u0432\u0438\u0442\u0435 \u0441\u0442\u0440\u0430\u043D\u0438\u0446\u0443. \u0415\u0441\u043B\u0438 \u043E\u0448\u0438\u0431\u043A\u0430 \u043F\u043E\u0432\u0442\u043E\u0440\u044F\u0435\u0442\u0441\u044F, \u0441\u043E\u043E\u0431\u0449\u0438\u0442\u0435, \u043F\u043E\u0441\u043B\u0435 \u043A\u0430\u043A\u043E\u0439 \u043A\u043D\u043E\u043F\u043A\u0438 \u043E\u043D\u0430 \u043F\u043E\u044F\u0432\u0438\u043B\u0430\u0441\u044C."),
                        React.createElement("div", { className: "ui-crash-buttons" },
                            React.createElement("button", { className: "btn primary", onClick: () => window.location.reload() }, "\u041F\u0435\u0440\u0435\u0437\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u044C \u0438\u043D\u0442\u0435\u0440\u0444\u0435\u0439\u0441")))));
        return this.props.children;
    }
}
async function sendImport(url, file, options) {
    const params = new URLSearchParams({ separator: options.separator, decimal: options.decimal, sheet: options.sheet,
        text_columns: JSON.stringify(options.text_columns), missing: JSON.stringify(options.missing) });
    const form = new FormData();
    form.append('file', file);
    const id = transferStart(file.name, url.includes('/preview') ? 'preview' : 'import', file.size);
    return new Promise((resolve, reject) => { const xhr = new XMLHttpRequest(); const started = performance.now(); xhr.open('POST', url + '?' + params); if (cloudBinding)
        xhr.setRequestHeader('X-Statobr-Page', cloudBinding); xhr.upload.onprogress = e => transferChange(id, { received: e.loaded, total: e.lengthComputable ? e.total : null, rate: Math.round(e.loaded / Math.max(.001, (performance.now() - started) / 1000)) }); xhr.upload.onload = () => transferChange(id, { phase: 'processing', detail: 'Файл передан серверу. Обработка…' }); const fail = (message) => { transferChange(id, { phase: 'failed', detail: message }); reject(new Error(message)); }; xhr.onerror = () => fail('Ошибка соединения'); xhr.onabort = () => fail('Передача прервана'); xhr.onload = () => { try {
        const result = JSON.parse(xhr.responseText);
        if (xhr.status < 200 || xhr.status >= 300) {
            fail(String(result.detail || 'Не удалось прочитать файл.'));
            return;
        }
        transferChange(id, { phase: 'success', detail: url.includes('/preview') ? 'Предпросмотр готов; импорт ещё не подтверждён.' : 'Импорт завершён.' });
        resolve(result);
    }
    catch (e) {
        fail(String(e));
    } }; xhr.send(form); });
}
class ImportDialog extends React.Component {
    constructor(props) {
        super(props);
        this.revision = 0;
        this.state = { options: { separator: 'auto', decimal: 'auto', sheet: '', text_columns: [], missing: [] }, name: props.file.name.replace(/\.[^.]+$/, ''), preview: null, error: '', loading: true, saving: false, missingDraft: '' };
    }
    componentDidMount() { this.refresh({}); }
    componentWillUnmount() { ++this.revision; }
    async refresh(change) {
        const revision = ++this.revision, options = { ...this.state.options, ...change };
        this.setState({ options, loading: true, preview: null, error: '' });
        try {
            const preview = await sendImport('/api/import/preview', this.props.file, options);
            if (revision === this.revision)
                this.setState({ preview, loading: false, sheets: preview.sheets });
        }
        catch (e) {
            if (revision === this.revision)
                this.setState({ loading: false, error: e.message });
        }
    }
    async confirm() {
        if (this.state.saving || !this.state.preview)
            return;
        this.setState({ saving: true, error: '' });
        try {
            await this.props.onImport(this.state.options, this.state.name.trim());
        }
        catch (e) {
            this.setState({ saving: false, error: e.message });
        }
    }
    render() {
        var _a;
        const s = this.state, p = s.preview, o = s.options, isCsv = /\.csv$/i.test(this.props.file.name);
        return React.createElement("div", { className: "modal-backdrop" },
            React.createElement("section", { className: "modal import-dialog", role: "dialog", "aria-modal": "true", "aria-label": "\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u0442\u0430\u0431\u043B\u0438\u0446\u0443" },
                React.createElement("h2", null, "\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u0442\u0430\u0431\u043B\u0438\u0446\u0443"),
                React.createElement("p", null, this.props.file.name),
                cloudBinding ? React.createElement("p", { className: "note-strip" }, "\u0424\u0430\u0439\u043B \u043F\u0435\u0440\u0435\u0434\u0430\u0451\u0442\u0441\u044F \u043D\u0430 \u0441\u0435\u0440\u0432\u0435\u0440 \u0443\u0436\u0435 \u0434\u043B\u044F \u043F\u0440\u0435\u0434\u043F\u0440\u043E\u0441\u043C\u043E\u0442\u0440\u0430. \u0422\u043E\u043B\u044C\u043A\u043E \u0441\u0438\u043D\u0442\u0435\u0442\u0438\u0447\u0435\u0441\u043A\u0438\u0435 \u0434\u0430\u043D\u043D\u044B\u0435.") : null,
                React.createElement("fieldset", { disabled: s.saving },
                    this.props.first ? field('Название проекта', React.createElement("input", { value: s.name, onChange: (e) => this.setState({ name: e.target.value }) })) : null,
                    React.createElement("div", { className: "import-options" },
                        isCsv ? field('Разделитель CSV', React.createElement("select", { value: o.separator, onChange: (e) => this.refresh({ separator: e.target.value }) }, [['auto', 'Автоматически'], [';', 'Точка с запятой'], [',', 'Запятая'], ['\t', 'Табуляция'], ['|', 'Вертикальная черта']].map(([v, t]) => React.createElement("option", { key: v, value: v }, t)))) : null,
                        isCsv ? field('Десятичный знак', React.createElement("select", { value: o.decimal, onChange: (e) => this.refresh({ decimal: e.target.value }) },
                            React.createElement("option", { value: "auto" }, "\u0410\u0432\u0442\u043E\u043C\u0430\u0442\u0438\u0447\u0435\u0441\u043A\u0438"),
                            React.createElement("option", { value: "," }, "\u0417\u0430\u043F\u044F\u0442\u0430\u044F"),
                            React.createElement("option", { value: "." }, "\u0422\u043E\u0447\u043A\u0430"))) : null,
                        ((_a = s.sheets) === null || _a === void 0 ? void 0 : _a.length) ? field('Лист Excel', React.createElement("select", { value: o.sheet || s.sheets[0], onChange: (e) => this.refresh({ sheet: e.target.value, text_columns: [] }) }, s.sheets.map((v) => React.createElement("option", { key: v }, v)))) : null),
                    React.createElement("details", null,
                        React.createElement("summary", null, "\u0422\u0435\u043A\u0441\u0442\u043E\u0432\u044B\u0435 \u043A\u043E\u0434\u044B \u0438 \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u0438"),
                        React.createElement("p", null, "\u041F\u0443\u0441\u0442\u044B\u0435 \u044F\u0447\u0435\u0439\u043A\u0438 \u0441\u0447\u0438\u0442\u0430\u044E\u0442\u0441\u044F \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u0430\u043C\u0438. \u041E\u0431\u043E\u0437\u043D\u0430\u0447\u0435\u043D\u0438\u044F NA \u0438 NULL \u043F\u043E \u0443\u043C\u043E\u043B\u0447\u0430\u043D\u0438\u044E \u0441\u043E\u0445\u0440\u0430\u043D\u044F\u044E\u0442\u0441\u044F."),
                        field('Дополнительные обозначения пропусков через точку с запятой', React.createElement("input", { value: s.missingDraft, onChange: (e) => { const v = e.target.value; this.setState({ missingDraft: v }); this.refresh({ missing: v.split(';').map((x) => x.trim()).filter(Boolean) }); } })),
                        p ? React.createElement("div", null,
                            "\u0421\u043E\u0445\u0440\u0430\u043D\u044F\u0442\u044C \u043A\u0430\u043A \u0442\u0435\u043A\u0441\u0442",
                            React.createElement("div", { className: "import-options" }, p.columns.map((c) => React.createElement("label", { key: c },
                                React.createElement("input", { type: "checkbox", checked: o.text_columns.includes(c), onChange: (e) => this.refresh({ text_columns: e.target.checked ? [...o.text_columns, c] : o.text_columns.filter((v) => v !== c) }) }),
                                " ",
                                c)))) : null),
                    p && !p.total ? React.createElement("p", null, "\u041D\u0430 \u044D\u0442\u043E\u043C \u043B\u0438\u0441\u0442\u0435 \u043D\u0435\u0442 \u0441\u0442\u0440\u043E\u043A \u0434\u0430\u043D\u043D\u044B\u0445. \u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u0434\u0440\u0443\u0433\u043E\u0439 \u043B\u0438\u0441\u0442.") : null,
                    s.error ? React.createElement("p", { role: "alert", className: "stat-issue critical" }, s.error) : null,
                    s.loading ? React.createElement("p", { role: "status" }, "\u0427\u0438\u0442\u0430\u0435\u043C \u0442\u0430\u0431\u043B\u0438\u0446\u0443\u2026") : null,
                    p ? React.createElement("div", null,
                        React.createElement("p", null,
                            "\u0412\u0441\u0435\u0433\u043E \u0441\u0442\u0440\u043E\u043A: ",
                            p.total,
                            ". \u041F\u0440\u0435\u0434\u043F\u0440\u043E\u0441\u043C\u043E\u0442\u0440: ",
                            p.rows.length,
                            "."),
                        React.createElement("div", { className: "data-scroll" },
                            React.createElement("table", { className: "data-table" },
                                React.createElement("thead", null,
                                    React.createElement("tr", null, p.columns.map((c) => React.createElement("th", { key: c },
                                        c,
                                        React.createElement("small", null,
                                            /int|float/i.test(p.dtypes[c]) ? 'Число' : /date/i.test(p.dtypes[c]) ? 'Дата' : 'Текст / категория',
                                            " \u00B7 \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u043E\u0432 ",
                                            p.missing[c]))))),
                                React.createElement("tbody", null, p.rows.map((r, i) => React.createElement("tr", { key: i }, p.columns.map((c) => React.createElement("td", { key: c }, r[c] == null ? '—' : String(r[c]))))))))) : null,
                    React.createElement("div", { className: "form-actions" },
                        React.createElement("button", { className: "btn primary", disabled: !(p === null || p === void 0 ? void 0 : p.total) || (this.props.first && !s.name.trim()), onClick: () => this.confirm() }, "\u041F\u043E\u0434\u0442\u0432\u0435\u0440\u0434\u0438\u0442\u044C \u0438\u043C\u043F\u043E\u0440\u0442"),
                        React.createElement("button", { className: "btn secondary", onClick: this.props.onClose }, "\u041E\u0442\u043C\u0435\u043D\u0430")))));
    }
}
function transferDetailedDefault() { try {
    return uiLocalStorage.getItem('statobr-transfer-detail') !== 'compact';
}
catch {
    return true;
} }
const updateStages = [['resolve', 'Проверка релиза'], ['download', 'Скачивание'], ['verify', 'Контроль SHA-256'], ['extract', 'Подготовка файлов'], ['backup', 'Резервная копия'], ['dependencies', 'Зависимости'], ['preflight', 'Проверка сборки'], ['activate', 'Переключение']];
function PathLine({ label, value }) { return value ? React.createElement("div", { className: "transfer-path" },
    React.createElement("span", null, label),
    React.createElement("code", null, String(value)),
    React.createElement("button", { className: "btn secondary", onClick: () => { var _a; return (_a = navigator.clipboard) === null || _a === void 0 ? void 0 : _a.writeText(String(value)).catch(() => { }); }, title: "\u041A\u043E\u043F\u0438\u0440\u043E\u0432\u0430\u0442\u044C \u043F\u0443\u0442\u044C" }, "\u041A\u043E\u043F\u0438\u0440\u043E\u0432\u0430\u0442\u044C")) : null; }
function transferPercent(received, total) { return typeof total === 'number' && total > 0 ? ' · ' + Math.min(100, Math.floor((Number(received) || 0) / total * 100)) + '%' : ''; }
function TransferBar({ received, total, active }) { const known = typeof total === 'number' && total > 0; const percent = known ? Math.min(100, Math.round(received / total * 100)) : 0; return React.createElement("div", { className: 'transfer-progress ' + (!known && active ? 'indeterminate' : ''), role: "progressbar", "aria-label": "\u041F\u0435\u0440\u0435\u0434\u0430\u0447\u0430 \u0444\u0430\u0439\u043B\u0430", "aria-valuenow": known ? percent : undefined, "aria-valuemin": 0, "aria-valuemax": 100 },
    React.createElement("div", { style: { width: known ? percent + '%' : active ? '35%' : '0%' } })); }
function UpdateReceipt({ item, detailed = true }) { var _a, _b, _c, _d, _e, _f; if (!item)
    return null; const counts = (_a = item.changes) === null || _a === void 0 ? void 0 : _a.counts; const stage = updateStages.findIndex(v => v[0] === item.stage); const finished = item.phase === 'success'; const active = item.phase === 'updating'; return React.createElement("div", { className: "transfer-receipt" },
    React.createElement("div", { className: "transfer-receipt-head" },
        React.createElement("div", null,
            React.createElement("strong", null,
                ((_b = item.from) === null || _b === void 0 ? void 0 : _b.tag) || 'Обновление',
                " \u2192 ",
                ((_c = item.installed) === null || _c === void 0 ? void 0 : _c.tag) || item.target || '—'),
            React.createElement("small", null, item.message)),
        chip(finished ? 'Установлено' : item.phase === 'failed' ? 'Ошибка' : active ? 'Выполняется' : item.phase || '—', finished ? 'good' : item.phase === 'failed' ? 'bad' : 'neutral')),
    active ? React.createElement("div", { className: "transfer-stages" }, updateStages.map((v, i) => React.createElement("div", { key: v[0], className: i === stage ? 'active' : i < stage ? 'done' : '' },
        React.createElement("span", null, i < stage ? '✓' : String(i + 1)),
        v[1]))) : null,
    Object.entries(item.transfers || {}).map(([name, x]) => React.createElement("div", { key: name, className: "transfer-file" },
        React.createElement("div", null,
            React.createElement("strong", null, name),
            React.createElement("span", null,
                transferBytes(x.received),
                " / ",
                transferBytes(x.total),
                transferPercent(x.received, x.total),
                x.bytes_per_second ? ' · ' + transferBytes(x.bytes_per_second) + '/с' : '')),
        React.createElement(TransferBar, { received: x.received, total: x.total, active: active && item.asset === name && item.stage === 'download' }))),
    item.mode || item.elapsed_seconds !== undefined ? React.createElement("p", { className: "text-note" },
        item.mode === 'delta' ? 'Дифференциальный пакет' : item.mode === 'full' ? 'Полный архив' : item.mode === 'rollback' ? 'Откат' : 'Операция',
        " \u00B7 ",
        Math.round(item.elapsed_seconds || 0),
        " \u0441",
        item.started_at ? ' · ' + new Date(item.started_at * 1000).toLocaleString('ru-RU') : '') : null,
    item.fallback_reason ? React.createElement("p", { className: "text-note" },
        "\u041F\u0440\u0438\u0447\u0438\u043D\u0430 \u0437\u0430\u0433\u0440\u0443\u0437\u043A\u0438 \u043F\u043E\u043B\u043D\u043E\u0433\u043E \u0430\u0440\u0445\u0438\u0432\u0430: ",
        item.fallback_reason) : null,
    counts ? React.createElement("div", { className: "transfer-counts" }, [['added', 'Добавлено'], ['modified', 'Изменено'], ['removed', 'Удалено из новой сборки'], ['unchanged', 'Без изменений']].map(([k, label]) => React.createElement("div", { key: k },
        React.createElement("b", null, counts[k]),
        React.createElement("small", null, label)))) : null,
    detailed ? React.createElement("div", { style: { display: 'contents' } },
        React.createElement(PathLine, { label: "\u041F\u0440\u0435\u0434\u044B\u0434\u0443\u0449\u0430\u044F \u0441\u0431\u043E\u0440\u043A\u0430", value: item.source_path }),
        React.createElement(PathLine, { label: "\u041F\u0443\u0442\u044C \u0441\u0431\u043E\u0440\u043A\u0438", value: item.active_path }),
        React.createElement(PathLine, { label: "\u0420\u0435\u0437\u0435\u0440\u0432\u043D\u0430\u044F \u043A\u043E\u043F\u0438\u044F", value: item.backup_path }),
        React.createElement(PathLine, { label: "\u0418\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u044F \u0446\u0435\u043B\u0435\u0432\u043E\u0439 \u0441\u0431\u043E\u0440\u043A\u0438", value: item.data_path }),
        item.notes ? React.createElement("details", null,
            React.createElement("summary", null, "\u041E\u043F\u0438\u0441\u0430\u043D\u0438\u0435 \u0440\u0435\u043B\u0438\u0437\u0430"),
            React.createElement("pre", { className: "transfer-notes" }, item.notes)) : null,
        ((_e = (_d = item.changes) === null || _d === void 0 ? void 0 : _d.files) === null || _e === void 0 ? void 0 : _e.length) ? React.createElement("details", null,
            React.createElement("summary", null,
                "\u0418\u0437\u043C\u0435\u043D\u0451\u043D\u043D\u044B\u0435 \u0444\u0430\u0439\u043B\u044B (",
                item.changes.files.length,
                ")"),
            React.createElement("div", { className: "transfer-file-list" }, item.changes.files.map((v) => React.createElement("div", { key: v.path },
                React.createElement("span", { className: 'transfer-kind ' + v.kind }, { added: '+', modified: '~', removed: '−' }[v.kind]),
                React.createElement("code", { title: (v.before_sha256 || '—') + ' → ' + (v.after_sha256 || '—') }, v.path),
                React.createElement("small", null,
                    transferBytes(v.before_bytes),
                    " \u2192 ",
                    transferBytes(v.after_bytes)))))) : null,
        React.createElement("button", { className: "btn secondary", onClick: () => handoffFile(new Blob([JSON.stringify(item, null, 2)], { type: 'application/json' }), 'statobr-update-' + (item.id || 'receipt') + '.json') }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u043A\u0432\u0438\u0442\u0430\u043D\u0446\u0438\u044E JSON"),
        ((_f = item.events) === null || _f === void 0 ? void 0 : _f.length) ? React.createElement("details", null,
            React.createElement("summary", null,
                "\u0416\u0443\u0440\u043D\u0430\u043B \u044D\u0442\u0430\u043F\u043E\u0432 (",
                item.events.length,
                ")"),
            item.events.map((v, i) => React.createElement("p", { className: "transfer-event", key: i },
                new Date(v.at * 1000).toLocaleTimeString('ru-RU'),
                " \u00B7 ",
                v.message))) : null) : null,
    item.release_url ? React.createElement("a", { href: item.release_url, target: "_blank", rel: "noreferrer" }, "\u0421\u0442\u0440\u0430\u043D\u0438\u0446\u0430 \u0440\u0435\u043B\u0438\u0437\u0430 GitHub") : null); }
class UpdatePanel extends React.Component {
    constructor() {
        super(...arguments);
        this.state = { current: '', tag: '', branch: 'main', preview: false, channelsEnabled: false, progressEnabled: false, progressToken: '', enabled: false, hidden: false, busy: false, message: '', channels: [], selected: '', latest: '', available: false, notes: '', sizes: {}, installation: null, receipt: null, receipts: [], transfers: transferEntries, tab: cloudBinding ? 'files' : 'updates', open: false, detailed: transferDetailedDefault() };
        this.transferListener = () => this.setState({ transfers: transferEntries });
    }
    async refreshStatus() { const r = await api('/api/updates/status'); this.setState({ current: r.version, tag: r.tag || 'v' + r.version, branch: r.branch || 'main', preview: r.preview, channelsEnabled: r.channels_enabled, progressEnabled: r.progress_enabled, progressToken: r.progress_token || '', enabled: r.enabled, hidden: r.hidden, installation: r.installation, receipt: r.status, receipts: r.receipts || [] }); return r; }
    componentDidMount() { window.addEventListener('statobr-transfer', this.transferListener); try {
        if (sessionStorage.getItem('statobr-show-update-receipt')) {
            sessionStorage.removeItem('statobr-show-update-receipt');
            this.setState({ open: true });
        }
    }
    catch { } this.refreshStatus().catch(() => { }); }
    componentWillUnmount() { window.removeEventListener('statobr-transfer', this.transferListener); if (this.timer !== undefined)
        window.clearTimeout(this.timer); }
    async check() { this.setState({ busy: true, message: 'Проверка GitHub…' }); try {
        if (this.state.channelsEnabled) {
            const r = await api('/api/updates/channels');
            const selected = r.channels.find((c) => c.branch === this.state.branch) || r.channels[0];
            this.setState({ channels: r.channels, selected: (selected === null || selected === void 0 ? void 0 : selected.tag) || '', message: 'Доступны проверенные сборки.' });
        }
        else {
            const r = await api('/api/updates/check');
            this.setState({ latest: r.latest, available: r.available, notes: r.notes, sizes: r.sizes || {}, message: r.available ? 'Доступна новая версия.' : 'Установлена актуальная версия.' });
        }
    }
    catch (e) {
        this.setState({ message: String(e) });
    }
    finally {
        this.setState({ busy: false });
    } }
    async install() {
        const s = this.state;
        const chosen = s.channels.find((c) => c.tag === s.selected);
        if (!window.confirm(((chosen === null || chosen === void 0 ? void 0 : chosen.preview) ? 'Экспериментальная сборка использует отдельную папку исследований. ' : '') + 'Сохраните правки и закройте другие вкладки. Сервер перезапустится. Продолжить?'))
            return;
        const started = Date.now();
        this.setState({ busy: true, receipt: null, message: 'Запрос на установку отправлен…' });
        try {
            if (s.channelsEnabled)
                await api('/api/updates/switch', 'POST', { tag: s.selected });
            else
                await api('/api/updates/install', 'POST', { version: s.latest });
        }
        catch (e) {
            this.setState({ busy: false, message: String(e) });
            return;
        }
        const poll = async () => { var _a, _b; try {
            const r = await this.refreshStatus();
            if ((r.tag || 'v' + r.version) !== s.tag) {
                try {
                    sessionStorage.setItem('statobr-show-update-receipt', '1');
                }
                catch { }
                window.location.reload();
                return;
            }
            if (Date.now() - started > 5000 && ((_a = r.status) === null || _a === void 0 ? void 0 : _a.phase) === 'failed' && (!r.status.updated_at || r.status.updated_at * 1000 >= started - 1000)) {
                this.setState({ busy: false, message: r.status.message });
                return;
            }
        }
        catch {
            if (s.progressEnabled) {
                try {
                    const response = await fetch('http://127.0.0.1:8766/api/updates/progress?token=' + encodeURIComponent(s.progressToken), { cache: 'no-store' });
                    const r = await response.json();
                    if (response.ok && r.bridge && ((_b = r.status) === null || _b === void 0 ? void 0 : _b.started_at) * 1000 >= started - 1000)
                        this.setState({ receipt: r.status, message: 'Сервер обновляется; журнал доступен.' });
                }
                catch { }
            }
        } if (Date.now() - started > 45 * 60 * 1000) {
            this.setState({ busy: false, message: 'Проверьте журнал запуска сервера.' });
            return;
        } this.timer = window.setTimeout(poll, 1200); };
        this.timer = window.setTimeout(poll, 1000);
    }
    async stop() { if (!window.confirm('Остановить локальный сервер? Сохраните изменения.'))
        return; try {
        await api('/api/updates/switch', 'POST', { action: 'stop' });
        this.setState({ busy: true, message: 'Сервер остановлен. Закройте вкладку.' });
    }
    catch (e) {
        this.setState({ message: String(e) });
    } }
    render() { var _a, _b, _c, _d; const s = this.state; const chosen = s.channels.find((c) => c.tag === s.selected); const sizes = (chosen === null || chosen === void 0 ? void 0 : chosen.sizes) || s.sizes || {}; const active = s.transfers.filter(v => ['running', 'processing'].includes(v.phase)).length; return React.createElement("details", { className: "panel update-panel transfer-center", open: s.open, onToggle: (e) => { if (e.currentTarget.open !== s.open)
            this.setState({ open: e.currentTarget.open }); } },
        React.createElement("summary", null,
            React.createElement(I, { n: "download", size: 20 }),
            React.createElement("span", null,
                cloudBinding ? 'Центр загрузок' : 'Центр загрузок и обновлений',
                cloudBinding ? null : React.createElement("small", { className: "transfer-test-marker" }, "\u00B7 \u041F\u0440\u043E\u0432\u0435\u0440\u043A\u0430 2.10.4")),
            React.createElement("small", null,
                s.current ? 'v' + s.current : 'Локальный сервер',
                " \u00B7 ",
                s.branch),
            active || s.busy ? React.createElement("span", { className: "transfer-active" }, active + (s.busy ? 1 : 0)) : null),
        React.createElement("div", { className: "update-panel-body" },
            React.createElement("div", { className: "transfer-tabs" }, [['updates', 'Обновления'], ['files', 'Загрузки и экспорт'], ['history', 'История установок']].filter(([id]) => !cloudBinding || id === 'files').map(([id, label]) => React.createElement("button", { key: id, className: 'btn ' + (s.tab === id ? 'primary' : 'secondary'), onClick: () => this.setState({ tab: id }) }, label))),
            React.createElement("div", { className: "transfer-mode" },
                React.createElement("span", null, "\u0423\u0440\u043E\u0432\u0435\u043D\u044C \u043F\u043E\u0434\u0440\u043E\u0431\u043D\u043E\u0441\u0442\u0438"),
                React.createElement("button", { className: 'btn ' + (s.detailed ? 'secondary' : 'primary'), onClick: () => { this.setState({ detailed: false }); try {
                        uiLocalStorage.setItem('statobr-transfer-detail', 'compact');
                    }
                    catch { } } }, "\u041A\u0440\u0430\u0442\u043A\u043E"),
                React.createElement("button", { className: 'btn ' + (s.detailed ? 'primary' : 'secondary'), onClick: () => { this.setState({ detailed: true }); try {
                        uiLocalStorage.setItem('statobr-transfer-detail', 'detailed');
                    }
                    catch { } } }, "\u041E\u0442\u043B\u0430\u0434\u043A\u0430")),
            s.tab === 'updates' ? React.createElement("div", { style: { display: 'contents' } },
                React.createElement("div", { className: "transfer-hero" },
                    React.createElement("div", null,
                        React.createElement("span", { className: "eyebrow" }, "\u0423\u0421\u0422\u0410\u041D\u041E\u0412\u041B\u0415\u041D\u041D\u0410\u042F \u0421\u0411\u041E\u0420\u041A\u0410"),
                        React.createElement("h2", null, s.current || '—'),
                        React.createElement("p", null,
                            s.branch,
                            " \u00B7 ",
                            s.preview ? 'экспериментальная' : 'стабильная')),
                    React.createElement("div", { className: "form-actions" },
                        React.createElement("button", { className: "btn secondary", disabled: s.busy, onClick: () => this.check() },
                            React.createElement(I, { n: "refresh", size: 16 }),
                            " \u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u0441\u0431\u043E\u0440\u043A\u0438"),
                        s.channelsEnabled && s.enabled ? React.createElement("button", { className: "btn secondary", disabled: s.busy, onClick: () => this.stop() }, "\u041E\u0441\u0442\u0430\u043D\u043E\u0432\u0438\u0442\u044C \u0441\u0435\u0440\u0432\u0435\u0440") : null)),
                s.detailed ? React.createElement("div", { style: { display: 'contents' } },
                    React.createElement(PathLine, { label: "\u041A\u043E\u0440\u0435\u043D\u044C \u0443\u0441\u0442\u0430\u043D\u043E\u0432\u043A\u0438", value: (_a = s.installation) === null || _a === void 0 ? void 0 : _a.install_root }),
                    React.createElement(PathLine, { label: "\u0410\u043A\u0442\u0438\u0432\u043D\u0430\u044F \u0441\u0431\u043E\u0440\u043A\u0430", value: (_b = s.installation) === null || _b === void 0 ? void 0 : _b.active_path }),
                    React.createElement(PathLine, { label: "\u0418\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u044F", value: (_c = s.installation) === null || _c === void 0 ? void 0 : _c.data_path }),
                    React.createElement(PathLine, { label: "\u0416\u0443\u0440\u043D\u0430\u043B \u0441\u043A\u0440\u044B\u0442\u043E\u0433\u043E \u0437\u0430\u043F\u0443\u0441\u043A\u0430", value: s.hidden ? (_d = s.installation) === null || _d === void 0 ? void 0 : _d.log_path : null })) : null,
                !s.progressEnabled ? React.createElement("p", { className: "text-note" }, "\u0414\u043B\u044F \u0436\u0438\u0432\u043E\u0433\u043E \u043F\u0440\u043E\u0433\u0440\u0435\u0441\u0441\u0430 \u0432\u043E \u0432\u0440\u0435\u043C\u044F \u043F\u0435\u0440\u0435\u0437\u0430\u043F\u0443\u0441\u043A\u0430 \u043D\u0443\u0436\u0435\u043D \u043D\u043E\u0432\u044B\u0439 \u0437\u0430\u0433\u0440\u0443\u0437\u0447\u0438\u043A \u0438\u0437 \u0447\u0438\u0441\u0442\u043E\u0439 \u0443\u0441\u0442\u0430\u043D\u043E\u0432\u043A\u0438. \u0418\u0441\u0442\u043E\u0440\u0438\u044F \u0441\u0442\u0430\u0440\u044B\u0445 \u0443\u0441\u0442\u0430\u043D\u043E\u0432\u043E\u043A \u043C\u043E\u0436\u0435\u0442 \u043E\u0442\u0441\u0443\u0442\u0441\u0442\u0432\u043E\u0432\u0430\u0442\u044C.") : null,
                React.createElement("div", { className: "form-actions" },
                    s.channels.length ? React.createElement("select", { "aria-label": "\u0414\u043E\u0441\u0442\u0443\u043F\u043D\u044B\u0435 \u0441\u0431\u043E\u0440\u043A\u0438", value: s.selected, disabled: s.busy, onChange: (e) => this.setState({ selected: e.target.value }) }, s.channels.map((c) => React.createElement("option", { key: c.tag, value: c.tag }, c.preview ? c.branch + ' · ' + c.tag.slice(-7) : 'Стабильная ' + c.version))) : null,
                    (s.channelsEnabled ? chosen && s.selected !== s.tag : s.available) ? React.createElement("button", { className: "btn primary", disabled: s.busy || !s.enabled, onClick: () => this.install() },
                        React.createElement(I, { n: "download", size: 16 }),
                        " \u0423\u0441\u0442\u0430\u043D\u043E\u0432\u0438\u0442\u044C \u0432\u044B\u0431\u0440\u0430\u043D\u043D\u0443\u044E \u0441\u0431\u043E\u0440\u043A\u0443") : null),
                sizes['Stat_obr_Research_Lab.zip'] ? React.createElement("div", { className: "transfer-counts" },
                    React.createElement("div", null,
                        React.createElement("b", null, transferBytes(sizes['Stat_obr_Research_Lab.zip'])),
                        React.createElement("small", null, "\u041F\u043E\u043B\u043D\u044B\u0439 \u0430\u0440\u0445\u0438\u0432")),
                    sizes['Stat_obr_delta.zip'] ? React.createElement("div", null,
                        React.createElement("b", null, transferBytes(sizes['Stat_obr_delta.zip'])),
                        React.createElement("small", null, "\u041F\u0430\u043A\u0435\u0442 \u0438\u0437\u043C\u0435\u043D\u0435\u043D\u0438\u0439 (\u0435\u0441\u043B\u0438 \u0441\u043E\u0432\u043C\u0435\u0441\u0442\u0438\u043C)")) : null) : null,
                s.message ? React.createElement("p", { role: "status" }, s.message) : null,
                ((chosen === null || chosen === void 0 ? void 0 : chosen.notes) || s.notes) ? React.createElement("details", null,
                    React.createElement("summary", null, "\u0427\u0442\u043E \u0438\u0437\u043C\u0435\u043D\u0438\u043B\u043E\u0441\u044C \u0432 \u0432\u044B\u0431\u0440\u0430\u043D\u043D\u043E\u0439 \u0441\u0431\u043E\u0440\u043A\u0435"),
                    React.createElement("pre", { className: "transfer-notes" }, (chosen === null || chosen === void 0 ? void 0 : chosen.notes) || s.notes)) : null,
                React.createElement(UpdateReceipt, { item: s.receipt, detailed: s.detailed })) : s.tab === 'history' ? React.createElement("div", { style: { display: 'contents' } }, s.receipts.length ? s.receipts.slice().reverse().map((v) => React.createElement(UpdateReceipt, { key: v.id, item: v, detailed: s.detailed })) : React.createElement("p", { className: "text-note" }, "\u0418\u0441\u0442\u043E\u0440\u0438\u044F \u0443\u0441\u0442\u0430\u043D\u043E\u0432\u043E\u043A \u043F\u043E\u043A\u0430 \u043F\u0443\u0441\u0442\u0430.")) : React.createElement("div", { style: { display: 'contents' } },
                s.transfers.length ? s.transfers.map(v => React.createElement("div", { className: "transfer-receipt", key: v.id },
                    React.createElement("div", { className: "transfer-receipt-head" },
                        React.createElement("div", null,
                            React.createElement("strong", null, v.name),
                            React.createElement("small", null,
                                { export: 'Экспорт', download: 'Загрузка', preview: 'Предпросмотр импорта', import: 'Импорт' }[v.kind],
                                " \u00B7 ",
                                new Date(v.at).toLocaleString('ru-RU'))),
                        chip({ running: 'Передача', processing: 'Обработка', success: 'Готово', 'handed-off': 'Передано браузеру', failed: 'Ошибка', interrupted: 'Прервано' }[v.phase] || v.phase)),
                    React.createElement(TransferBar, { received: v.received, total: v.total, active: v.phase === 'running' }),
                    React.createElement("small", null,
                        transferBytes(v.received),
                        " / ",
                        transferBytes(v.total),
                        transferPercent(v.received, v.total),
                        v.rate ? ' · ' + transferBytes(v.rate) + '/с' : ''),
                    React.createElement("p", { className: "text-note" }, v.detail || (v.phase === 'handed-off' ? 'Конечное сохранение контролируется браузером.' : v.phase === 'interrupted' ? 'Страница была перезагружена; итог не подтверждён.' : v.phase === 'success' ? 'Операция завершена.' : v.phase === 'failed' ? 'Операция завершилась ошибкой.' : 'Передача файла…')))) : React.createElement("p", { className: "text-note" }, "\u0417\u0434\u0435\u0441\u044C \u043F\u043E\u044F\u0432\u044F\u0442\u0441\u044F \u0438\u043C\u043F\u043E\u0440\u0442, \u044D\u043A\u0441\u043F\u043E\u0440\u0442 \u0438 \u0440\u0435\u0437\u0435\u0440\u0432\u043D\u044B\u0435 \u043A\u043E\u043F\u0438\u0438."),
                React.createElement("button", { className: "btn secondary", onClick: () => { transferEntries = transferEntries.filter(v => ['running', 'processing'].includes(v.phase)); try {
                        uiLocalStorage.setItem('statobr-transfer-log-v1', JSON.stringify(transferEntries.map(v => ({ ...v, name: ['preview', 'import'].includes(v.kind) ? 'Файл исследования' : v.name, detail: undefined }))));
                    }
                    catch { } this.setState({ transfers: transferEntries }); } }, "\u041E\u0447\u0438\u0441\u0442\u0438\u0442\u044C \u0437\u0430\u0432\u0435\u0440\u0448\u0451\u043D\u043D\u044B\u0435 \u043E\u043F\u0435\u0440\u0430\u0446\u0438\u0438")))); }
}
class App extends React.Component {
    constructor(props) {
        super(props);
        this.tableRequestId = 0;
        this.projectRequestId = 0;
        this.datasetRequestId = 0;
        this.missingRequestId = 0;
        this.pendingImportProject = '';
        this.state = { importFile: null, projects: [], datasets: [], projectId: '', datasetId: '', section: 'overview', table: null, audit: null, versions: [], groups: [], reports: [], studies: [], actions: [], identity: null, visits: [], pairedRuns: [], repeatedRuns: [],
            loading: true, busy: false, notice: '', error: '', search: '', page: 1, pageSize: 30, createProjectOpen: false, newName: '', newDescription: '', uploadBusy: false,
            selectedCell: null, editValue: '', edits: [], editPreview: null, groupName: '', groupColumn: '', groupValue: '', groupJoin: 'and', groupConditions: [], groupPreview: null,
            studyName: '', studyQuestion: '', studyHypothesis: '', studyDesign: 'exploratory', studyGroupIds: [], studyReportIds: [],
            analysisColumns: [], analysisPaired: false, analysisAllowIdentifiers: false, analysisChart: 'scatter', analysisPreview: null, analysisTitle: 'Результат анализа',
            matchLeft: '', matchRight: '', matchLeftField: '', matchRightField: '', matchKind: 'name', matchMode: 'columns', matchCutoff: 75,
            matchCandidates: [], matchSelected: [], matchPreview: null,
            identPatient: '', identVisit: '', identMeasurement: '', identAudit: null,
            longitudinalOutcome: '', longitudinalMethod: 'friedman', visitsSelected: [], posthoc: false, visitPreview: null, doctor: null, mobileNavOpen: false, expertNavOpen: false, pathologyColumns: [], pathologyOutcomes: [], pathologyMinGroup: 5, pathologyPreview: null, duplicateMode: 'exact', duplicateColumns: [], duplicateName: '', duplicateCutoff: 85, duplicates: [], selectedDuplicates: [], duplicateVersion: 0, duplicateCount: 0, duplicateTruncated: false, replacementColumn: '', replacementOld: '', replacementNew: '', replacementPreview: null, replacementSuggestions: [], replacementSuggestionsNew: [], imputeColumn: '', imputeMethod: 'median', imputeValue: '', imputePreview: null, sidebarHidden: false, limitColumn: '', limitLow: '', limitHigh: '', limitPreview: null, missingMulti: false, missingSelected: null, missingMode: 'any', missingIncludeBlank: true, missingPreview: null, missingAction: 'fill' };
    }
    componentDidMount() { this.loadProjects(); }
    async work(fn, message = '') {
        this.setState({ busy: true, error: '', notice: '' });
        try {
            const output = await fn();
            this.setState({ busy: false, notice: message });
            return output;
        }
        catch (e) {
            this.setState({ busy: false, error: e.message || String(e) });
            return null;
        }
    }
    async loadProjects() { try {
        const r = await api('/api/projects');
        this.setState({ projects: r.projects, loading: false });
        let remembered = null;
        try {
            remembered = uiLocalStorage.getItem('statobr_project');
        }
        catch (_) { }
        if (remembered && r.projects.some((p) => p.id === remembered))
            await this.openProject(remembered);
    }
    catch (e) {
        this.setState({ loading: false, error: e.message });
    } }
    async openProject(pid) {
        // A user may change projects while the old project's asynchronous requests
        // are still pending. Never install an old dataset list into the new project.
        const projectRequest = ++this.projectRequestId;
        ++this.tableRequestId;
        ++this.datasetRequestId;
        this.setState({ projectId: pid, section: 'overview', mobileNavOpen: false, datasetId: '', table: null, audit: null, versions: [], datasets: [], edits: [], editPreview: null, error: '', matchCandidates: [], matchSelected: [] });
        try {
            uiLocalStorage.setItem('statobr_project', pid);
        }
        catch (_) { }
        const out = await this.work(async () => {
            const r = await api(u(pid, undefined, '/datasets'));
            if (projectRequest === this.projectRequestId && this.state.projectId === pid)
                this.setState({ datasets: r.datasets });
            return r;
        });
        if (projectRequest === this.projectRequestId && this.state.projectId === pid && out && out.datasets.length)
            await this.openDataset(pid, out.datasets[0].id);
    }
    async openDataset(pid, did) {
        if (this.state.projectId !== pid)
            return;
        ++this.tableRequestId;
        ++this.datasetRequestId;
        // Important: React batches setState in event handlers. Wait for the cleared
        // search/page state before requesting the new dataset. Otherwise the old
        // dataset's filter leaks into the new dataset (and it may appear empty).
        await new Promise(resolve => this.setState({ datasetId: did, search: '', page: 1, table: null, audit: null, editPreview: null, edits: [], analysisPreview: null, analysisColumns: [], groupPreview: null, groupColumn: '', groupConditions: [], pathologyColumns: [], pathologyOutcomes: [], pathologyPreview: null, longitudinalOutcome: '', visitsSelected: [], visitPreview: null, duplicateColumns: [], duplicates: [], selectedDuplicates: [], replacementPreview: null, replacementSuggestions: [], replacementSuggestionsNew: [], imputePreview: null, imputeColumn: '', limitPreview: null, missingMulti: false, missingAction: 'fill', missingSelected: null, missingPreview: null }, resolve));
        if (this.state.projectId === pid && this.state.datasetId === did)
            await this.refreshDataset(pid, did);
    }
    async refreshDataset(pid = this.state.projectId, did = this.state.datasetId) {
        if (!pid || !did)
            return;
        const encoded = u(pid, did);
        const selectedPid = pid, selectedDid = did;
        const loadRequest = ++this.datasetRequestId;
        const tableRequest = this.tableRequestId;
        try {
            const [t, a, ver, g, st, r, ident, vis, pa, rep] = await Promise.all([
                api(encoded + `/table?page=${this.state.page}&size=${this.state.pageSize}&search=${encodeURIComponent(this.state.search)}`), api(encoded + '/audit'), api(encoded + '/versions'), api(encoded + '/groups'), api(encoded + '/studies'), api(encoded + '/reports'), api(encoded + '/identities'), api(encoded + '/visits'), api(encoded + '/paired'), api(encoded + '/repeated')
            ]);
            const missingColumns = a.columns.filter((c) => { var _a; return ((_a = c.effective_missing) !== null && _a !== void 0 ? _a : c.missing) > 0; });
            const newData = { table: t, audit: a, versions: ver.versions, groups: g.groups, studies: st.studies, reports: r.reports, identity: ident.identity, visits: vis.visits, pairedRuns: pa.runs, repeatedRuns: rep.runs };
            if (!missingColumns.some((c) => c.name === this.state.imputeColumn)) {
                const only = missingColumns.length === 1 ? missingColumns[0] : null;
                newData.imputeColumn = (only === null || only === void 0 ? void 0 : only.name) || '';
                newData.imputeMethod = only && /int|float|double|decimal/i.test(only.dtype) ? 'median' : 'mode';
                newData.imputePreview = null;
                newData.missingPreview = null;
            }
            if (!this.state.analysisColumns.length) {
                const warnings = new Set((a.columns || []).filter((x) => x.identifier_warning).map((x) => x.name));
                const numerics = t.columns.filter((c) => /^(int|float|Int|Float|double)/i.test(t.dtypes[c] || '') && !warnings.has(c));
                newData.analysisColumns = (numerics.length ? numerics : t.columns.filter((c) => !warnings.has(c))).slice(0, 2);
            }
            if (!this.state.groupColumn)
                newData.groupColumn = t.columns[0] || '';
            if (!this.state.longitudinalOutcome)
                newData.longitudinalOutcome = t.columns.find((c) => t.dtypes[c].includes('float')) || t.columns[0] || '';
            if (ident.identity && !ident.identity.stale) {
                newData.identPatient = ident.identity.spec.patient[0] || '';
                newData.identVisit = ident.identity.spec.visit[0] || '';
                newData.identMeasurement = ident.identity.spec.measurement[0] || '';
            }
            if (loadRequest === this.datasetRequestId && this.state.projectId === selectedPid && this.state.datasetId === selectedDid) {
                if (tableRequest !== this.tableRequestId)
                    delete newData.table; // a newer page search owns the table
                this.setState(newData);
            }
        }
        catch (e) {
            if (loadRequest === this.datasetRequestId && this.state.projectId === selectedPid && this.state.datasetId === selectedDid)
                this.setState({ error: e.message });
        }
    }
    async refreshProjects() { const r = await api('/api/projects'); this.setState({ projects: r.projects }); if (this.state.projectId) {
        const ds = await api(u(this.state.projectId, undefined, '/datasets'));
        this.setState({ datasets: ds.datasets });
    } }
    async createProject() { const { newName, newDescription } = this.state; const r = await this.work(() => api('/api/projects', 'POST', { name: newName, description: newDescription }), 'Проект создан'); if (r) {
        this.setState({ createProjectOpen: false, newName: '', newDescription: '' });
        await this.refreshProjects();
        await this.openProject(r.id);
    } }
    upload(file) { if (file) {
        this.pendingImportProject = '';
        this.setState({ importFile: file, error: '' });
    } }
    demo() {
        const rows = ['patient_id;визит;баланс;скорость'];
        for (let i = 1; i <= 6; i++) {
            const id = String(i).padStart(3, '0');
            rows.push(id + ';до;' + (10 + i) + ';' + (18 + i), id + ';после;' + (12 + i + i % 3) + ';' + (20 + i));
        }
        this.upload(new File([rows.join('\n')], 'Пример стабилометрии.csv', { type: 'text/csv' }));
    }
    async confirmImport(options, name) {
        const first = !this.state.projectId, file = this.state.importFile;
        if (!file)
            return;
        let pid = this.state.projectId || this.pendingImportProject;
        if (!pid) {
            const project = await api('/api/projects', 'POST', { name, description: '' });
            pid = project.id;
            this.pendingImportProject = pid;
        }
        const dataset = await sendImport(u(pid, undefined, '/datasets'), file, options);
        await this.refreshProjects();
        if (first)
            await this.openProject(pid);
        await this.openDataset(pid, dataset.id);
        this.setState({ importFile: null, notice: 'Таблица загружена', section: 'data' });
    }
    async tablePage(page, search = this.state.search, size = this.state.pageSize) { const requestId = ++this.tableRequestId; this.setState({ page, search, pageSize: size }); const { projectId, datasetId } = this.state; if (!datasetId)
        return; try {
        const r = await api(u(projectId, datasetId) + `/table?page=${page}&size=${size}&search=${encodeURIComponent(search)}`);
        if (requestId === this.tableRequestId && this.state.projectId === projectId && this.state.datasetId === datasetId)
            this.setState({ table: r });
    }
    catch (e) {
        if (requestId === this.tableRequestId && this.state.projectId === projectId && this.state.datasetId === datasetId)
            this.setState({ error: e.message });
    } }
    selectCell(r, col, meta) { this.setState({ selectedCell: { row_id: meta.id, position: meta.position, column: col, old: r[col] }, editValue: r[col] === null ? '' : String(r[col]), editPreview: null }); }
    queueEdit() {
        const sc = this.state.selectedCell;
        if (!sc)
            return;
        const edit = { row_id: sc.row_id, column: sc.column, position: sc.position, value: this.state.editValue.trim() === '' ? null : this.state.editValue, old: sc.old };
        this.setState(s => ({ edits: [...s.edits.filter(e => e.row_id !== edit.row_id || e.column !== edit.column), edit], selectedCell: null, editPreview: null }));
    }
    async previewEdits() {
        const { projectId, datasetId, table, edits } = this.state;
        if (!table || !edits.length)
            return;
        const r = await this.work(() => api(u(projectId, datasetId) + '/edits/preview', 'POST', { version: table.dataset.current_version, edits }));
        if (r)
            this.setState({ editPreview: r });
    }
    async applyEdits() {
        const { projectId, datasetId, table, edits } = this.state;
        if (!table || !this.state.editPreview)
            return;
        const r = await this.work(() => api(u(projectId, datasetId) + '/edits', 'POST', { version: table.dataset.current_version, edits, description: 'Исправления в Research Lab' }), 'Изменения сохранены как новая версия');
        if (r) {
            this.setState({ edits: [], editPreview: null, selectedCell: null });
            await this.refreshProjects();
            await this.refreshDataset();
        }
    }
    groupSpec() {
        const s = this.state, t = s.table;
        const conditions = [{ column: s.groupColumn || t.columns[0], operator: 'eq', value: s.groupValue }];
        s.groupConditions.forEach(c => conditions.push(c.operator === 'between' ? { column: c.column, operator: c.operator, lower: c.lower, upper: c.upper } : { column: c.column, operator: c.operator, value: c.value }));
        return { name: s.groupName || 'Предпросмотр', source: 'conditions', join: s.groupJoin, x: t.columns[0], y: t.columns[1] || t.columns[0], conditions };
    }
    async saveGroup() {
        const { projectId, datasetId, table } = this.state;
        if (!table)
            return;
        const r = await this.work(() => api(u(projectId, datasetId) + '/groups', 'POST', { version: table.dataset.current_version, spec: this.groupSpec() }), 'Группа сохранена');
        if (r) {
            this.setState({ groupName: '', groupPreview: null, groupConditions: [] });
            await this.refreshDataset();
        }
    }
    async previewGroup() {
        const { projectId, datasetId, table } = this.state;
        if (!table)
            return;
        const r = await this.work(() => api(u(projectId, datasetId) + '/groups/preview', 'POST', { spec: this.groupSpec() }));
        if (r)
            this.setState({ groupPreview: r });
    }
    async saveStudy() {
        const { projectId, datasetId, table, studyName, studyQuestion, studyHypothesis, studyDesign } = this.state;
        if (!table)
            return;
        const spec = { name: studyName, question: studyQuestion, hypothesis: studyHypothesis, design: studyDesign, notes: '', group_ids: this.state.studyGroupIds, preset_ids: [], report_ids: this.state.studyReportIds, longitudinal_ids: [], repeated_ids: [] };
        const r = await this.work(() => api(u(projectId, datasetId) + '/studies', 'POST', { version: table.dataset.current_version, spec }), 'Исследовательская карточка сохранена');
        if (r) {
            this.setState({ studyName: '', studyQuestion: '', studyHypothesis: '', studyGroupIds: [], studyReportIds: [] });
            await this.refreshDataset();
        }
    }
    analysisPlan() { const cols = this.state.analysisColumns.filter(Boolean); return { columns: cols, roles: {}, row_filter: { mode: 'all' }, paired: this.state.analysisPaired, chart: null, test_mode: 'auto', alpha: 0.05 }; }
    async previewAnalysis() { const { projectId, datasetId } = this.state; const r = await this.work(() => api(u(projectId, datasetId) + '/analysis/preview', 'POST', { plan: this.analysisPlan(), confirm_identifier_analysis: this.state.analysisAllowIdentifiers })); if (r)
        this.setState({ analysisPreview: r }); }
    async saveAnalysis() {
        const { projectId, datasetId, table, analysisTitle } = this.state;
        if (!table)
            return;
        const r = await this.work(() => api(u(projectId, datasetId) + '/analysis/save', 'POST', { plan: this.analysisPlan(), version: table.dataset.current_version, title: analysisTitle, confirm_identifier_analysis: this.state.analysisAllowIdentifiers }), 'Анализ сохранён в проекте');
        if (r)
            await this.refreshDataset();
    }
    async findMatches() {
        const { projectId, matchLeft, matchRight, matchLeftField, matchRightField, matchKind, matchCutoff, datasets } = this.state;
        const ld = datasets.find(d => d.id === matchLeft), rd = datasets.find(d => d.id === matchRight);
        if (!ld || !rd)
            return;
        const b = { left_id: ld.id, right_id: rd.id, left_version: ld.current_version, right_version: rd.current_version, fields: [{ left: matchLeftField, right: matchRightField, kind: matchKind, strict: false, weight: 1 }], cutoff: matchCutoff, top_n: 5 };
        const r = await this.work(() => api(u(projectId, undefined, '/matching/candidates'), 'POST', b));
        if (r)
            this.setState({ matchCandidates: r.candidates, matchSelected: [], matchPreview: null });
    }
    matchBody() {
        const { matchLeft, matchRight, matchLeftField, matchRightField, matchKind, matchCutoff, matchSelected, datasets, matchMode } = this.state;
        const ld = datasets.find(d => d.id === matchLeft), rd = datasets.find(d => d.id === matchRight);
        return { left_id: ld.id, right_id: rd.id, left_version: ld.current_version, right_version: rd.current_version, fields: [{ left: matchLeftField, right: matchRightField, kind: matchKind, strict: false, weight: 1 }], cutoff: matchCutoff, top_n: 5, mode: matchMode, pairs: matchSelected.map(s => s.split(':').map(Number)) };
    }
    async previewMatch() { const r = await this.work(() => api(u(this.state.projectId, undefined, '/matching/preview'), 'POST', this.matchBody())); if (r)
        this.setState({ matchPreview: r }); }
    async commitMatch() { const r = await this.work(() => api(u(this.state.projectId, undefined, '/matching/commit'), 'POST', this.matchBody()), 'Создан отдельный объединённый набор данных'); if (r) {
        await this.refreshProjects();
        this.setState({ matchSelected: [], matchCandidates: [], matchPreview: null, section: 'data' });
        await this.openDataset(this.state.projectId, r.result_dataset.id);
    } }
    toggleMatch(row) {
        const a = Number(row['Строка 1']), b = Number(row['Строка 2']), key = a + ':' + b;
        this.setState(s => {
            if (s.matchSelected.includes(key))
                return { matchSelected: s.matchSelected.filter(x => x !== key), matchPreview: null };
            const sel = s.matchSelected.filter(v => { const [i, j] = v.split(':').map(Number); return i !== a && j !== b; });
            return { matchSelected: [...sel, key], matchPreview: null };
        });
    }
    async saveIdentity() {
        const { projectId, datasetId, table, identPatient, identVisit, identMeasurement } = this.state;
        if (!table)
            return;
        const spec = { patient: identPatient ? [identPatient] : [], visit: identVisit ? [identVisit] : [], measurement: identMeasurement ? [identMeasurement] : [] };
        const r = await this.work(() => api(u(projectId, datasetId) + '/identities', 'POST', { version: table.dataset.current_version, spec }), 'Схема идентификаторов подтверждена');
        if (r)
            await this.refreshDataset();
    }
    async auditIdentity() {
        const { projectId, datasetId, identPatient, identVisit, identMeasurement } = this.state;
        const spec = { patient: identPatient ? [identPatient] : [], visit: identVisit ? [identVisit] : [], measurement: identMeasurement ? [identMeasurement] : [] };
        const r = await this.work(() => api(u(projectId, datasetId) + '/identities/audit', 'POST', { spec }));
        if (r)
            this.setState({ identAudit: r });
    }
    async previewVisit() {
        const { projectId, datasetId, visitsSelected, longitudinalOutcome, longitudinalMethod, posthoc, visits } = this.state;
        if (visitsSelected.length < 2)
            return;
        const isRepeat = visitsSelected.length > 2;
        const plan = isRepeat ? { outcome: longitudinalOutcome, visits: visitsSelected.map(s => JSON.parse(s)), method: 'friedman', posthoc } : { outcome: longitudinalOutcome, baseline: JSON.parse(visitsSelected[0]), followup: JSON.parse(visitsSelected[1]), method: longitudinalMethod };
        const r = await this.work(() => api(u(projectId, datasetId) + (isRepeat ? '/repeated/preview' : '/paired/preview'), 'POST', { plan }));
        if (r)
            this.setState({ visitPreview: r });
    }
    async saveVisit() {
        const { projectId, datasetId, table, visitsSelected, longitudinalOutcome, longitudinalMethod, posthoc } = this.state;
        if (!table || !this.state.visitPreview)
            return;
        const isRepeat = visitsSelected.length > 2;
        const plan = isRepeat ? { outcome: longitudinalOutcome, visits: visitsSelected.map(s => JSON.parse(s)), method: 'friedman', posthoc } : { outcome: longitudinalOutcome, baseline: JSON.parse(visitsSelected[0]), followup: JSON.parse(visitsSelected[1]), method: longitudinalMethod };
        const r = await this.work(() => api(u(projectId, datasetId) + (isRepeat ? '/repeated' : '/paired'), 'POST', { version: table.dataset.current_version, plan }), 'Анализ визитов сохранён');
        if (r) {
            this.setState({ visitPreview: null });
            await this.refreshDataset();
        }
    }
    async previewPathology() {
        const s = this.state;
        const r = await this.work(() => api(u(s.projectId, s.datasetId) + '/pathology/preview', 'POST', {
            pathologies: s.pathologyColumns, outcomes: s.pathologyOutcomes, min_group: s.pathologyMinGroup
        }));
        if (r)
            this.setState({ pathologyPreview: r });
    }
    async savePathology() {
        const s = this.state;
        if (!s.table || !s.pathologyPreview)
            return;
        const version = s.table.dataset.current_version;
        const r = await this.work(() => api(u(s.projectId, s.datasetId) + '/pathology/save', 'POST', {
            version, pathologies: s.pathologyColumns,
            outcomes: s.pathologyOutcomes, min_group: s.pathologyMinGroup,
            title: 'Массовый анализ патологических признаков'
        }), 'Результаты сохранены в проекте');
        if (r) {
            await this.refreshDataset();
            this.setState({ section: 'reports', pathologyPreview: null });
        }
    }
    async searchDuplicates() {
        const s = this.state;
        if (!s.table)
            return;
        const body = { mode: s.duplicateMode, columns: s.duplicateColumns.length ? s.duplicateColumns : s.table.columns,
            name_column: s.duplicateName, cutoff: s.duplicateCutoff, exact_columns: [] };
        const r = await this.work(() => api(u(s.projectId, s.datasetId) + '/duplicates/search', 'POST', body));
        if (r)
            this.setState({ duplicates: r.candidates, duplicateCount: r.count, duplicateTruncated: r.truncated, duplicateVersion: r.source_version, selectedDuplicates: [] });
    }
    chooseDuplicate(item, choice) {
        const a = String(item['Оставить строку']), b = String(item['Возможный дубликат']);
        this.setState((s) => { const current = s.selectedDuplicates.filter(x => x !== a + ':' + b && x !== b + ':' + a); const pair = choice === 'first' ? b + ':' + a : choice === 'second' ? a + ':' + b : ''; return { selectedDuplicates: pair ? [...current, pair] : current }; });
    }
    toggleDuplicate(item) {
        const key = item['Оставить строку'] + ':' + item['Возможный дубликат'];
        this.setState(s => ({ selectedDuplicates: s.selectedDuplicates.includes(key) ? s.selectedDuplicates.filter(x => x !== key) : [...s.selectedDuplicates, key] }));
    }
    async removeDuplicates() {
        const s = this.state;
        if (!s.table || !s.selectedDuplicates.length)
            return;
        if (!window.confirm('Удалить ' + new Set(s.selectedDuplicates.map((x) => x.split(':')[1])).size + ' выбранных записей из новой версии? Сначала проверьте совпадающие строки. Исходная версия сохранится.'))
            return;
        const body = { version: s.duplicateVersion, mode: s.duplicateMode, columns: s.duplicateColumns.length ? s.duplicateColumns : s.table.columns,
            name_column: s.duplicateName, cutoff: s.duplicateCutoff, exact_columns: [], pairs: s.selectedDuplicates.map(x => x.split(':').map(Number)) };
        if (s.duplicateMode !== 'fuzzy')
            body['remove_positions'] = Array.from(new Set(s.selectedDuplicates.map(x => Number(x.split(':')[1]))));
        const r = await this.work(() => api(u(s.projectId, s.datasetId) + '/duplicates/remove', 'POST', body), 'Подтверждённые дубликаты исключены в новой версии');
        if (r) {
            this.setState({ duplicates: [], selectedDuplicates: [] });
            await this.refreshProjects();
            await this.refreshDataset();
        }
    }
    async suggestReplacement(column, query = '', target = 'old') {
        if (!column)
            return;
        const pid = this.state.projectId, did = this.state.datasetId;
        try {
            const r = await api(u(pid, did) + '/values?column=' + encodeURIComponent(column) + '&q=' + encodeURIComponent(query) + '&limit=60');
            if (pid === this.state.projectId && did === this.state.datasetId && column === this.state.replacementColumn && query === (target === 'old' ? this.state.replacementOld : this.state.replacementNew))
                this.setState(target === 'old' ? { replacementSuggestions: r.values } : { replacementSuggestionsNew: r.values });
        }
        catch (_) {
            this.setState(target === 'old' ? { replacementSuggestions: [] } : { replacementSuggestionsNew: [] });
        }
    }
    changeMissingOptions(options) {
        ++this.missingRequestId;
        this.setState({ ...options, imputePreview: null, missingPreview: null });
    }
    imputeBody() { return { column: this.state.imputeColumn, method: this.state.imputeMethod, value: this.state.imputeValue }; }
    async previewImputation() {
        var _a, _b;
        const s = this.state;
        if (!s.imputeColumn)
            return;
        const request = ++this.missingRequestId;
        const body = this.imputeBody(), version = (_a = s.table) === null || _a === void 0 ? void 0 : _a.dataset.current_version, dataset = s.datasetId, project = s.projectId;
        const r = await this.work(() => api(u(project, dataset) + '/imputation/preview', 'POST', body));
        if (r && request === this.missingRequestId && this.state.missingAction === 'fill' && this.state.projectId === project && this.state.datasetId === dataset && ((_b = this.state.table) === null || _b === void 0 ? void 0 : _b.dataset.current_version) === version && JSON.stringify(this.imputeBody()) === JSON.stringify(body))
            this.setState({ imputePreview: r });
    }
    async applyImputation() {
        const s = this.state, p = s.imputePreview;
        if (!p || !s.table)
            return;
        if (!window.confirm('Заполнить ' + p.changed + ' пропусков в столбце «' + p.column + '» и создать новую версию?'))
            return;
        const r = await this.work(() => api(u(s.projectId, s.datasetId) + '/imputation/apply', 'POST', { ...this.imputeBody(), version: p.version, token: p.token, confirm: true }), 'Пропуски заполнены в новой версии; исходные записи остались в истории');
        if (r) {
            this.setState({ imputePreview: null, missingPreview: null });
            await this.refreshProjects();
            await this.refreshDataset();
        }
    }
    replaceBody() { var _a; return { version: (_a = this.state.table) === null || _a === void 0 ? void 0 : _a.dataset.current_version, rules: [{ column: this.state.replacementColumn, old: this.state.replacementOld, new: this.state.replacementNew.trim().toLowerCase() === 'nan' ? null : this.state.replacementNew }] }; }
    async previewReplacement() { const s = this.state; const r = await this.work(() => api(u(s.projectId, s.datasetId) + '/replacements/preview', 'POST', this.replaceBody())); if (r)
        this.setState({ replacementPreview: r }); }
    async applyReplacement() {
        const s = this.state;
        if (!s.replacementPreview)
            return;
        const r = await this.work(() => api(u(s.projectId, s.datasetId) + '/replacements', 'POST', this.replaceBody()), 'Замены сохранены как новая версия');
        if (r) {
            this.setState({ replacementPreview: null });
            await this.refreshProjects();
            await this.refreshDataset();
        }
    }
    limitBody() { var _a; return { version: (_a = this.state.table) === null || _a === void 0 ? void 0 : _a.dataset.current_version, bounds: { [this.state.limitColumn]: { low: this.state.limitLow, high: this.state.limitHigh } } }; }
    async previewLimit() { const s = this.state; const r = await this.work(() => api(u(s.projectId, s.datasetId) + '/limits/preview', 'POST', this.limitBody())); if (r)
        this.setState({ limitPreview: r }); }
    async applyLimit() {
        const s = this.state;
        if (!s.limitPreview)
            return;
        const r = await this.work(() => api(u(s.projectId, s.datasetId) + '/limits', 'POST', this.limitBody()), 'Граничные значения помечены как пропущенные');
        if (r) {
            this.setState({ limitPreview: null });
            await this.refreshProjects();
            await this.refreshDataset();
        }
    }
    missingBody() { var _a, _b, _c; const s = this.state; return { columns: s.missingMulti ? ((_c = (_a = s.missingSelected) !== null && _a !== void 0 ? _a : (_b = s.table) === null || _b === void 0 ? void 0 : _b.columns) !== null && _c !== void 0 ? _c : []) : (s.imputeColumn ? [s.imputeColumn] : []), mode: s.missingMulti ? s.missingMode : 'any', include_blank: s.missingIncludeBlank }; }
    async previewMissing() {
        var _a;
        const s = this.state, t = s.table;
        if (!t)
            return;
        const request = ++this.missingRequestId;
        const body = this.missingBody(), version = t.dataset.current_version, dataset = s.datasetId, project = s.projectId;
        const r = await this.work(() => api(u(project, dataset) + '/missing-rows/preview', 'POST', body));
        if (r && request === this.missingRequestId && this.state.missingAction === 'delete' && this.state.projectId === project && this.state.datasetId === dataset && ((_a = this.state.table) === null || _a === void 0 ? void 0 : _a.dataset.current_version) === version && JSON.stringify(this.missingBody()) === JSON.stringify(body))
            this.setState({ missingPreview: r });
    }
    async applyMissing() {
        const s = this.state, t = s.table, p = s.missingPreview;
        if (!t || !p)
            return;
        if (!window.confirm('Подтвердить исключение ' + p.removed + ' строк из новой версии? Исходный снимок сохранится.'))
            return;
        const body = { ...this.missingBody(), version: p.version, token: p.token, confirm: true };
        const r = await this.work(() => api(u(s.projectId, s.datasetId) + '/missing-rows/apply', 'POST', body), 'Строки исключены в новой версии. Исходная таблица доступна в истории.');
        if (r) {
            this.setState({ missingPreview: null, edits: [], editPreview: null });
            await this.refreshProjects();
            await this.refreshDataset();
        }
    }
    async runDoctor() { const r = await this.work(() => api('/api/doctor')); if (r)
        this.setState({ doctor: r }); }
    navigate(section) { this.setState({ section, error: '', notice: '', mobileNavOpen: false, expertNavOpen: this.state.expertNavOpen || navItems.slice(1).some(g => g.items.some(i => i.key === section)) }); if (section === 'settings')
        this.runDoctor(); }
    render() {
        var _a;
        const s = this.state, p = s.projects.find(p => p.id === s.projectId), d = s.datasets.find(d => d.id === s.datasetId);
        const sectionTitle = ((_a = navItems.flatMap(g => g.items).find(x => x.key === s.section)) === null || _a === void 0 ? void 0 : _a.label) || 'Обзор';
        return React.createElement("div", { className: "shell " + (s.sidebarHidden ? "sidebar-hidden" : "") },
            React.createElement("aside", { className: "sidebar " + (s.mobileNavOpen ? "mobile-open" : ""), onKeyDown: (e) => { var _a; if (e.key === 'Escape' && s.mobileNavOpen) {
                    this.setState({ mobileNavOpen: false });
                    (_a = document.querySelector('.mobile-menu-button')) === null || _a === void 0 ? void 0 : _a.focus();
                } } },
                React.createElement("div", { className: "brand", onClick: () => this.navigate('overview') },
                    React.createElement("div", { className: "brand-mark" },
                        React.createElement(I, { n: "studies", size: 23 })),
                    React.createElement("div", null,
                        React.createElement("strong", null, "Stat_obr"),
                        React.createElement("small", null, "RESEARCH LAB"))),
                React.createElement("div", { className: "project-switch" },
                    " ",
                    React.createElement("span", { className: "muted-xxs" }, "\u0410\u041A\u0422\u0418\u0412\u041D\u042B\u0419 \u041F\u0420\u041E\u0415\u041A\u0422"),
                    React.createElement("select", { "aria-label": "\u0412\u044B\u0431\u0440\u0430\u0442\u044C \u043F\u0440\u043E\u0435\u043A\u0442", value: s.projectId, onChange: (e) => this.openProject(e.target.value) },
                        React.createElement("option", { value: "" }, "\u0412\u0441\u0435 \u043F\u0440\u043E\u0435\u043A\u0442\u044B"),
                        s.projects.map(p => React.createElement("option", { key: p.id, value: p.id }, p.name)))),
                s.projectId ? React.createElement("button", { className: "mobile-menu-button", "aria-label": s.mobileNavOpen ? "Закрыть меню" : "Открыть меню", "aria-expanded": s.mobileNavOpen, "aria-controls": "workspace-navigation", onClick: () => this.setState({ mobileNavOpen: !s.mobileNavOpen }) },
                    React.createElement(I, { n: s.mobileNavOpen ? "close" : "overview", size: 18 }),
                    " \u041C\u0435\u043D\u044E") : null,
                s.projectId ? React.createElement("div", { className: "sidebar-sections", id: "workspace-navigation" },
                    navItems.slice(0, 1).map(g => React.createElement("div", { className: "nav-group", key: g.title },
                        React.createElement("p", null, g.title),
                        g.items.map(it => React.createElement("button", { key: it.key, "aria-current": s.section === it.key ? 'page' : undefined, className: 'nav-item ' + (s.section === it.key ? 'selected' : ''), onClick: () => this.navigate(it.key) },
                            React.createElement(I, { n: it.icon, size: 18 }),
                            React.createElement("span", null, it.label),
                            s.section === it.key ? React.createElement("span", { className: "nav-dot" }) : null)))),
                    React.createElement("button", { className: "nav-expert-toggle", "aria-expanded": s.expertNavOpen, onClick: () => this.setState({ expertNavOpen: !s.expertNavOpen }) },
                        React.createElement(I, { n: "settings", size: 16 }),
                        s.expertNavOpen ? 'Скрыть дополнительные инструменты' : 'Показать дополнительные инструменты',
                        React.createElement(I, { n: "chevron", size: 14 })),
                    s.expertNavOpen ? navItems.slice(1).map(g => React.createElement("div", { className: "nav-group nav-extra", key: g.title },
                        React.createElement("p", null, g.title),
                        g.items.map(it => React.createElement("button", { key: it.key, "aria-current": s.section === it.key ? 'page' : undefined, className: 'nav-item ' + (s.section === it.key ? 'selected' : ''), onClick: () => this.navigate(it.key) },
                            React.createElement(I, { n: it.icon, size: 18 }),
                            React.createElement("span", null, it.label),
                            s.section === it.key ? React.createElement("span", { className: "nav-dot" }) : null)))) : null) : React.createElement("div", { className: "onboard-side" }, "\u0421\u043E\u0437\u0434\u0430\u0439\u0442\u0435 \u043F\u0435\u0440\u0432\u044B\u0439 \u043F\u0440\u043E\u0435\u043A\u0442, \u0447\u0442\u043E\u0431\u044B \u043E\u0442\u043A\u0440\u044B\u0442\u044C \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u0442\u0435\u043B\u044C\u0441\u043A\u0443\u044E \u0441\u0440\u0435\u0434\u0443."),
                React.createElement("div", { className: "sidebar-foot" },
                    React.createElement("span", { className: "connection-dot" }),
                    " ",
                    cloudBinding ? 'Серверная среда' : 'Локальная среда',
                    " ",
                    React.createElement("small", null, "Research Lab"))),
            React.createElement("main", { className: "main", onClick: () => { if (s.mobileNavOpen)
                    this.setState({ mobileNavOpen: false }); } },
                React.createElement("header", { className: "topbar" },
                    React.createElement("button", { className: "btn subtle sidebar-toggle", "aria-label": s.sidebarHidden ? "Открыть боковую панель" : "Скрыть боковую панель", "aria-expanded": !s.sidebarHidden, onClick: () => this.setState({ sidebarHidden: !s.sidebarHidden, mobileNavOpen: false }) },
                        React.createElement(I, { n: "overview", size: 16 }),
                        s.sidebarHidden ? "Показать меню" : "Скрыть меню"),
                    React.createElement("div", { className: "crumb" },
                        React.createElement("span", null, "\u0420\u0430\u0431\u043E\u0447\u0430\u044F \u043E\u0431\u043B\u0430\u0441\u0442\u044C"),
                        React.createElement(I, { n: "chevron", size: 14 }),
                        React.createElement("span", { className: "crumb-current" }, p ? p.name : 'Проекты'),
                        p ? React.createElement("span", { className: "crumb-nest" },
                            React.createElement(I, { n: "chevron", size: 14 }),
                            React.createElement("span", { className: "crumb-current" }, sectionTitle)) : null),
                    React.createElement("div", { className: "topactions" },
                        React.createElement("span", { className: "secure" },
                            React.createElement(I, { n: "shield", size: 15 }),
                            " ",
                            cloudBinding ? 'Данные на сервере' : 'Данные локально'),
                        React.createElement("button", { className: "icon-btn", title: "\u041E\u0431\u043D\u043E\u0432\u0438\u0442\u044C", onClick: () => s.projectId ? this.refreshDataset() : this.loadProjects() },
                            React.createElement(I, { n: "refresh", size: 17 })))),
                React.createElement("div", { className: "workspace-content" },
                    cloudBinding ? React.createElement("div", { className: "note-strip", "data-testid": "cloud-storage-notice" },
                        React.createElement(I, { n: "alert" }),
                        " \u0414\u0430\u043D\u043D\u044B\u0435 \u0431\u0443\u0434\u0443\u0442 \u043E\u0442\u043F\u0440\u0430\u0432\u043B\u0435\u043D\u044B \u043D\u0430 \u0441\u0435\u0440\u0432\u0435\u0440, \u0432\u043A\u043B\u044E\u0447\u0430\u044F \u043F\u0440\u0435\u0434\u043F\u0440\u043E\u0441\u043C\u043E\u0442\u0440 \u0438\u043C\u043F\u043E\u0440\u0442\u0430. \u0417\u0430\u043A\u0440\u044B\u0442\u0430\u044F \u0430\u043B\u044C\u0444\u0430: \u0438\u0441\u043F\u043E\u043B\u044C\u0437\u0443\u0439\u0442\u0435 \u0442\u043E\u043B\u044C\u043A\u043E \u0441\u0438\u043D\u0442\u0435\u0442\u0438\u0447\u0435\u0441\u043A\u0438\u0435 \u0434\u0430\u043D\u043D\u044B\u0435.") : null,
                    React.createElement(UpdatePanel, null),
                    s.error ? React.createElement("div", { className: "toast error" },
                        React.createElement(I, { n: "alert" }),
                        React.createElement("span", null, s.error),
                        React.createElement("button", { "aria-label": "\u0417\u0430\u043A\u0440\u044B\u0442\u044C \u0441\u043E\u043E\u0431\u0449\u0435\u043D\u0438\u0435", onClick: () => this.setState({ error: '' }) },
                            React.createElement(I, { n: "close", size: 15 }))) : null,
                    s.notice ? React.createElement("div", { className: "toast success" },
                        React.createElement(I, { n: "check" }),
                        React.createElement("span", null, s.notice),
                        React.createElement("button", { "aria-label": "\u0417\u0430\u043A\u0440\u044B\u0442\u044C \u0441\u043E\u043E\u0431\u0449\u0435\u043D\u0438\u0435", onClick: () => this.setState({ notice: '' }) },
                            React.createElement(I, { n: "close", size: 15 }))) : null,
                    s.loading ? React.createElement("div", { className: "loading" }, "\u0417\u0430\u0433\u0440\u0443\u0436\u0430\u0435\u043C \u043F\u0440\u043E\u0435\u043A\u0442\u044B\u2026") : !s.projectId ? this.renderProjects() : React.createElement("div", null,
                        React.createElement("div", { className: "page-heading" },
                            React.createElement("div", null,
                                React.createElement("h1", null, sectionTitle),
                                React.createElement("p", null, this.pageSubtitle())),
                            React.createElement("div", { className: "heading-actions" },
                                d ? chip('Версия ' + d.current_version, 'teal') : null,
                                s.section === 'data' ? React.createElement("label", { className: "btn primary" },
                                    React.createElement(I, { n: "upload", size: 16 }),
                                    " \u0417\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u044C \u0442\u0430\u0431\u043B\u0438\u0446\u0443",
                                    React.createElement("input", { type: "file", accept: ".csv,.xlsx,.xls,.json", hidden: true, onChange: (e) => { var _a; this.upload(((_a = e.target.files) === null || _a === void 0 ? void 0 : _a[0]) || null); e.target.value = ''; } })) : null)),
                        React.createElement(ScreenGuard, { key: s.projectId + '|' + s.section + '|' + s.datasetId, onBack: () => this.navigate('overview'), renderContent: () => !d && s.section !== 'overview' && s.section !== 'research-core' && s.section !== 'workflow' && s.section !== 'matching' && s.section !== 'settings' ? this.noDataset() : this.renderSection() })))),
            s.selectedCell ? this.renderEditDrawer() : null,
            s.createProjectOpen ? this.renderCreateDialog() : null,
            s.importFile ? React.createElement(ImportDialog, { file: s.importFile, first: !s.projectId, onClose: () => this.setState({ importFile: null }), onImport: (o, n) => this.confirmImport(o, n) }) : null);
    }
    pageSubtitle() { const s = this.state; const subtitles = { 'descriptive': 'Полная сводка по всем показателям или выбранному набору; исходные данные не изменяются.', 'quick': 'Выберите таблицу и вопрос — остальное программа подготовит сама.', 'workflow': 'Визуальные исполняемые цепочки обработки, статистики и воспроизводимых запусков.', 'dictionary': 'Паспорта переменных, единицы измерения и безопасные формулы.', 'stat-design': 'Роли переменных, проверка структуры и зафиксированные статистические планы.', 'research-core': 'Протоколы, гипотезы, исследовательские материалы и проверяемые зависимости.', overview: 'Единое пространство ваших данных, гипотез и результатов.', data: 'Просматривайте записи, ищите значения и создавайте проверяемые версии.', quality: 'Диагностика пропусков, дубликатов и типов переменных.', matching: 'Объединяйте источники с явным подтверждением совпадений.', analysis: 'Исследуйте закономерности и сохраняйте воспроизводимые расчёты.', pathology: 'Массовое сравнение бинарных признаков и исследовательских показателей.', groups: 'Формируйте выборки по сохраняемым условиям.', studies: 'Каждая научная гипотеза — самостоятельный объект исследования.', visits: 'Зависимые наблюдения одного пациента, несколько визитов.', reports: 'Сохранённые статистические результаты и научные материалы.', history: 'История происхождения и обработки наборов данных.', identity: 'Проверенные ключи пациента, визита и измерения.', settings: 'Диагностика целостности и защищённое резервное копирование.' }; return subtitles[s.section] || ''; }
    renderProjects() { const s = this.state; return React.createElement("div", null,
        React.createElement("div", { className: "page-heading" },
            React.createElement("div", null,
                React.createElement("h1", null, "\u0412\u0430\u0448\u0438 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u044F")),
            React.createElement("button", { className: "btn primary", onClick: () => this.setState({ createProjectOpen: true }) },
                React.createElement(I, { n: "plus", size: 17 }),
                " \u041D\u043E\u0432\u044B\u0439 \u043F\u0440\u043E\u0435\u043A\u0442")),
        React.createElement("section", { className: "panel import-start" },
            React.createElement("div", { className: "import-start-title" },
                React.createElement("span", { className: "import-start-icon" },
                    React.createElement(I, { n: "upload", size: 24 })),
                React.createElement("div", null,
                    React.createElement("h2", null, "\u041D\u0430\u0447\u0430\u0442\u044C \u0441 \u0442\u0430\u0431\u043B\u0438\u0446\u044B"),
                    React.createElement("p", null, "CSV, Excel \u0438\u043B\u0438 JSON"))),
            React.createElement("div", { className: "form-actions" },
                React.createElement("label", { className: "btn primary" },
                    "\u041E\u0442\u043A\u0440\u044B\u0442\u044C \u0441\u0432\u043E\u044E \u0442\u0430\u0431\u043B\u0438\u0446\u0443",
                    React.createElement("input", { type: "file", accept: ".csv,.xlsx,.xls,.json", hidden: true, onChange: (e) => { var _a; this.upload(((_a = e.target.files) === null || _a === void 0 ? void 0 : _a[0]) || null); e.target.value = ''; } })),
                React.createElement("button", { className: "btn secondary", onClick: () => this.demo() }, "\u041F\u043E\u043F\u0440\u043E\u0431\u043E\u0432\u0430\u0442\u044C \u043D\u0430 \u043F\u0440\u0438\u043C\u0435\u0440\u0435"))),
        s.projects.length ? React.createElement("div", { className: "projects-grid" }, s.projects.map(p => { var _a; return React.createElement("button", { className: "project-card", key: p.id, onClick: () => this.openProject(p.id) },
            React.createElement("div", { className: "project-card-icon" },
                React.createElement(I, { n: "studies", size: 23 })),
            React.createElement("strong", null, p.name),
            p.description ? React.createElement("p", null, p.description) : null,
            React.createElement("div", { className: "project-card-foot" },
                React.createElement("span", null,
                    "\u0421\u043E\u0437\u0434\u0430\u043D ", (_a = p.created_at) === null || _a === void 0 ? void 0 :
                    _a.slice(0, 10)),
                React.createElement(I, { n: "arrow", size: 18 }))); })) : null); }
    noDataset() { return React.createElement("div", { className: "empty-card" },
        React.createElement("div", { className: "empty-icon" },
            React.createElement(I, { n: "upload", size: 30 })),
        React.createElement("h2", null, "\u041F\u043E\u043A\u0430 \u043D\u0435\u0442 \u0442\u0430\u0431\u043B\u0438\u0446"),
        React.createElement("p", null, "\u0414\u043E\u0431\u0430\u0432\u044C\u0442\u0435 CSV, Excel \u0438\u043B\u0438 JSON, \u0447\u0442\u043E\u0431\u044B \u043E\u0442\u043A\u0440\u044B\u0442\u044C \u044D\u0442\u043E\u0442 \u0438\u043D\u0441\u0442\u0440\u0443\u043C\u0435\u043D\u0442."),
        React.createElement("label", { className: "btn primary" },
            React.createElement(I, { n: "upload", size: 16 }),
            " \u0417\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u044C \u0442\u0430\u0431\u043B\u0438\u0446\u0443",
            React.createElement("input", { type: "file", hidden: true, accept: ".csv,.xlsx,.xls,.json", onChange: (e) => { var _a; this.upload(((_a = e.target.files) === null || _a === void 0 ? void 0 : _a[0]) || null); e.target.value = ''; } }))); }
    renderSection() { switch (this.state.section) {
        case 'descriptive': return React.createElement(DescriptiveStudioView, { key: this.state.projectId, projectId: this.state.projectId, datasets: this.state.datasets, defaultDatasetId: this.state.datasetId });
        case 'quick': return React.createElement(QuickAnalysisView, { defaultDatasetId: this.state.datasetId, onDescribe: async (did) => { await this.openDataset(this.state.projectId, did); this.navigate('descriptive'); }, projectId: this.state.projectId, datasets: this.state.datasets, onData: () => this.navigate('data'), onAdvanced: () => this.navigate('workflow'), onChooseDataset: (did) => this.openDataset(this.state.projectId, did), qualityTools: this.renderQuality(true), audit: this.state.audit, versions: this.state.versions });
        case 'workflow': return React.createElement(WorkflowStudioView, { projectId: this.state.projectId, datasets: this.state.datasets, onPublished: async () => { await this.refreshProjects(); await this.refreshDataset(); } });
        case 'dictionary': return React.createElement(DataIntelligenceView, { projectId: this.state.projectId, datasets: this.state.datasets, datasetId: this.state.datasetId, onCommitted: async () => { await this.refreshProjects(); await this.refreshDataset(); } });
        case 'stat-design': return React.createElement(StatisticalDesignView, { projectId: this.state.projectId, datasets: this.state.datasets });
        case 'research-core': return React.createElement(ResearchCoreView, { projectId: this.state.projectId, datasets: this.state.datasets });
        case 'overview': return this.renderOverview();
        case 'data': return this.renderData();
        case 'quality': return this.renderQuality();
        case 'matching': return this.renderMatching();
        case 'analysis': return this.renderAnalysis();
        case 'pathology': return this.renderPathology();
        case 'groups': return this.renderGroups();
        case 'studies': return this.renderStudies();
        case 'visits': return this.renderVisits();
        case 'reports': return this.renderReports();
        case 'history': return this.renderHistory();
        case 'identity': return this.renderIdentity();
        case 'settings': return this.renderSettings();
    } }
    renderOverview() {
        var _a;
        const s = this.state, rows = s.datasets;
        const latest = s.table;
        return React.createElement("div", null,
            React.createElement("div", { className: "research-cta" },
                React.createElement("div", null,
                    React.createElement("span", { className: "eyebrow" }, "RESEARCH LAB 2.6"),
                    React.createElement("h2", null, "\u041D\u0430\u0447\u043D\u0438\u0442\u0435 \u0441 \u0432\u043E\u043F\u0440\u043E\u0441\u0430, \u043D\u0435 \u0441 \u0444\u043E\u0440\u043C\u0443\u043B\u044B"),
                    React.createElement("p", null, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u0442\u0430\u0431\u043B\u0438\u0446\u0443 \u0438 \u0437\u0430\u0434\u0430\u0447\u0443: \u043E\u043F\u0438\u0441\u0430\u0442\u044C \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0438, \u0441\u0440\u0430\u0432\u043D\u0438\u0442\u044C \u0433\u0440\u0443\u043F\u043F\u044B \u0438\u043B\u0438 \u0438\u0437\u0443\u0447\u0438\u0442\u044C \u0441\u0432\u044F\u0437\u044C. \u042D\u043A\u0441\u043F\u0435\u0440\u0442\u043D\u044B\u0435 \u0438\u043D\u0441\u0442\u0440\u0443\u043C\u0435\u043D\u0442\u044B \u0434\u043E\u0441\u0442\u0443\u043F\u043D\u044B \u043E\u0442\u0434\u0435\u043B\u044C\u043D\u043E.")),
                React.createElement("button", { className: "btn primary", onClick: () => this.navigate('quick') },
                    "\u041D\u0430\u0447\u0430\u0442\u044C \u043F\u0440\u043E\u0441\u0442\u043E\u0439 \u0430\u043D\u0430\u043B\u0438\u0437 ",
                    React.createElement(I, { n: "arrow", size: 16 }))),
            React.createElement("div", { className: "metrics" },
                React.createElement("div", { className: "metric" },
                    React.createElement("span", null, "\u041D\u0430\u0431\u043E\u0440\u043E\u0432 \u0434\u0430\u043D\u043D\u044B\u0445"),
                    React.createElement("strong", null, rows.length),
                    React.createElement("small", null, "\u0412 \u0442\u0435\u043A\u0443\u0449\u0435\u043C \u043F\u0440\u043E\u0435\u043A\u0442\u0435")),
                React.createElement("div", { className: "metric" },
                    React.createElement("span", null, "\u0421\u0442\u0440\u043E\u043A \u0432 \u0430\u043A\u0442\u0438\u0432\u043D\u043E\u0439 \u0442\u0430\u0431\u043B\u0438\u0446\u0435"),
                    React.createElement("strong", null, (_a = latest === null || latest === void 0 ? void 0 : latest.total) !== null && _a !== void 0 ? _a : '—'),
                    React.createElement("small", null, (latest === null || latest === void 0 ? void 0 : latest.dataset.name) || 'Не выбрана')),
                React.createElement("div", { className: "metric" },
                    React.createElement("span", null, "\u0418\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u0439"),
                    React.createElement("strong", null, s.studies.length),
                    React.createElement("small", null, "\u041A\u0430\u0440\u0442\u043E\u0447\u0435\u043A \u0433\u0438\u043F\u043E\u0442\u0435\u0437")),
                React.createElement("div", { className: "metric" },
                    React.createElement("span", null, "\u0420\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u043E\u0432 \u0430\u043D\u0430\u043B\u0438\u0437\u0430"),
                    React.createElement("strong", null, s.reports.length + s.pairedRuns.length + s.repeatedRuns.length),
                    React.createElement("small", null, "\u0421\u043E\u0445\u0440\u0430\u043D\u0451\u043D\u043D\u044B\u0445 \u0440\u0430\u0441\u0447\u0451\u0442\u043E\u0432"))),
            React.createElement("div", { className: "two-cols" },
                React.createElement("section", { className: "panel" },
                    React.createElement("header", { className: "panel-head" },
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u0418\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u0442\u0435\u043B\u044C\u0441\u043A\u0438\u0435 \u0434\u0430\u043D\u043D\u044B\u0435"),
                            React.createElement("p", null, "\u0418\u0441\u0442\u043E\u0447\u043D\u0438\u043A\u0438 \u0438 \u0442\u0435\u043A\u0443\u0449\u0438\u0435 \u0432\u0435\u0440\u0441\u0438\u0438")),
                        React.createElement("button", { className: "btn subtle", onClick: () => this.navigate('data') },
                            "\u0412\u0441\u0435 \u0434\u0430\u043D\u043D\u044B\u0435 ",
                            React.createElement(I, { n: "arrow", size: 15 }))),
                    rows.length ? rows.map(d => React.createElement("button", { className: 'dataset-line ' + (d.id === s.datasetId ? 'active' : ''), key: d.id, onClick: () => this.openDataset(s.projectId, d.id).then(() => this.navigate('data')) },
                        React.createElement("div", { className: "file-badge" },
                            React.createElement(I, { n: "data", size: 17 })),
                        React.createElement("div", null,
                            React.createElement("strong", null, d.name),
                            React.createElement("small", null,
                                "\u041F\u043E\u0441\u043B\u0435\u0434\u043D\u0435\u0435 \u043E\u0431\u043D\u043E\u0432\u043B\u0435\u043D\u0438\u0435 \u00B7 \u0432\u0435\u0440\u0441\u0438\u044F ",
                                d.current_version)),
                        chip('v' + d.current_version, 'neutral'),
                        React.createElement(I, { n: "chevron", size: 16 }))) : React.createElement("div", { className: "panel-empty" }, "\u0414\u0430\u043D\u043D\u044B\u0445 \u043F\u043E\u043A\u0430 \u043D\u0435\u0442. \u041E\u0442\u043A\u0440\u043E\u0439\u0442\u0435 \u0432\u043A\u043B\u0430\u0434\u043A\u0443 \u00AB\u041D\u0430\u0431\u043E\u0440\u044B \u0434\u0430\u043D\u043D\u044B\u0445\u00BB, \u0447\u0442\u043E\u0431\u044B \u043D\u0430\u0447\u0430\u0442\u044C.")),
                React.createElement("section", { className: "panel" },
                    React.createElement("header", { className: "panel-head" },
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u0421\u043B\u0435\u0434\u0443\u044E\u0449\u0438\u0435 \u0434\u0435\u0439\u0441\u0442\u0432\u0438\u044F"),
                            React.createElement("p", null, "\u041F\u0440\u043E\u0434\u043E\u043B\u0436\u0438\u0442\u0435 \u0440\u0430\u0431\u043E\u0442\u0443 \u043D\u0430\u0434 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u0435\u043C"))),
                    React.createElement("div", { className: "action-list" },
                        React.createElement("button", { onClick: () => this.navigate('data') },
                            React.createElement("div", { className: "action-icon green" },
                                React.createElement(I, { n: "data" })),
                            React.createElement("div", null,
                                React.createElement("strong", null, "\u041F\u043E\u0434\u0433\u043E\u0442\u043E\u0432\u0438\u0442\u044C \u0434\u0430\u043D\u043D\u044B\u0435"),
                                React.createElement("span", null, "\u041F\u0440\u043E\u0441\u043C\u043E\u0442\u0440, \u0438\u0441\u043F\u0440\u0430\u0432\u043B\u0435\u043D\u0438\u044F, \u0438\u043C\u043F\u043E\u0440\u0442")),
                            React.createElement(I, { n: "chevron", size: 16 })),
                        React.createElement("button", { onClick: () => this.navigate('quick') },
                            React.createElement("div", { className: "action-icon blue" },
                                React.createElement(I, { n: "analysis" })),
                            React.createElement("div", null,
                                React.createElement("strong", null, "\u041F\u0440\u043E\u0432\u0435\u0441\u0442\u0438 \u0441\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u0447\u0435\u0441\u043A\u0438\u0439 \u0430\u043D\u0430\u043B\u0438\u0437"),
                                React.createElement("span", null, "\u0413\u0440\u0430\u0444\u0438\u043A\u0438, \u0442\u0435\u0441\u0442\u044B \u0438 \u0441\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u043A\u0430")),
                            React.createElement(I, { n: "chevron", size: 16 })),
                        React.createElement("button", { onClick: () => this.navigate('studies') },
                            React.createElement("div", { className: "action-icon amber" },
                                React.createElement(I, { n: "studies" })),
                            React.createElement("div", null,
                                React.createElement("strong", null, "\u0421\u0444\u043E\u0440\u043C\u0443\u043B\u0438\u0440\u043E\u0432\u0430\u0442\u044C \u0433\u0438\u043F\u043E\u0442\u0435\u0437\u0443"),
                                React.createElement("span", null, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u0434\u0438\u0437\u0430\u0439\u043D \u0438 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u0442\u0435\u043B\u044C\u0441\u043A\u0438\u0439 \u0432\u043E\u043F\u0440\u043E\u0441")),
                            React.createElement(I, { n: "chevron", size: 16 }))))),
            React.createElement("div", { className: "note-strip" },
                React.createElement(I, { n: "shield" }),
                React.createElement("div", null,
                    React.createElement("strong", null, "\u0412\u043E\u0441\u043F\u0440\u043E\u0438\u0437\u0432\u043E\u0434\u0438\u043C\u043E\u0441\u0442\u044C \u043F\u043E \u0443\u043C\u043E\u043B\u0447\u0430\u043D\u0438\u044E"),
                    React.createElement("span", null, "\u0418\u0441\u0445\u043E\u0434\u043D\u044B\u0435 \u0444\u0430\u0439\u043B\u044B \u043D\u0435 \u043C\u0435\u043D\u044F\u044E\u0442\u0441\u044F. \u041A\u0430\u0436\u0434\u043E\u0435 \u043F\u043E\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0451\u043D\u043D\u043E\u0435 \u0440\u0435\u0434\u0430\u043A\u0442\u0438\u0440\u043E\u0432\u0430\u043D\u0438\u0435 \u0441\u043E\u0437\u0434\u0430\u0451\u0442 \u043D\u043E\u0432\u0443\u044E \u0432\u0435\u0440\u0441\u0438\u044E \u0441 \u0438\u0441\u0442\u043E\u0440\u0438\u0435\u0439."))));
    }
    datasetPicker() { const s = this.state; return React.createElement("div", { className: "dataset-toolbar" },
        React.createElement("div", null,
            React.createElement("strong", null, "\u0410\u043A\u0442\u0438\u0432\u043D\u0430\u044F \u0442\u0430\u0431\u043B\u0438\u0446\u0430"),
            React.createElement("small", null, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u043D\u0430\u0431\u043E\u0440 \u0434\u043B\u044F \u043F\u0440\u043E\u0441\u043C\u043E\u0442\u0440\u0430 \u0438 \u0430\u043D\u0430\u043B\u0438\u0437\u0430")),
        React.createElement("select", { "aria-label": "\u0410\u043A\u0442\u0438\u0432\u043D\u0430\u044F \u0442\u0430\u0431\u043B\u0438\u0446\u0430", value: s.datasetId, onChange: (e) => this.openDataset(s.projectId, e.target.value) }, s.datasets.map(d => React.createElement("option", { key: d.id, value: d.id },
            d.name,
            " \u00B7 v",
            d.current_version)))); }
    renderData() {
        var _a;
        const s = this.state, t = s.table;
        if (!t)
            return this.noDataset();
        return React.createElement("div", null,
            this.datasetPicker(),
            React.createElement("div", { className: "metrics compact" },
                React.createElement("div", { className: "metric" },
                    React.createElement("span", null, "\u0412\u0441\u0435\u0433\u043E \u0441\u0442\u0440\u043E\u043A"),
                    React.createElement("strong", null, t.total)),
                React.createElement("div", { className: "metric" },
                    React.createElement("span", null, "\u0421\u0442\u043E\u043B\u0431\u0446\u043E\u0432"),
                    React.createElement("strong", null, t.columns.length)),
                React.createElement("div", { className: "metric" },
                    React.createElement("span", null, "\u041D\u0430\u0439\u0434\u0435\u043D\u043E"),
                    React.createElement("strong", null, t.filtered)),
                React.createElement("div", { className: "metric" },
                    React.createElement("span", null, "\u041E\u0436\u0438\u0434\u0430\u044E\u0442 \u043F\u0440\u0438\u043C\u0435\u043D\u0435\u043D\u0438\u044F"),
                    React.createElement("strong", null, s.edits.length))),
            React.createElement("section", { className: "panel dataset-panel" },
                React.createElement("div", { className: "table-topbar" },
                    React.createElement("div", null,
                        React.createElement("h3", null, "\u0422\u0430\u0431\u043B\u0438\u0446\u0430 \u0434\u0430\u043D\u043D\u044B\u0445"),
                        React.createElement("p", null, "\u0414\u043B\u044F \u0438\u0441\u043F\u0440\u0430\u0432\u043B\u0435\u043D\u0438\u044F \u043D\u0430\u0436\u043C\u0438\u0442\u0435 \u043D\u0430 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0435 \u0432 \u044F\u0447\u0435\u0439\u043A\u0435.")),
                    React.createElement("div", { className: "table-tools" },
                        React.createElement("div", { className: "searchbox" },
                            React.createElement(I, { n: "search", size: 17 }),
                            React.createElement("input", { "aria-label": "\u041F\u043E\u0438\u0441\u043A \u043F\u043E \u0442\u0430\u0431\u043B\u0438\u0446\u0435", placeholder: "\u041F\u043E\u0438\u0441\u043A \u043F\u043E \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u044F\u043C\u2026", value: s.search, onChange: (e) => this.tablePage(1, e.target.value) })),
                        React.createElement("select", { "aria-label": "\u0421\u0442\u0440\u043E\u043A \u043D\u0430 \u0441\u0442\u0440\u0430\u043D\u0438\u0446\u0435", value: s.pageSize, onChange: (e) => this.tablePage(1, s.search, Number(e.target.value)) }, [20, 30, 50, 100].map(n => React.createElement("option", { key: n }, n))),
                        React.createElement("button", { className: "btn subtle", onClick: () => trackedDownload(u(s.projectId, s.datasetId, '/export.csv'), 'dataset.csv') },
                            React.createElement(I, { n: "download", size: 16 }),
                            " CSV"))),
                React.createElement(InteractiveGrid, { key: s.datasetId + '|' + t.dataset.current_version, table: t, project: s.projectId, search: s.search, identifierNames: (((_a = s.audit) === null || _a === void 0 ? void 0 : _a.columns) || []).filter((c) => c.identifier_warning).map((c) => c.name), edit: (r, c, m) => this.selectCell(r, c, m), describe: () => this.navigate('descriptive'), refreshed: async () => { await this.refreshProjects(); await this.refreshDataset(); } }),
                React.createElement("footer", { className: "table-footer" },
                    React.createElement("span", null,
                        "\u041F\u043E\u043A\u0430\u0437\u0430\u043D\u043E ",
                        t.rows.length,
                        " \u0438\u0437 ",
                        t.filtered,
                        " \u0437\u0430\u043F\u0438\u0441\u0435\u0439 \u00B7 \u0441\u0442\u0440\u0430\u043D\u0438\u0446\u0430 ",
                        t.page,
                        " \u0438\u0437 ",
                        t.pages),
                    React.createElement("div", { className: "pager" },
                        React.createElement("button", { disabled: t.page <= 1, onClick: () => this.tablePage(t.page - 1) }, "\u041D\u0430\u0437\u0430\u0434"),
                        React.createElement("strong", null,
                            t.page,
                            " / ",
                            t.pages),
                        React.createElement("button", { disabled: t.page >= t.pages, onClick: () => this.tablePage(t.page + 1) }, "\u0412\u043F\u0435\u0440\u0451\u0434")))),
            s.edits.length ? card('Очередь исправлений', React.createElement("div", null,
                React.createElement("div", { className: "edit-rows" }, s.edits.map((e, i) => React.createElement("div", { className: "edit-row", key: i },
                    React.createElement("div", null,
                        React.createElement("strong", null,
                            "\u0421\u0442\u0440\u043E\u043A\u0430 ",
                            e.position + 1,
                            " \u00B7 ",
                            e.column),
                        React.createElement("span", null,
                            exactCell(e.old),
                            " \u2192 ",
                            exactCell(e.value))),
                    React.createElement("button", { className: "icon-btn", onClick: () => this.setState({ edits: s.edits.filter((_, j) => j !== i), editPreview: null }) },
                        React.createElement(I, { n: "close", size: 16 }))))),
                React.createElement("div", { className: "form-actions" },
                    React.createElement("button", { className: "btn subtle", onClick: () => this.setState({ edits: [], editPreview: null }) }, "\u041E\u0447\u0438\u0441\u0442\u0438\u0442\u044C \u043E\u0447\u0435\u0440\u0435\u0434\u044C"),
                    React.createElement("button", { className: "btn secondary", onClick: () => this.previewEdits() }, "\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u0438\u0437\u043C\u0435\u043D\u0435\u043D\u0438\u044F"),
                    s.editPreview ? React.createElement("button", { className: "btn primary", onClick: () => this.applyEdits(), disabled: s.busy }, "\u041F\u043E\u0434\u0442\u0432\u0435\u0440\u0434\u0438\u0442\u044C \u0438 \u0441\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C") : null),
                s.editPreview ? React.createElement("div", { className: "note-strip" },
                    React.createElement(I, { n: "check" }),
                    " \u041F\u043E\u0434\u0433\u043E\u0442\u043E\u0432\u043B\u0435\u043D\u043E \u0438\u0437\u043C\u0435\u043D\u0435\u043D\u0438\u0439: ",
                    s.editPreview.count,
                    ". \u041F\u043E\u0441\u043B\u0435 \u0441\u043E\u0445\u0440\u0430\u043D\u0435\u043D\u0438\u044F \u043F\u043E\u044F\u0432\u0438\u0442\u0441\u044F \u043D\u043E\u0432\u0430\u044F \u0432\u0435\u0440\u0441\u0438\u044F \u0442\u0430\u0431\u043B\u0438\u0446\u044B.") : null)) : null);
    }
    renderMissingChoices(a) {
        var _a, _b;
        const s = this.state;
        const fill = s.missingAction === 'fill';
        const multi = !fill && s.missingMulti;
        const count = (_a = a.effective_missing) !== null && _a !== void 0 ? _a : a.missing;
        if (!count)
            return React.createElement("p", { className: "note-strip" },
                React.createElement(I, { n: "check" }),
                "\u041F\u0443\u0441\u0442\u044B\u0445 \u044F\u0447\u0435\u0435\u043A \u043D\u0435\u0442. \u041C\u043E\u0436\u043D\u043E \u043F\u0435\u0440\u0435\u0445\u043E\u0434\u0438\u0442\u044C \u043A \u043E\u043F\u0438\u0441\u0430\u043D\u0438\u044E \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0435\u0439.");
        const preview = fill ? s.imputePreview : s.missingPreview;
        const updates = preview ? (fill ? preview.changed : preview.removed) : 0;
        const canPreview = multi ? ((_b = s.missingSelected) === null || _b === void 0 ? void 0 : _b.length) !== 0 : Boolean(s.imputeColumn);
        return card('Что сделать с пропусками?', React.createElement("div", { className: "missing-unified" },
            field('Показатель с пропусками', React.createElement("select", { "aria-label": "\u041F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C \u0441 \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u0430\u043C\u0438", disabled: multi, value: s.imputeColumn, onChange: (e) => {
                    const column = a.columns.find((c) => c.name === e.target.value);
                    this.changeMissingOptions({ imputeColumn: (column === null || column === void 0 ? void 0 : column.name) || '', imputeMethod: column && /int|float|double|decimal/i.test(column.dtype) ? 'median' : 'mode' });
                } },
                React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044C"),
                a.columns.filter((c) => { var _a; return ((_a = c.effective_missing) !== null && _a !== void 0 ? _a : c.missing) > 0; }).map((c) => { var _a; return React.createElement("option", { key: c.name, value: c.name },
                    c.name,
                    " \u00B7 \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u043E\u0432 ", (_a = c.effective_missing) !== null && _a !== void 0 ? _a : c.missing); }))),
            React.createElement("div", { className: "missing-action-tabs", role: "group", "aria-label": "\u0421\u043F\u043E\u0441\u043E\u0431 \u043E\u0431\u0440\u0430\u0431\u043E\u0442\u043A\u0438 \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u043E\u0432" },
                React.createElement("button", { type: "button", className: 'missing-action-tab ' + (fill ? 'active' : ''), "aria-pressed": fill, onClick: () => this.changeMissingOptions({ missingAction: 'fill', missingMulti: false }) },
                    React.createElement(I, { n: "plus", size: 18 }),
                    React.createElement("span", null,
                        React.createElement("strong", null, "\u0417\u0430\u043F\u043E\u043B\u043D\u0438\u0442\u044C \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u0438"),
                        React.createElement("small", null, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u0432\u0441\u0435 \u0441\u0442\u0440\u043E\u043A\u0438"))),
                React.createElement("button", { type: "button", className: 'missing-action-tab danger ' + (!fill ? 'active' : ''), "aria-pressed": !fill, onClick: () => this.changeMissingOptions({ missingAction: 'delete' }) },
                    React.createElement(I, { n: "close", size: 18 }),
                    React.createElement("span", null,
                        React.createElement("strong", null, "\u0423\u0434\u0430\u043B\u0438\u0442\u044C \u0441\u0442\u0440\u043E\u043A\u0438"),
                        React.createElement("small", null, "\u0418\u0441\u043A\u043B\u044E\u0447\u0438\u0442\u044C \u043D\u0430\u0431\u043B\u044E\u0434\u0435\u043D\u0438\u044F \u0446\u0435\u043B\u0438\u043A\u043E\u043C")))),
            React.createElement("div", { className: "missing-action-body" },
                fill ? React.createElement("div", { className: "imputation-fields" },
                    field('Чем заполнить ячейки', React.createElement("select", { "aria-label": "\u041C\u0435\u0442\u043E\u0434 \u0437\u0430\u043F\u043E\u043B\u043D\u0435\u043D\u0438\u044F \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u043E\u0432", value: s.imputeMethod, onChange: (e) => this.changeMissingOptions({ imputeMethod: e.target.value }) },
                        React.createElement("option", { value: "median" }, "\u041C\u0435\u0434\u0438\u0430\u043D\u043E\u0439"),
                        React.createElement("option", { value: "mean" }, "\u0421\u0440\u0435\u0434\u043D\u0438\u043C \u0430\u0440\u0438\u0444\u043C\u0435\u0442\u0438\u0447\u0435\u0441\u043A\u0438\u043C"),
                        React.createElement("option", { value: "mode" }, "\u0421\u0430\u043C\u044B\u043C \u0447\u0430\u0441\u0442\u044B\u043C \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0435\u043C"),
                        React.createElement("option", { value: "constant" }, "\u0421\u0432\u043E\u0438\u043C \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0435\u043C"))),
                    s.imputeMethod === 'constant' ? field('Значение', React.createElement("input", { value: s.imputeValue, onChange: (e) => this.changeMissingOptions({ imputeValue: e.target.value }) })) : null) : React.createElement("div", null,
                    React.createElement("p", null,
                        "\u0418\u0437 \u043D\u043E\u0432\u043E\u0439 \u0432\u0435\u0440\u0441\u0438\u0438 \u0431\u0443\u0434\u0443\u0442 \u0438\u0441\u043A\u043B\u044E\u0447\u0435\u043D\u044B \u0446\u0435\u043B\u044B\u0435 \u0441\u0442\u0440\u043E\u043A\u0438 \u0441 \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u043E\u043C ",
                        multi ? 'по выбранному правилу.' : s.imputeColumn ? 'в столбце «' + s.imputeColumn + '».' : 'в выбранном столбце.'),
                    React.createElement("label", { className: "missing-blank" },
                        React.createElement("input", { type: "checkbox", checked: multi, onChange: (e) => this.changeMissingOptions({ missingMulti: e.target.checked, missingSelected: s.imputeColumn ? [s.imputeColumn] : null }) }),
                        "\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u043D\u0435\u0441\u043A\u043E\u043B\u044C\u043A\u043E \u0441\u0442\u043E\u043B\u0431\u0446\u043E\u0432"),
                    multi ? React.createElement("div", null,
                        React.createElement("div", { className: "missing-controls" },
                            field('Правило пропусков', React.createElement("select", { "aria-label": "\u041F\u0440\u0430\u0432\u0438\u043B\u043E \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u043E\u0432", value: this.state.missingMode, onChange: (e) => this.changeMissingOptions({ missingMode: e.target.value }) },
                                React.createElement("option", { value: "any" }, "\u0415\u0441\u0442\u044C \u0445\u043E\u0442\u044F \u0431\u044B \u043E\u0434\u0438\u043D \u043F\u0440\u043E\u043F\u0443\u0441\u043A"),
                                React.createElement("option", { value: "all" }, "\u041F\u0443\u0441\u0442\u044B \u0432\u0441\u0435 \u0432\u044B\u0431\u0440\u0430\u043D\u043D\u044B\u0435 \u043F\u043E\u043B\u044F"))),
                            React.createElement("label", { className: "missing-blank" },
                                React.createElement("input", { type: "checkbox", checked: this.state.missingIncludeBlank, onChange: (e) => this.changeMissingOptions({ missingIncludeBlank: e.target.checked }) }),
                                " \u0421\u0447\u0438\u0442\u0430\u0442\u044C \u043F\u0443\u0441\u0442\u043E\u0439 \u0442\u0435\u043A\u0441\u0442 \u0438 \u043F\u0440\u043E\u0431\u0435\u043B\u044B \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u0430\u043C\u0438")),
                        React.createElement("div", { className: "missing-columns-detail" },
                            React.createElement("div", { className: "row-between" },
                                React.createElement("strong", null, "\u041F\u043E\u043B\u044F \u0434\u043B\u044F \u043F\u0440\u043E\u0432\u0435\u0440\u043A\u0438"),
                                React.createElement("div", null,
                                    React.createElement("button", { className: "link-btn", onClick: () => this.changeMissingOptions({ missingSelected: null }) }, "\u0412\u0441\u0435"),
                                    React.createElement("span", null, " \u00B7 "),
                                    React.createElement("button", { className: "link-btn", onClick: () => this.changeMissingOptions({ missingSelected: [] }) }, "\u041E\u0447\u0438\u0441\u0442\u0438\u0442\u044C \u0432\u044B\u0431\u043E\u0440"))),
                            React.createElement("div", { className: "missing-checklist" }, a.columns.map((c) => { var _a; return React.createElement("label", { key: c.name },
                                React.createElement("input", { type: "checkbox", checked: this.state.missingSelected === null || this.state.missingSelected.includes(c.name), onChange: (e) => { const checked = e.target.checked; const current = this.state.missingSelected === null ? a.columns.map((x) => x.name) : this.state.missingSelected; this.changeMissingOptions({ missingSelected: checked ? [...current, c.name].filter((x, i, list) => list.indexOf(x) === i) : current.filter((x) => x !== c.name) }); } }),
                                React.createElement("span", null, c.name),
                                React.createElement("small", null, (_a = c.effective_missing) !== null && _a !== void 0 ? _a : c.missing,
                                    " \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u043E\u0432")); })))) : React.createElement("label", { className: "missing-blank" },
                        React.createElement("input", { type: "checkbox", checked: s.missingIncludeBlank, onChange: (e) => this.changeMissingOptions({ missingIncludeBlank: e.target.checked }) }),
                        "\u0421\u0447\u0438\u0442\u0430\u0442\u044C \u043F\u0443\u0441\u0442\u043E\u0439 \u0442\u0435\u043A\u0441\u0442 \u0438 \u043F\u0440\u043E\u0431\u0435\u043B\u044B \u043F\u0440\u043E\u043F\u0443\u0441\u043A\u0430\u043C\u0438")),
                React.createElement("button", { className: "btn secondary", disabled: s.busy || !canPreview || (fill && s.imputeMethod === 'constant' && !s.imputeValue.trim()), onClick: () => fill ? this.previewImputation() : this.previewMissing() }, "\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442"),
                fill ? (this.state.imputePreview ? React.createElement("div", { className: "preview-box", role: "status" },
                    React.createElement("strong", null,
                        "\u042F\u0447\u0435\u0435\u043A \u043A \u0437\u0430\u043F\u043E\u043B\u043D\u0435\u043D\u0438\u044E: ",
                        this.state.imputePreview.changed,
                        ". \u0417\u043D\u0430\u0447\u0435\u043D\u0438\u0435: ",
                        fmt(this.state.imputePreview.value),
                        " \u00B7 \u043E\u0441\u0442\u0430\u043D\u0435\u0442\u0441\u044F \u0441\u0442\u0440\u043E\u043A: ",
                        a.rows),
                    React.createElement("p", { className: "stat-issue" }, this.state.imputePreview.warning),
                    React.createElement("div", { className: "mini-row-list" }, this.state.imputePreview.sample.map((v) => React.createElement("span", { key: v.row },
                        "\u0421\u0442\u0440\u043E\u043A\u0430 ",
                        v.row,
                        ": \u2014 \u2192 ",
                        v.after)))) : null) : (this.state.missingPreview ? React.createElement("div", { className: "preview-box", role: "status" },
                    React.createElement("div", { className: "metrics compact" },
                        React.createElement("div", { className: "metric" },
                            React.createElement("span", null, "\u0411\u0443\u0434\u0435\u0442 \u0438\u0441\u043A\u043B\u044E\u0447\u0435\u043D\u043E"),
                            React.createElement("strong", null, this.state.missingPreview.removed)),
                        React.createElement("div", { className: "metric" },
                            React.createElement("span", null, "\u041E\u0441\u0442\u0430\u043D\u0435\u0442\u0441\u044F \u0441\u0442\u0440\u043E\u043A"),
                            React.createElement("strong", null, this.state.missingPreview.remaining))),
                    this.state.missingPreview.remaining === 0 ? React.createElement("div", { className: "note-strip" },
                        React.createElement(I, { n: "alert" }),
                        " \u041D\u0435\u043B\u044C\u0437\u044F \u0438\u0441\u043A\u043B\u044E\u0447\u0438\u0442\u044C \u0432\u0441\u0435 \u0441\u0442\u0440\u043E\u043A\u0438 \u2014 \u0434\u0435\u0439\u0441\u0442\u0432\u0438\u0435 \u0437\u0430\u0431\u043B\u043E\u043A\u0438\u0440\u043E\u0432\u0430\u043D\u043E.") : null,
                    React.createElement("div", { className: "missing-sample" }, this.state.missingPreview.sample.slice(0, 12).map((r) => React.createElement("div", { key: r.position },
                        React.createElement("strong", null,
                            "\u0421\u0442\u0440\u043E\u043A\u0430 ",
                            r.row),
                        React.createElement("span", null,
                            "\u041F\u0443\u0441\u0442\u044B\u0435 \u043F\u043E\u043B\u044F: ",
                            r.missing_columns.join(', ')),
                        React.createElement("small", null, Object.entries(r.values).slice(0, 5).map(([k, v]) => k + ': ' + fmt(v)).join(' · '))))),
                    this.state.missingPreview.sample_truncated ? React.createElement("p", { className: "text-note" }, "\u041F\u043E\u043A\u0430\u0437\u0430\u043D\u044B \u043F\u0435\u0440\u0432\u044B\u0435 12 \u0437\u0430\u043F\u0438\u0441\u0435\u0439. \u041F\u0440\u043E\u0432\u0435\u0440\u043A\u0430 \u043E\u0445\u0432\u0430\u0442\u044B\u0432\u0430\u0435\u0442 \u0432\u0441\u044E \u0442\u0430\u0431\u043B\u0438\u0446\u0443.") : null) : null),
                preview && updates > 0 ? React.createElement("div", { className: "form-actions" },
                    React.createElement("button", { className: "btn primary", disabled: s.busy || (!fill && preview.remaining === 0), onClick: () => fill ? this.applyImputation() : this.applyMissing() },
                        fill ? 'Заполнить ячейки (' + updates + ')' : 'Исключить строки (' + updates + ')',
                        " \u00B7 \u043D\u043E\u0432\u0430\u044F \u0432\u0435\u0440\u0441\u0438\u044F")) : null)));
    }
    renderQuality(embedded = false) {
        const a = this.state.audit;
        if (!a || !this.state.table || a.version !== this.state.table.dataset.current_version)
            return this.noDataset();
        return React.createElement("div", { className: embedded ? "quality-embedded" : "quality-full" },
            !embedded ? React.createElement("div", { className: "quality-overview" },
                this.datasetPicker(),
                React.createElement("div", { className: "metrics compact" },
                    React.createElement("div", { className: "metric" },
                        React.createElement("span", null, "\u0412\u0441\u0435\u0433\u043E \u0437\u0430\u043F\u0438\u0441\u0435\u0439"),
                        React.createElement("strong", null, a.rows)),
                    React.createElement("div", { className: "metric" },
                        React.createElement("span", null, "\u041F\u0440\u043E\u043F\u0443\u0441\u043A\u043E\u0432 NaN/null"),
                        React.createElement("strong", null, a.missing)),
                    React.createElement("div", { className: "metric" },
                        React.createElement("span", null, "\u041F\u043E\u043B\u043D\u044B\u0445 \u0434\u0443\u0431\u043B\u0438\u043A\u0430\u0442\u043E\u0432"),
                        React.createElement("strong", null, a.duplicates)),
                    React.createElement("div", { className: "metric" },
                        React.createElement("span", null, "\u0427\u0438\u0441\u043B\u043E \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0435\u0439"),
                        React.createElement("strong", null, a.columns.length))),
                card('Профиль переменных', React.createElement("div", { className: "data-scroll" },
                    React.createElement("table", { className: "data-table striped" },
                        React.createElement("thead", null,
                            React.createElement("tr", null, ['Поле', 'Тип', 'Заполнено', 'Пропусков', 'Уникальных', 'Полнота'].map(v => React.createElement("th", { key: v }, v)))),
                        React.createElement("tbody", null, a.columns.map((c) => React.createElement("tr", { key: c.name },
                            React.createElement("td", null,
                                React.createElement("strong", null, c.name)),
                            React.createElement("td", null,
                                React.createElement("code", null, c.dtype)),
                            React.createElement("td", null, c.filled),
                            React.createElement("td", null, c.missing ? chip(String(c.missing), 'warning') : chip('0', 'teal')),
                            React.createElement("td", null, c.unique),
                            React.createElement("td", null,
                                React.createElement("div", { className: "progress" },
                                    React.createElement("span", { style: { width: `${a.rows ? 100 * c.filled / a.rows : 0}%` } })),
                                a.rows ? (100 * c.filled / a.rows).toFixed(1) : 0,
                                "%")))))), 'Автоматический аудит без изменения исходного набора данных'),
                React.createElement("div", { className: "data-scroll quality-type-table" },
                    React.createElement("table", { className: "data-table" },
                        React.createElement("thead", null,
                            React.createElement("tr", null,
                                React.createElement("th", null, "\u041F\u0435\u0440\u0435\u043C\u0435\u043D\u043D\u0430\u044F"),
                                React.createElement("th", null, "\u0422\u0438\u043F \u0434\u043B\u044F \u0430\u043D\u0430\u043B\u0438\u0437\u0430"),
                                React.createElement("th", null, "\u041F\u0440\u043E\u043F\u0443\u0441\u043A\u0438"),
                                React.createElement("th", null, "\u0420\u0435\u043A\u043E\u043C\u0435\u043D\u0434\u0430\u0446\u0438\u044F"))),
                        React.createElement("tbody", null, (a.friendly_columns || []).map((x) => React.createElement("tr", { key: x.name },
                            React.createElement("td", null, x.name),
                            React.createElement("td", null, x.friendly_type),
                            React.createElement("td", null, x.missing),
                            React.createElement("td", null, x.warning || 'Проверьте смысл переменной')))))),
                React.createElement("div", { className: "note-strip" },
                    React.createElement(I, { n: "alert" }),
                    React.createElement("div", null,
                        React.createElement("strong", null, "\u041F\u0440\u043E\u0432\u0435\u0440\u043A\u0430 \u043A\u0430\u0447\u0435\u0441\u0442\u0432\u0430 \u2260 \u0438\u0441\u043F\u0440\u0430\u0432\u043B\u0435\u043D\u0438\u0435"),
                        React.createElement("span", null, "\u041B\u044E\u0431\u044B\u0435 \u043C\u0430\u0441\u0441\u043E\u0432\u044B\u0435 \u043E\u043F\u0435\u0440\u0430\u0446\u0438\u0438 \u0441\u043D\u0430\u0447\u0430\u043B\u0430 \u0442\u0440\u0435\u0431\u0443\u044E\u0442 \u043F\u0440\u0435\u0434\u043F\u0440\u043E\u0441\u043C\u043E\u0442\u0440\u0430 \u0438 \u043E\u0442\u0434\u0435\u043B\u044C\u043D\u043E \u043F\u043E\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0430\u044E\u0442\u0441\u044F.")))) : null,
            this.renderMissingChoices(a),
            qualityActions(embedded, React.createElement("div", { className: "quality-more-content" },
                React.createElement("div", { className: "two-cols quality-cols" },
                    React.createElement("section", { className: "panel" },
                        React.createElement("header", { className: "panel-head" },
                            React.createElement("div", null,
                                React.createElement("h3", null, "\u041F\u043E\u0438\u0441\u043A \u0434\u0443\u0431\u043B\u0438\u043A\u0430\u0442\u043E\u0432"),
                                React.createElement("p", null, "\u0412\u043E\u0437\u043C\u043E\u0436\u043D\u044B\u0435 \u0441\u043E\u0432\u043F\u0430\u0434\u0435\u043D\u0438\u044F \u043D\u0435 \u0443\u0434\u0430\u043B\u044F\u044E\u0442\u0441\u044F \u0430\u0432\u0442\u043E\u043C\u0430\u0442\u0438\u0447\u0435\u0441\u043A\u0438"))),
                        field('Режим', React.createElement("select", { value: this.state.duplicateMode, onChange: (e) => this.setState({ duplicateMode: e.target.value, duplicates: [], selectedDuplicates: [] }) },
                            React.createElement("option", { value: "exact" }, "\u0422\u043E\u0447\u043D\u043E\u0435 \u0441\u043E\u0432\u043F\u0430\u0434\u0435\u043D\u0438\u0435"),
                            React.createElement("option", { value: "normalized" }, "\u041D\u043E\u0440\u043C\u0430\u043B\u0438\u0437\u043E\u0432\u0430\u043D\u043D\u043E\u0435 \u0441\u043E\u0432\u043F\u0430\u0434\u0435\u043D\u0438\u0435"),
                            React.createElement("option", { value: "fuzzy" }, "\u0424\u0418\u041E \u0441 \u043E\u043F\u0435\u0447\u0430\u0442\u043A\u0430\u043C\u0438"))),
                        this.state.duplicateMode === 'fuzzy' ? field('Столбец ФИО', React.createElement("select", { value: this.state.duplicateName, onChange: (e) => this.setState({ duplicateName: e.target.value }) },
                            React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435"),
                            this.state.table.columns.map(c => React.createElement("option", { key: c }, c)))) : null,
                        this.state.duplicateMode !== 'fuzzy' ? React.createElement("p", { className: "text-note" }, "\u041F\u043E \u0443\u043C\u043E\u043B\u0447\u0430\u043D\u0438\u044E \u0441\u0440\u0430\u0432\u043D\u0438\u0432\u0430\u044E\u0442\u0441\u044F \u0432\u0441\u0435 \u0441\u0442\u043E\u043B\u0431\u0446\u044B. \u0421\u043E\u0432\u043F\u0430\u0434\u0435\u043D\u0438\u044F \u0432 \u0440\u0430\u0437\u043D\u044B\u0445 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u044F\u0445 \u0442\u0440\u0435\u0431\u0443\u044E\u0442 \u044D\u043A\u0441\u043F\u0435\u0440\u0442\u043D\u043E\u0433\u043E \u043F\u043E\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043D\u0438\u044F.") : null,
                        React.createElement("button", { className: "btn secondary", onClick: () => this.searchDuplicates() },
                            React.createElement(I, { n: "search", size: 15 }),
                            " \u041D\u0430\u0439\u0442\u0438 \u043A\u0430\u043D\u0434\u0438\u0434\u0430\u0442\u043E\u0432"),
                        this.state.duplicates.length ? React.createElement("div", null,
                            React.createElement("div", { className: "note-strip" },
                                "\u041D\u0430\u0439\u0434\u0435\u043D\u043E \u043A\u0430\u043D\u0434\u0438\u0434\u0430\u0442\u043E\u0432: ",
                                this.state.duplicateCount,
                                ". ",
                                this.state.duplicateTruncated ? 'Показаны первые 300; для проверки остальных сузьте список условиями. ' : '',
                                "\u0412\u044B\u0431\u0440\u0430\u043D\u043E \u043D\u0430 \u0443\u0434\u0430\u043B\u0435\u043D\u0438\u0435: ",
                                this.state.selectedDuplicates.length,
                                ". \u0421\u043D\u0430\u0447\u0430\u043B\u0430 \u043F\u0440\u043E\u0432\u0435\u0440\u044C\u0442\u0435 \u0412\u0421\u0415 \u043F\u043E\u043B\u044F, \u0437\u0430\u0442\u0435\u043C \u0440\u0435\u0448\u0438\u0442\u0435, \u043A\u0430\u043A\u0443\u044E \u0437\u0430\u043F\u0438\u0441\u044C \u0441\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C."),
                            React.createElement("div", { className: "dup-list full-duplicate-list" }, this.state.duplicates.map((r, i) => { const a = String(r['Оставить строку']), b = String(r['Возможный дубликат']); const keepA = a + ':' + b, keepB = b + ':' + a; const chosen = this.state.selectedDuplicates.includes(keepA) ? 'second' : this.state.selectedDuplicates.includes(keepB) ? 'first' : 'none'; return React.createElement("div", { className: "duplicate-pair", key: i },
                                React.createElement("strong", null,
                                    "\u0412\u043E\u0437\u043C\u043E\u0436\u043D\u043E\u0435 \u0441\u043E\u0432\u043F\u0430\u0434\u0435\u043D\u0438\u0435 \u0441\u0442\u0440\u043E\u043A ",
                                    a,
                                    " \u0438 ",
                                    b,
                                    " \u00B7 ",
                                    fmt(r['Сходство, %']),
                                    "%"),
                                React.createElement("div", { className: "data-scroll" },
                                    React.createElement("table", { className: "data-table" },
                                        React.createElement("thead", null,
                                            React.createElement("tr", null,
                                                React.createElement("th", null, "\u0421\u0442\u0440\u043E\u043A\u0430"),
                                                Object.keys(r.first_values || {}).map(c => React.createElement("th", { key: c }, c)))),
                                        React.createElement("tbody", null, [{ n: a, values: r.first_values }, { n: b, values: r.second_values }].map(item => React.createElement("tr", { key: item.n },
                                            React.createElement("th", null, item.n),
                                            Object.keys(r.first_values || {}).map(c => { var _a; return React.createElement("td", { key: c }, exactCell((_a = item.values) === null || _a === void 0 ? void 0 : _a[c])); })))))),
                                React.createElement("div", { className: "dup-decision" }, field('Что сделать с парой', React.createElement("select", { "aria-label": 'Решение по паре ' + a + ' и ' + b, value: chosen, onChange: (e) => this.chooseDuplicate(r, e.target.value) },
                                    React.createElement("option", { value: "none" }, "\u041F\u043E\u043A\u0430 \u043D\u0435 \u0443\u0434\u0430\u043B\u044F\u0442\u044C"),
                                    React.createElement("option", { value: "second" },
                                        "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C ",
                                        a,
                                        ", \u0443\u0434\u0430\u043B\u0438\u0442\u044C ",
                                        b),
                                    React.createElement("option", { value: "first" },
                                        "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C ",
                                        b,
                                        ", \u0443\u0434\u0430\u043B\u0438\u0442\u044C ",
                                        a))))); })),
                            React.createElement("button", { className: "btn primary", disabled: !this.state.selectedDuplicates.length || this.state.busy, onClick: () => this.removeDuplicates() },
                                "\u0418\u0441\u043A\u043B\u044E\u0447\u0438\u0442\u044C \u0432\u044B\u0431\u0440\u0430\u043D\u043D\u044B\u0435 \u0437\u0430\u043F\u0438\u0441\u0438 (",
                                new Set(this.state.selectedDuplicates.map(x => x.split(':')[1])).size,
                                ")")) : React.createElement("div", { className: "panel-empty" }, "\u041A\u0430\u043D\u0434\u0438\u0434\u0430\u0442\u044B \u043F\u043E\u044F\u0432\u044F\u0442\u0441\u044F \u043F\u043E\u0441\u043B\u0435 \u043F\u043E\u0438\u0441\u043A\u0430")),
                    React.createElement("section", { className: "panel" },
                        React.createElement("header", { className: "panel-head" },
                            React.createElement("div", null,
                                React.createElement("h3", null, "\u041C\u0430\u0441\u0441\u043E\u0432\u0430\u044F \u0437\u0430\u043C\u0435\u043D\u0430"),
                                React.createElement("p", null, "\u0417\u0430\u043C\u0435\u043D\u0430 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u044F \u0432\u043E \u0432\u0441\u0451\u043C \u0441\u0442\u043E\u043B\u0431\u0446\u0435 \u0441 \u043F\u0440\u043E\u0432\u0435\u0440\u043A\u043E\u0439 \u043A\u043E\u043B\u0438\u0447\u0435\u0441\u0442\u0432\u0430"))),
                        field('Столбец', React.createElement("select", { value: this.state.replacementColumn, onChange: (e) => { const column = e.target.value; this.setState({ replacementColumn: column, replacementOld: '', replacementPreview: null, replacementSuggestions: [], replacementSuggestionsNew: [] }, () => { this.suggestReplacement(column, '', 'old'); this.suggestReplacement(column, '', 'new'); }); } },
                            React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435"),
                            this.state.table.columns.map(c => React.createElement("option", { key: c }, c)))),
                        field('Что заменить', React.createElement("input", { list: "replace-values-old", value: this.state.replacementOld, placeholder: "\u0412\u0432\u0435\u0434\u0438\u0442\u0435 \u0438\u043B\u0438 \u0432\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u0438\u0437 \u0441\u043F\u0438\u0441\u043A\u0430", onChange: (e) => { const v = e.target.value; this.setState({ replacementOld: v, replacementPreview: null }, () => this.suggestReplacement(this.state.replacementColumn, v)); } })),
                        field('На что заменить', React.createElement("input", { list: "replace-values-new", value: this.state.replacementNew, placeholder: "\u041D\u043E\u0432\u043E\u0435 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0435, \u0432\u0430\u0440\u0438\u0430\u043D\u0442 \u0438\u0437 \u0441\u043F\u0438\u0441\u043A\u0430 \u0438\u043B\u0438 NaN", onChange: (e) => { const v = e.target.value; this.setState({ replacementNew: v, replacementPreview: null }, () => this.suggestReplacement(this.state.replacementColumn, v, 'new')); } })),
                        React.createElement("datalist", { id: "replace-values-old" }, this.state.replacementSuggestions.map(x => React.createElement("option", { key: x.value, value: x.value },
                            x.count,
                            " \u0437\u0430\u043F\u0438\u0441\u0435\u0439"))),
                        React.createElement("datalist", { id: "replace-values-new" }, this.state.replacementSuggestionsNew.map(x => React.createElement("option", { key: x.value, value: x.value },
                            x.count,
                            " \u0437\u0430\u043F\u0438\u0441\u0435\u0439"))),
                        React.createElement("p", { className: "text-note" }, "\u041F\u043E\u0434\u0441\u043A\u0430\u0437\u043A\u0438 \u0438\u0449\u0443\u0442 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u044F \u0432\u043E \u0432\u0441\u0451\u043C \u0441\u0442\u043E\u043B\u0431\u0446\u0435 \u043F\u043E \u0432\u0432\u0435\u0434\u0451\u043D\u043D\u043E\u043C\u0443 \u0442\u0435\u043A\u0441\u0442\u0443. \u041C\u043E\u0436\u043D\u043E \u0432\u0432\u0435\u0441\u0442\u0438 \u043D\u043E\u0432\u043E\u0435 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0435 \u0432\u0440\u0443\u0447\u043D\u0443\u044E."),
                        React.createElement("div", { className: "form-actions" },
                            React.createElement("button", { className: "btn secondary", disabled: !this.state.replacementColumn, onClick: () => this.previewReplacement() }, "\u041F\u0440\u0435\u0434\u043F\u0440\u043E\u0441\u043C\u043E\u0442\u0440"),
                            this.state.replacementPreview ? React.createElement("button", { className: "btn primary", disabled: !this.state.replacementPreview.total, onClick: () => this.applyReplacement() }, "\u041F\u0440\u0438\u043C\u0435\u043D\u0438\u0442\u044C") : null),
                        this.state.replacementPreview ? React.createElement("div", { className: "result-strip" },
                            "\u0411\u0443\u0434\u0435\u0442 \u0438\u0437\u043C\u0435\u043D\u0435\u043D\u043E \u044F\u0447\u0435\u0435\u043A: ",
                            React.createElement("strong", null, this.state.replacementPreview.total)) : null)),
                card('Числовые лимиты', React.createElement("div", { className: "limit-row" },
                    field('Числовой показатель', React.createElement("select", { value: this.state.limitColumn, onChange: (e) => this.setState({ limitColumn: e.target.value, limitPreview: null }) },
                        React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435"),
                        this.state.table.columns.filter(c => { var _a; return (_a = a.columns.find((x) => x.name === c)) === null || _a === void 0 ? void 0 : _a.dtype.match(/int|float/); }).map(c => React.createElement("option", { key: c }, c)))),
                    field('Минимум', React.createElement("input", { value: this.state.limitLow, placeholder: "0", onChange: (e) => this.setState({ limitLow: e.target.value, limitPreview: null }) })),
                    field('Максимум', React.createElement("input", { value: this.state.limitHigh, placeholder: "100", onChange: (e) => this.setState({ limitHigh: e.target.value, limitPreview: null }) })),
                    React.createElement("button", { className: "btn secondary", disabled: !this.state.limitColumn, onClick: () => this.previewLimit() }, "\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C"),
                    this.state.limitPreview ? React.createElement("button", { className: "btn primary", disabled: !this.state.limitPreview.total, onClick: () => this.applyLimit() }, "\u041F\u043E\u0434\u0442\u0432\u0435\u0440\u0434\u0438\u0442\u044C") : null,
                    this.state.limitPreview ? React.createElement("span", { className: "result-hint" },
                        "\u041D\u0430\u0440\u0443\u0448\u0435\u043D\u0438\u0439: ",
                        this.state.limitPreview.total) : null), 'Значения за пределами будут помечены как пропущенные — только после подтверждения'))));
    }
    renderGroups() {
        const s = this.state, t = s.table;
        if (!t)
            return this.noDataset();
        return React.createElement("div", null,
            this.datasetPicker(),
            React.createElement("div", { className: "two-cols left-wide" },
                React.createElement("section", { className: "panel" },
                    React.createElement("header", { className: "panel-head" },
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u041D\u043E\u0432\u0430\u044F \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u0442\u0435\u043B\u044C\u0441\u043A\u0430\u044F \u0433\u0440\u0443\u043F\u043F\u0430"),
                            React.createElement("p", null, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u0435 \u043F\u0440\u0430\u0432\u0438\u043B\u043E \u043E\u0442\u0431\u043E\u0440\u0430, \u0430 \u043D\u0435 \u043A\u043E\u043F\u0438\u044E \u0442\u0430\u0431\u043B\u0438\u0446\u044B"))),
                    React.createElement("div", { className: "form-grid" },
                        field('Название группы', React.createElement("input", { value: s.groupName, placeholder: "\u041D\u0430\u043F\u0440\u0438\u043C\u0435\u0440, \u043E\u0431\u0441\u043B\u0435\u0434\u0443\u0435\u043C\u044B\u0435 \u0441\u0442\u0430\u0440\u0448\u0435 60", onChange: (e) => this.setState({ groupName: e.target.value }) })),
                        field('Столбец условия', React.createElement("select", { value: s.groupColumn, onChange: (e) => this.setState({ groupColumn: e.target.value }) }, t.columns.map(c => React.createElement("option", { key: c }, c)))),
                        field('Значение равно', React.createElement("input", { value: s.groupValue, onChange: (e) => this.setState({ groupValue: e.target.value, groupPreview: null }), placeholder: "\u0422\u043E\u0447\u043D\u043E\u0435 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0435" }), 'Пропуски не включаются автоматически.'),
                        s.groupConditions.length ? field('Объединять условия', React.createElement("select", { value: s.groupJoin, onChange: (e) => this.setState({ groupJoin: e.target.value, groupPreview: null }) },
                            React.createElement("option", { value: "and" }, "\u0412\u0441\u0435 \u0443\u0441\u043B\u043E\u0432\u0438\u044F (\u0418)"),
                            React.createElement("option", { value: "or" }, "\u041B\u044E\u0431\u043E\u0435 \u0443\u0441\u043B\u043E\u0432\u0438\u0435 (\u0418\u041B\u0418)"))) : null,
                        s.groupConditions.map((c, i) => React.createElement("div", { key: i, className: "condition-row" },
                            field('Доп. столбец', React.createElement("select", { value: c.column, onChange: (e) => { var _a; (_a = e.persist) === null || _a === void 0 ? void 0 : _a.call(e); this.setState(v => ({ groupConditions: v.groupConditions.map((x, j) => j === i ? { ...x, column: e.target.value } : x), groupPreview: null })); } }, t.columns.map(col => React.createElement("option", { key: col }, col)))),
                            field('Оператор', React.createElement("select", { value: c.operator, onChange: (e) => { var _a; (_a = e.persist) === null || _a === void 0 ? void 0 : _a.call(e); this.setState(v => ({ groupConditions: v.groupConditions.map((x, j) => j === i ? { ...x, operator: e.target.value } : x), groupPreview: null })); } },
                                React.createElement("option", { value: "eq" }, "\u0420\u0430\u0432\u043D\u043E"),
                                React.createElement("option", { value: "ne" }, "\u041D\u0435 \u0440\u0430\u0432\u043D\u043E"),
                                React.createElement("option", { value: "contains" }, "\u0421\u043E\u0434\u0435\u0440\u0436\u0438\u0442"),
                                React.createElement("option", { value: "between" }, "\u0414\u0438\u0430\u043F\u0430\u0437\u043E\u043D"),
                                React.createElement("option", { value: "missing" }, "\u041F\u0443\u0441\u0442\u043E"),
                                React.createElement("option", { value: "filled" }, "\u0417\u0430\u043F\u043E\u043B\u043D\u0435\u043D\u043E"))),
                            c.operator === 'between' ? React.createElement("div", { className: "condition-limits" },
                                React.createElement("input", { "aria-label": 'От ' + (i + 1), placeholder: "\u041E\u0442", value: c.lower, onChange: (e) => { var _a; (_a = e.persist) === null || _a === void 0 ? void 0 : _a.call(e); this.setState(v => ({ groupConditions: v.groupConditions.map((x, j) => j === i ? { ...x, lower: e.target.value } : x), groupPreview: null })); } }),
                                React.createElement("input", { "aria-label": 'До ' + (i + 1), placeholder: "\u0414\u043E", value: c.upper, onChange: (e) => { var _a; (_a = e.persist) === null || _a === void 0 ? void 0 : _a.call(e); this.setState(v => ({ groupConditions: v.groupConditions.map((x, j) => j === i ? { ...x, upper: e.target.value } : x), groupPreview: null })); } })) : ['missing', 'filled'].includes(c.operator) ? null : field('Значение', React.createElement("input", { value: c.value, onChange: (e) => { var _a; (_a = e.persist) === null || _a === void 0 ? void 0 : _a.call(e); this.setState(v => ({ groupConditions: v.groupConditions.map((x, j) => j === i ? { ...x, value: e.target.value } : x), groupPreview: null })); } })),
                            React.createElement("button", { className: "icon-btn", "aria-label": 'Удалить условие ' + (i + 1), onClick: () => this.setState(v => ({ groupConditions: v.groupConditions.filter((_, j) => j !== i), groupPreview: null })) },
                                React.createElement(I, { n: "close" })))),
                        React.createElement("button", { className: "btn subtle", disabled: s.groupConditions.length >= 8, onClick: () => this.setState(v => ({ groupConditions: [...v.groupConditions, { column: t.columns[0], operator: 'eq', value: '', lower: '', upper: '' }], groupPreview: null })) },
                            React.createElement(I, { n: "plus", size: 15 }),
                            " \u0414\u043E\u0431\u0430\u0432\u0438\u0442\u044C \u0443\u0441\u043B\u043E\u0432\u0438\u0435")),
                    React.createElement("div", { className: "form-actions" },
                        React.createElement("button", { className: "btn secondary", onClick: () => this.previewGroup() }, "\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u0441\u043E\u0441\u0442\u0430\u0432"),
                        React.createElement("button", { className: "btn primary", disabled: !s.groupName.trim(), onClick: () => this.saveGroup() }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u0433\u0440\u0443\u043F\u043F\u0443")),
                    s.groupPreview ? React.createElement("div", { className: "result-strip" },
                        React.createElement(I, { n: "groups" }),
                        " \u041F\u043E\u0434 \u043F\u0440\u0430\u0432\u0438\u043B\u043E \u043F\u043E\u0434\u0445\u043E\u0434\u044F\u0442 ",
                        React.createElement("strong", null,
                            s.groupPreview.count,
                            " \u0438\u0437 ",
                            s.groupPreview.total),
                        " \u043D\u0430\u0431\u043B\u044E\u0434\u0435\u043D\u0438\u0439.") : null),
                card('Библиотека групп', s.groups.length ? s.groups.map(g => React.createElement("div", { className: "library-row", key: g.id },
                    React.createElement("div", null,
                        React.createElement("strong", null, g.spec.name),
                        React.createElement("small", null,
                            "\u0412\u0435\u0440\u0441\u0438\u044F ",
                            g.source_version,
                            " \u00B7 ",
                            g.spec.source === 'conditions' ? 'По условиям' : 'Ручной выбор')),
                    g.source_version !== t.dataset.current_version ? chip('Проверить', 'warning') : chip('Актуальна', 'teal'),
                    React.createElement("button", { className: "icon-btn", title: "\u0423\u0434\u0430\u043B\u0438\u0442\u044C \u0433\u0440\u0443\u043F\u043F\u0443", onClick: async () => { await this.work(() => api(u(s.projectId, s.datasetId) + '/groups/' + g.id, 'DELETE')); await this.refreshDataset(); } },
                        React.createElement(I, { n: "close", size: 15 })))) : React.createElement("div", { className: "panel-empty" }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0451\u043D\u043D\u044B\u0445 \u0433\u0440\u0443\u043F\u043F \u043F\u043E\u043A\u0430 \u043D\u0435\u0442"))));
    }
    renderStudies() {
        const s = this.state, t = s.table;
        if (!t)
            return this.noDataset();
        return React.createElement("div", null,
            this.datasetPicker(),
            React.createElement("div", { className: "two-cols left-wide" },
                React.createElement("section", { className: "panel" },
                    React.createElement("header", { className: "panel-head" },
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u041D\u043E\u0432\u0430\u044F \u0433\u0438\u043F\u043E\u0442\u0435\u0437\u0430"),
                            React.createElement("p", null, "\u0418\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u0442\u0435\u043B\u044C\u0441\u043A\u0438\u0439 \u0432\u043E\u043F\u0440\u043E\u0441 \u0438 \u0434\u0438\u0437\u0430\u0439\u043D \u0441\u043E\u0445\u0440\u0430\u043D\u044F\u044E\u0442\u0441\u044F \u043E\u0442\u0434\u0435\u043B\u044C\u043D\u043E \u043E\u0442 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u043E\u0432"))),
                    React.createElement("div", { className: "form-grid" },
                        field('Название', React.createElement("input", { value: s.studyName, onChange: (e) => this.setState({ studyName: e.target.value }), placeholder: "\u0412\u043B\u0438\u044F\u043D\u0438\u0435 \u0443\u0441\u0442\u0430\u043D\u043E\u0432\u043A\u0438 \u0441\u0442\u043E\u043F" })),
                        field('Исследовательский вопрос', React.createElement("textarea", { rows: 3, value: s.studyQuestion, onChange: (e) => this.setState({ studyQuestion: e.target.value }), placeholder: "\u0420\u0430\u0437\u043B\u0438\u0447\u0430\u044E\u0442\u0441\u044F \u043B\u0438 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0438 \u0434\u0432\u0443\u0445 \u0433\u0440\u0443\u043F\u043F?" })),
                        field('Гипотеза', React.createElement("textarea", { rows: 3, value: s.studyHypothesis, onChange: (e) => this.setState({ studyHypothesis: e.target.value }), placeholder: "\u041F\u0440\u0435\u0434\u043F\u043E\u043B\u0430\u0433\u0430\u0435\u0442\u0441\u044F, \u0447\u0442\u043E\u2026" })),
                        field('Дизайн исследования', React.createElement("select", { value: s.studyDesign, onChange: (e) => this.setState({ studyDesign: e.target.value }) },
                            React.createElement("option", { value: "exploratory" }, "\u0420\u0430\u0437\u0432\u0435\u0434\u043E\u0447\u043D\u044B\u0439 \u0430\u043D\u0430\u043B\u0438\u0437"),
                            React.createElement("option", { value: "independent" }, "\u041D\u0435\u0437\u0430\u0432\u0438\u0441\u0438\u043C\u044B\u0435 \u043D\u0430\u0431\u043B\u044E\u0434\u0435\u043D\u0438\u044F"),
                            React.createElement("option", { value: "paired" }, "\u041F\u0430\u0440\u043D\u044B\u0435 \u0438\u0437\u043C\u0435\u0440\u0435\u043D\u0438\u044F"),
                            React.createElement("option", { value: "repeated" }, "\u041F\u043E\u0432\u0442\u043E\u0440\u043D\u044B\u0435 \u0438\u0437\u043C\u0435\u0440\u0435\u043D\u0438\u044F"))),
                        React.createElement("div", { className: "link-picker" },
                            React.createElement("strong", null, "\u0421\u0432\u044F\u0437\u0430\u0442\u044C \u0441 \u043C\u0430\u0442\u0435\u0440\u0438\u0430\u043B\u0430\u043C\u0438 \u0442\u0435\u043A\u0443\u0449\u0435\u0439 \u0432\u0435\u0440\u0441\u0438\u0438"),
                            React.createElement("small", null, "\u0421\u043E\u0445\u0440\u0430\u043D\u0451\u043D\u043D\u0430\u044F \u0433\u0438\u043F\u043E\u0442\u0435\u0437\u0430 \u0431\u0443\u0434\u0435\u0442 \u0437\u043D\u0430\u0442\u044C, \u043A\u0430\u043A\u0438\u0435 \u0433\u0440\u0443\u043F\u043F\u044B \u0438 \u0440\u0430\u0441\u0447\u0451\u0442\u044B \u0438\u0441\u043F\u043E\u043B\u044C\u0437\u043E\u0432\u0430\u043D\u044B."),
                            s.groups.filter(g => g.source_version === t.dataset.current_version).map(g => React.createElement("label", { key: g.id },
                                React.createElement("input", { type: "checkbox", checked: s.studyGroupIds.includes(g.id), onChange: (e) => { var _a; (_a = e.persist) === null || _a === void 0 ? void 0 : _a.call(e); this.setState(v => ({ studyGroupIds: e.target.checked ? [...v.studyGroupIds, g.id] : v.studyGroupIds.filter(x => x !== g.id) })); } }),
                                " \u0413\u0440\u0443\u043F\u043F\u0430: ",
                                g.spec.name)),
                            s.reports.filter(r => r.source_version === t.dataset.current_version).map(r => React.createElement("label", { key: r.id },
                                React.createElement("input", { type: "checkbox", checked: s.studyReportIds.includes(r.id), onChange: (e) => { var _a; (_a = e.persist) === null || _a === void 0 ? void 0 : _a.call(e); this.setState(v => ({ studyReportIds: e.target.checked ? [...v.studyReportIds, r.id] : v.studyReportIds.filter(x => x !== r.id) })); } }),
                                " \u0420\u0430\u0441\u0447\u0451\u0442: ",
                                r.title)),
                            !s.groups.length && !s.reports.length ? React.createElement("small", null, "\u0412 \u044D\u0442\u043E\u043C \u043D\u0430\u0431\u043E\u0440\u0435 \u043F\u043E\u043A\u0430 \u043D\u0435\u0442 \u0433\u0440\u0443\u043F\u043F \u0438\u043B\u0438 \u0440\u0430\u0441\u0447\u0451\u0442\u043E\u0432.") : null)),
                    React.createElement("div", { className: "form-actions" },
                        React.createElement("button", { className: "btn primary", disabled: !s.studyName.trim() || !s.studyQuestion.trim(), onClick: () => this.saveStudy() }, "\u0421\u043E\u0437\u0434\u0430\u0442\u044C \u043A\u0430\u0440\u0442\u043E\u0447\u043A\u0443"))),
                card('Карточки исследований', s.studies.length ? s.studies.map(st => { var _a, _b; return React.createElement("div", { className: "study-card", key: st.id },
                    React.createElement("div", { className: "row-between" },
                        React.createElement("span", { className: "eyebrow" },
                            "\u0420\u0415\u0412\u0418\u0417\u0418\u042F ",
                            st.revision),
                        st.stale ? chip('Требует проверки', 'warning') : chip('Актуально', 'teal')),
                    React.createElement("h4", null, st.spec.name),
                    React.createElement("p", null, st.spec.question),
                    React.createElement("div", { className: "study-meta" },
                        "\u0414\u0438\u0437\u0430\u0439\u043D: ",
                        st.spec.design,
                        " \u00B7 \u0412\u0435\u0440\u0441\u0438\u044F \u0434\u0430\u043D\u043D\u044B\u0445 ",
                        st.source_version,
                        " \u00B7 \u0413\u0440\u0443\u043F\u043F: ",
                        ((_a = st.spec.group_ids) === null || _a === void 0 ? void 0 : _a.length) || 0,
                        " \u00B7 \u0420\u0430\u0441\u0447\u0451\u0442\u043E\u0432: ",
                        ((_b = st.spec.report_ids) === null || _b === void 0 ? void 0 : _b.length) || 0)); }) : React.createElement("div", { className: "panel-empty" }, "\u0418\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u044F \u0435\u0449\u0451 \u043D\u0435 \u0441\u043E\u0437\u0434\u0430\u043D\u044B"))));
    }
    renderAnalysis() {
        var _a, _b;
        const s = this.state, t = s.table;
        if (!t)
            return this.noDataset();
        const p = s.analysisPreview;
        return React.createElement("div", null,
            this.datasetPicker(),
            React.createElement("div", { className: "analysis-grid" },
                React.createElement("section", { className: "panel config-panel" },
                    React.createElement("header", { className: "panel-head" },
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u041D\u0430\u0441\u0442\u0440\u043E\u0439\u043A\u0430 \u0430\u043D\u0430\u043B\u0438\u0437\u0430"),
                            React.createElement("p", null, "\u0420\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442 \u0432\u044B\u0447\u0438\u0441\u043B\u044F\u0435\u0442\u0441\u044F Python-\u044F\u0434\u0440\u043E\u043C"))),
                    field('Переменная X', React.createElement("select", { value: s.analysisColumns[0] || '', onChange: (e) => this.setState({ analysisColumns: [e.target.value, s.analysisColumns[1]].filter(Boolean), analysisPreview: null }) },
                        React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0440\u0430\u0442\u044C"),
                        t.columns.map(c => { var _a, _b, _c; return React.createElement("option", { key: c, value: c },
                            c,
                            ((_c = (_b = (_a = s.audit) === null || _a === void 0 ? void 0 : _a.columns) === null || _b === void 0 ? void 0 : _b.find((x) => x.name === c)) === null || _c === void 0 ? void 0 : _c.identifier_warning) ? " · возможный ID" : ""); }))),
                    field('Переменная Y', React.createElement("select", { value: s.analysisColumns[1] || '', onChange: (e) => this.setState({ analysisColumns: [s.analysisColumns[0], e.target.value].filter(Boolean), analysisPreview: null }) },
                        React.createElement("option", { value: "" }, "\u041D\u0435 \u0432\u044B\u0431\u0440\u0430\u043D\u0430"),
                        t.columns.filter(c => c !== s.analysisColumns[0]).map(c => React.createElement("option", { key: c, value: c }, c))), 'Для одномерного анализа оставьте поле пустым.'),
                    React.createElement("label", { className: "toggle-line" },
                        React.createElement("input", { type: "checkbox", checked: s.analysisPaired, onChange: (e) => this.setState({ analysisPaired: e.target.checked, analysisPreview: null }) }),
                        " \u041F\u0430\u0440\u043D\u044B\u0435 \u043D\u0430\u0431\u043B\u044E\u0434\u0435\u043D\u0438\u044F (\u0442\u043E\u043B\u044C\u043A\u043E \u0434\u0432\u0430 \u0447\u0438\u0441\u043B\u043E\u0432\u044B\u0445 \u0441\u0442\u043E\u043B\u0431\u0446\u0430)"),
                    React.createElement("label", { className: "toggle-line" },
                        React.createElement("input", { type: "checkbox", checked: s.analysisAllowIdentifiers, onChange: (e) => this.setState({ analysisAllowIdentifiers: e.target.checked, analysisPreview: null }) }),
                        " \u0420\u0430\u0437\u0440\u0435\u0448\u0438\u0442\u044C \u0430\u043D\u0430\u043B\u0438\u0437 \u043A\u043E\u0434\u043E\u0432/\u0438\u0434\u0435\u043D\u0442\u0438\u0444\u0438\u043A\u0430\u0442\u043E\u0440\u043E\u0432 (\u0434\u043B\u044F \u0441\u043F\u0435\u0446\u0438\u0430\u043B\u044C\u043D\u044B\u0445 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u0439)"),
                    field('Тип визуализации', React.createElement("select", { value: s.analysisChart, onChange: (e) => this.setState({ analysisChart: e.target.value }) },
                        React.createElement("option", { value: "scatter" }, "\u0414\u0438\u0430\u0433\u0440\u0430\u043C\u043C\u0430 \u0440\u0430\u0441\u0441\u0435\u044F\u043D\u0438\u044F"),
                        React.createElement("option", { value: "hist" }, "\u0413\u0438\u0441\u0442\u043E\u0433\u0440\u0430\u043C\u043C\u0430"))),
                    React.createElement("button", { className: "btn primary full", disabled: s.busy || !s.analysisColumns.length, onClick: () => this.previewAnalysis() },
                        React.createElement(I, { n: "analysis", size: 17 }),
                        " \u0412\u044B\u043F\u043E\u043B\u043D\u0438\u0442\u044C \u0430\u043D\u0430\u043B\u0438\u0437"),
                    p ? React.createElement("div", { className: "saved-form" },
                        field('Название результата', React.createElement("input", { value: s.analysisTitle, onChange: (e) => this.setState({ analysisTitle: e.target.value }) })),
                        React.createElement("button", { className: "btn secondary full", onClick: () => this.saveAnalysis() },
                            React.createElement(I, { n: "plus", size: 16 }),
                            " \u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u0440\u0430\u0441\u0447\u0451\u0442")) : null),
                React.createElement("div", { className: "analysis-content" },
                    React.createElement("section", { className: "panel chart-panel" },
                        React.createElement("header", { className: "panel-head" },
                            React.createElement("div", null,
                                React.createElement("h3", null, "\u0412\u0438\u0437\u0443\u0430\u043B\u0438\u0437\u0430\u0446\u0438\u044F \u0434\u0430\u043D\u043D\u044B\u0445"),
                                React.createElement("p", null, p ? `Полных наблюдений: ${p.n}` : 'Выберите переменные и запустите расчёт')),
                            p ? chip('Рассчитано · v' + p.version, 'teal') : null),
                        p ? React.createElement(MiniChart, { rows: p.sample, cols: p.columns, kind: s.analysisChart }) : React.createElement("div", { className: "chart-placeholder" },
                            React.createElement(I, { n: "analysis", size: 40 }),
                            React.createElement("strong", null, "\u0417\u0434\u0435\u0441\u044C \u043F\u043E\u044F\u0432\u0438\u0442\u0441\u044F \u0433\u0440\u0430\u0444\u0438\u043A"),
                            React.createElement("span", null, "\u0412\u044B\u043F\u043E\u043B\u043D\u0438\u0442\u0435 \u0430\u043D\u0430\u043B\u0438\u0437 \u0434\u043B\u044F \u0432\u0438\u0437\u0443\u0430\u043B\u0438\u0437\u0430\u0446\u0438\u0438 \u0438 \u0441\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u0447\u0435\u0441\u043A\u043E\u0433\u043E \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u0430"))),
                    p ? card('Статистический результат', React.createElement("div", null,
                        React.createElement("div", { className: "stats-cards" },
                            React.createElement("div", null,
                                React.createElement("small", null, "\u041C\u0435\u0442\u043E\u0434"),
                                React.createElement("strong", null, p.result.name)),
                            React.createElement("div", null,
                                React.createElement("small", null, "p-\u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0435"),
                                React.createElement("strong", null, pFmt(p.result.p))),
                            React.createElement("div", null,
                                React.createElement("small", null, "\u0420\u0430\u0437\u043C\u0435\u0440 \u044D\u0444\u0444\u0435\u043A\u0442\u0430"),
                                React.createElement("strong", null, fmt(p.result.effect)))),
                        React.createElement("div", { className: "note-strip" },
                            React.createElement(I, { n: "studies" }),
                            React.createElement("div", null,
                                React.createElement("strong", null, "\u0418\u043D\u0442\u0435\u0440\u043F\u0440\u0435\u0442\u0430\u0446\u0438\u044F \u043C\u0435\u0442\u043E\u0434\u0430"),
                                React.createElement("span", null, p.result.method_text || ((_a = p.result.why) === null || _a === void 0 ? void 0 : _a.join(' ')) || 'Дополнительная интерпретация не задана'))),
                        ((_b = p.result.warnings) === null || _b === void 0 ? void 0 : _b.length) ? React.createElement("div", { className: "warnings" }, p.result.warnings.map((w, i) => React.createElement("p", { key: i },
                            React.createElement(I, { n: "alert", size: 15 }),
                            w))) : null)) : null)));
    }
    renderPathology() {
        const s = this.state, t = s.table, a = s.audit;
        if (!t || !a)
            return this.noDataset();
        const pathcols = a.columns.filter((c) => !c.identifier_warning && c.unique <= 8 && c.unique >= 2).map((c) => c.name);
        const outcomes = a.columns.filter((c) => /int|float/i.test(c.dtype) && !c.identifier_warning).map((c) => c.name);
        const p = s.pathologyPreview;
        return React.createElement("div", null,
            this.datasetPicker(),
            React.createElement("div", { className: "two-cols left-wide" },
                React.createElement("section", { className: "panel" },
                    React.createElement("header", { className: "panel-head" },
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u041C\u0430\u0441\u0441\u043E\u0432\u044B\u0439 \u0430\u043D\u0430\u043B\u0438\u0437 \u0431\u0438\u043D\u0430\u0440\u043D\u044B\u0445 \u043F\u0440\u0438\u0437\u043D\u0430\u043A\u043E\u0432"),
                            React.createElement("p", null, "\u0421\u0440\u0430\u0432\u043D\u0435\u043D\u0438\u0435 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0435\u0439 \u0443 \u0443\u0447\u0430\u0441\u0442\u043D\u0438\u043A\u043E\u0432 \u0441 \u043F\u0440\u0438\u0437\u043D\u0430\u043A\u043E\u043C \u0438 \u0431\u0435\u0437 \u043D\u0435\u0433\u043E"))),
                    React.createElement("div", { className: "form-grid" },
                        React.createElement("div", { className: "link-picker" },
                            React.createElement("strong", null, "\u041F\u0440\u0438\u0437\u043D\u0430\u043A\u0438 \u043F\u0430\u0442\u043E\u043B\u043E\u0433\u0438\u0438"),
                            React.createElement("small", null, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u0441\u0442\u043E\u043B\u0431\u0446\u044B \u0441 \u043A\u043E\u0434\u0438\u0440\u043E\u0432\u043A\u043E\u0439 0/1 \u043B\u0438\u0431\u043E \u00AB\u0434\u0430/\u043D\u0435\u0442\u00BB."),
                            pathcols.map((c) => React.createElement("label", { key: c },
                                React.createElement("input", { type: "checkbox", checked: s.pathologyColumns.includes(c), onChange: (e) => { var _a; (_a = e.persist) === null || _a === void 0 ? void 0 : _a.call(e); this.setState(v => ({ pathologyColumns: e.target.checked ? [...v.pathologyColumns, c] : v.pathologyColumns.filter(x => x !== c), pathologyPreview: null })); } }),
                                c))),
                        React.createElement("div", { className: "link-picker" },
                            React.createElement("strong", null, "\u0427\u0438\u0441\u043B\u043E\u0432\u044B\u0435 \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u0438"),
                            React.createElement("small", null, "\u0418\u0441\u043F\u043E\u043B\u044C\u0437\u0443\u0439\u0442\u0435 \u043D\u0435\u043F\u0440\u0435\u0440\u044B\u0432\u043D\u044B\u0435 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u044B \u043E\u0431\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u0439, \u043D\u0435 ID \u0443\u0447\u0430\u0441\u0442\u043D\u0438\u043A\u043E\u0432."),
                            outcomes.map((c) => React.createElement("label", { key: c },
                                React.createElement("input", { type: "checkbox", checked: s.pathologyOutcomes.includes(c), onChange: (e) => { var _a; (_a = e.persist) === null || _a === void 0 ? void 0 : _a.call(e); this.setState(v => ({ pathologyOutcomes: e.target.checked ? [...v.pathologyOutcomes, c] : v.pathologyOutcomes.filter(x => x !== c), pathologyPreview: null })); } }),
                                c))),
                        field('Минимум наблюдений в каждой группе', React.createElement("input", { type: "number", min: "5", max: "100", value: s.pathologyMinGroup, onChange: (e) => this.setState({ pathologyMinGroup: Number(e.target.value), pathologyPreview: null }) }))),
                    React.createElement("div", { className: "form-actions" },
                        React.createElement("button", { className: "btn primary", disabled: !s.pathologyColumns.length || !s.pathologyOutcomes.length || s.busy, onClick: () => this.previewPathology() }, "\u0412\u044B\u043F\u043E\u043B\u043D\u0438\u0442\u044C \u043C\u0430\u0441\u0441\u043E\u0432\u043E\u0435 \u0441\u0440\u0430\u0432\u043D\u0435\u043D\u0438\u0435")),
                    React.createElement("div", { className: "note-strip" },
                        React.createElement(I, { n: "alert" }),
                        React.createElement("span", null, "\u042D\u0442\u043E\u0442 \u0430\u043D\u0430\u043B\u0438\u0437 \u043F\u043E\u043A\u0430\u0437\u044B\u0432\u0430\u0435\u0442 \u0430\u0441\u0441\u043E\u0446\u0438\u0430\u0446\u0438\u0438, \u0430 \u043D\u0435 \u043F\u0440\u0438\u0447\u0438\u043D\u044B. \u0414\u043B\u044F \u043F\u043E\u0432\u0442\u043E\u0440\u043D\u044B\u0445 \u0438\u0437\u043C\u0435\u0440\u0435\u043D\u0438\u0439 \u0438\u0441\u043F\u043E\u043B\u044C\u0437\u0443\u0439\u0442\u0435 \u043E\u0442\u0434\u0435\u043B\u044C\u043D\u044B\u0435 \u043C\u0435\u0442\u043E\u0434\u044B. \u0417\u043D\u0430\u0447\u0438\u043C\u043E\u0441\u0442\u044C \u043A\u043E\u0440\u0440\u0435\u043A\u0442\u0438\u0440\u0443\u0435\u0442\u0441\u044F \u043F\u043E \u0411\u0435\u043D\u0434\u0436\u0430\u043C\u0438\u043D\u0438\u2013\u0425\u043E\u0445\u0431\u0435\u0440\u0433\u0443."))),
                React.createElement("section", { className: "panel" },
                    React.createElement("header", { className: "panel-head" },
                        React.createElement("div", null,
                            React.createElement("h3", null, "\u0420\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u044B \u0438 \u043F\u0440\u043E\u0432\u0435\u0440\u043A\u0430 \u043A\u043E\u0434\u0438\u0440\u043E\u0432\u043E\u043A"),
                            React.createElement("p", null, p ? `${p.comparisons} проверок; версия ${p.version}` : 'Выберите признаки и выполните анализ'))),
                    p ? React.createElement("div", null,
                        React.createElement("div", { className: "data-scroll" },
                            React.createElement("table", { className: "data-table" },
                                React.createElement("thead", null,
                                    React.createElement("tr", null,
                                        React.createElement("th", null, "\u041F\u0440\u0438\u0437\u043D\u0430\u043A"),
                                        React.createElement("th", null, "\u0415\u0441\u0442\u044C"),
                                        React.createElement("th", null, "\u041D\u0435\u0442"),
                                        React.createElement("th", null, "\u0421\u0442\u0430\u0442\u0443\u0441"))),
                                React.createElement("tbody", null, p.encoding.map((r, i) => React.createElement("tr", { key: i },
                                    React.createElement("td", null, r['Признак']),
                                    React.createElement("td", null, r['Есть']),
                                    React.createElement("td", null, r['Нет']),
                                    React.createElement("td", null, r['Статус'])))))),
                        React.createElement("div", { className: "data-scroll" },
                            React.createElement("table", { className: "data-table" },
                                React.createElement("thead", null,
                                    React.createElement("tr", null, ['Патология', 'Показатель', 'n+', 'n−', 'Разница средних', 'p', 'p (BH)', 'Предупреждение'].map(x => React.createElement("th", { key: x }, x)))),
                                React.createElement("tbody", null, p.results.slice(0, 250).map((r, i) => React.createElement("tr", { key: i }, ['Патология', 'Показатель', 'n+', 'n−', 'Разница средних', 'p', 'p (BH)', 'Предупреждение'].map(x => React.createElement("td", { key: x }, fmt(r[x])))))))),
                        React.createElement("div", { className: "form-actions" },
                            React.createElement("button", { className: "btn primary", onClick: () => this.savePathology() }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u0432 \u043E\u0442\u0447\u0451\u0442\u044B"))) : React.createElement("div", { className: "panel-empty" }, "\u0417\u0434\u0435\u0441\u044C \u043F\u043E\u044F\u0432\u044F\u0442\u0441\u044F \u043E\u043F\u0438\u0441\u0430\u0442\u0435\u043B\u044C\u043D\u0430\u044F \u0441\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u043A\u0430 \u0438 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u044B \u0442\u0435\u0441\u0442\u043E\u0432."))));
    }
    renderMatching() {
        const s = this.state;
        if (s.datasets.length < 2)
            return React.createElement("div", { className: "empty-card" },
                React.createElement("div", { className: "empty-icon" },
                    React.createElement(I, { n: "matching", size: 29 })),
                React.createElement("h2", null, "\u0414\u043B\u044F \u043E\u0431\u044A\u0435\u0434\u0438\u043D\u0435\u043D\u0438\u044F \u043D\u0443\u0436\u043D\u044B \u0434\u0432\u0435 \u0442\u0430\u0431\u043B\u0438\u0446\u044B"),
                React.createElement("p", null, "\u0417\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u0435 \u043D\u0435 \u043C\u0435\u043D\u0435\u0435 \u0434\u0432\u0443\u0445 \u0438\u0441\u0442\u043E\u0447\u043D\u0438\u043A\u043E\u0432 \u0432 \u043F\u0440\u043E\u0435\u043A\u0442."),
                React.createElement("button", { className: "btn primary", onClick: () => this.navigate('data') }, "\u041E\u0442\u043A\u0440\u044B\u0442\u044C \u0434\u0430\u043D\u043D\u044B\u0435"));
        const l = s.datasets.find(d => d.id === s.matchLeft) || s.datasets[0], r = s.datasets.find(d => d.id === s.matchRight && d.id !== l.id) || s.datasets.find(d => d.id !== l.id);
        const found = s.matchCandidates, chosen = s.matchSelected;
        return React.createElement("div", null,
            React.createElement("div", { className: "stepper" },
                React.createElement("span", { className: "active" },
                    "01 ",
                    React.createElement("strong", null, "\u0418\u0441\u0442\u043E\u0447\u043D\u0438\u043A\u0438")),
                React.createElement("span", { className: found.length ? 'active' : '' },
                    "02 ",
                    React.createElement("strong", null, "\u041A\u0430\u043D\u0434\u0438\u0434\u0430\u0442\u044B")),
                React.createElement("span", { className: chosen.length ? 'active' : '' },
                    "03 ",
                    React.createElement("strong", null, "\u041F\u0440\u043E\u0432\u0435\u0440\u043A\u0430")),
                React.createElement("span", { className: s.matchPreview ? 'active' : '' },
                    "04 ",
                    React.createElement("strong", null, "\u0421\u043E\u0445\u0440\u0430\u043D\u0435\u043D\u0438\u0435"))),
            card('1. Выберите источники и правила сопоставления', React.createElement("div", null,
                React.createElement("div", { className: "form-grid two" },
                    field('Таблица слева', React.createElement("select", { value: l === null || l === void 0 ? void 0 : l.id, onChange: (e) => this.setState({ matchLeft: e.target.value, matchLeftField: '', matchCandidates: [], matchSelected: [], matchPreview: null }) }, s.datasets.map(d => React.createElement("option", { key: d.id, value: d.id },
                        d.name,
                        " \u00B7 v",
                        d.current_version)))),
                    field('Таблица справа', React.createElement("select", { value: r === null || r === void 0 ? void 0 : r.id, onChange: (e) => this.setState({ matchRight: e.target.value, matchRightField: '', matchCandidates: [], matchSelected: [], matchPreview: null }) }, s.datasets.filter(d => d.id !== (l === null || l === void 0 ? void 0 : l.id)).map(d => React.createElement("option", { key: d.id, value: d.id },
                        d.name,
                        " \u00B7 v",
                        d.current_version)))),
                    field('Столбец слева', React.createElement("input", { placeholder: "\u041D\u0430\u043F\u0440\u0438\u043C\u0435\u0440, \u0424\u0418\u041E", value: s.matchLeftField, onChange: (e) => this.setState({ matchLeftField: e.target.value }) })),
                    field('Столбец справа', React.createElement("input", { placeholder: "\u041D\u0430\u043F\u0440\u0438\u043C\u0435\u0440, \u041F\u0430\u0446\u0438\u0435\u043D\u0442", value: s.matchRightField, onChange: (e) => this.setState({ matchRightField: e.target.value }) })),
                    field('Правило сравнения', React.createElement("select", { value: s.matchKind, onChange: (e) => this.setState({ matchKind: e.target.value }) },
                        React.createElement("option", { value: "name" }, "\u0424\u0418\u041E (\u043D\u0435\u0447\u0451\u0442\u043A\u043E)"),
                        React.createElement("option", { value: "text" }, "\u0422\u0435\u043A\u0441\u0442 (\u043D\u0435\u0447\u0451\u0442\u043A\u043E)"),
                        React.createElement("option", { value: "exact" }, "\u0422\u043E\u0447\u043D\u043E\u0435 \u0441\u043E\u0432\u043F\u0430\u0434\u0435\u043D\u0438\u0435"),
                        React.createElement("option", { value: "date" }, "\u0414\u0430\u0442\u0430"))),
                    field('Режим объединения', React.createElement("select", { value: s.matchMode, onChange: (e) => this.setState({ matchMode: e.target.value }) },
                        React.createElement("option", { value: "columns" }, "\u0414\u043E\u0431\u0430\u0432\u0438\u0442\u044C \u0441\u0442\u043E\u043B\u0431\u0446\u044B"),
                        React.createElement("option", { value: "rows" }, "\u0414\u043E\u0431\u0430\u0432\u0438\u0442\u044C \u0441\u0442\u0440\u043E\u043A\u0438"),
                        React.createElement("option", { value: "full" }, "\u041F\u043E\u043B\u043D\u043E\u0435 \u043E\u0431\u044A\u0435\u0434\u0438\u043D\u0435\u043D\u0438\u0435")))),
                React.createElement("div", { className: "cutoff-row" },
                    React.createElement("span", null,
                        "\u041C\u0438\u043D\u0438\u043C\u0430\u043B\u044C\u043D\u0430\u044F \u043F\u043E\u0445\u043E\u0436\u0435\u0441\u0442\u044C: ",
                        React.createElement("strong", null,
                            s.matchCutoff,
                            "%")),
                    React.createElement("input", { type: "range", min: "50", max: "100", value: s.matchCutoff, onChange: (e) => this.setState({ matchCutoff: Number(e.target.value) }) })),
                React.createElement("div", { className: "form-actions" },
                    React.createElement("button", { className: "btn primary", disabled: !s.matchLeftField || !s.matchRightField, onClick: () => { this.setState({ matchLeft: l.id, matchRight: r.id }, () => this.findMatches()); } },
                        "\u041D\u0430\u0439\u0442\u0438 \u0432\u043E\u0437\u043C\u043E\u0436\u043D\u044B\u0435 \u043F\u0430\u0440\u044B ",
                        React.createElement(I, { n: "arrow", size: 16 })))), 'Подтверждения остаются под контролем исследователя'),
            found.length ? card('2. Проверьте кандидатов', React.createElement("div", null,
                React.createElement("div", { className: "match-summary" },
                    React.createElement("span", null,
                        "\u041D\u0430\u0439\u0434\u0435\u043D\u043E \u043A\u0430\u043D\u0434\u0438\u0434\u0430\u0442\u043E\u0432: ",
                        React.createElement("strong", null, found.length)),
                    React.createElement("span", null,
                        "\u041F\u043E\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043D\u043E: ",
                        React.createElement("strong", null, chosen.length)),
                    React.createElement("span", null, "\u041A\u043E\u043D\u0444\u043B\u0438\u043A\u0442\u044B 1:1 \u043F\u0440\u0435\u0434\u043E\u0442\u0432\u0440\u0430\u0449\u0430\u044E\u0442\u0441\u044F \u043F\u0440\u0438 \u0432\u044B\u0431\u043E\u0440\u0435")),
                React.createElement("div", { className: "data-scroll" },
                    React.createElement("table", { className: "data-table striped" },
                        React.createElement("thead", null,
                            React.createElement("tr", null,
                                React.createElement("th", null, "\u0412\u044B\u0431\u0440\u0430\u0442\u044C"),
                                Object.keys(found[0]).map(k => React.createElement("th", { key: k }, k)))),
                        React.createElement("tbody", null, found.slice(0, 150).map((item, i) => { const key = item['Строка 1'] + ':' + item['Строка 2']; return React.createElement("tr", { key: i },
                            React.createElement("td", null,
                                React.createElement("input", { type: "checkbox", "aria-label": 'Подтвердить пару ' + key, checked: chosen.includes(key), onChange: () => this.toggleMatch(item) })),
                            Object.keys(found[0]).map(k => React.createElement("td", { key: k }, fmt(item[k])))); })))),
                React.createElement("div", { className: "form-actions" },
                    React.createElement("button", { className: "btn secondary", disabled: !chosen.length, onClick: () => this.previewMatch() },
                        "\u041F\u0440\u0435\u0434\u043F\u0440\u043E\u0441\u043C\u043E\u0442\u0440 ",
                        chosen.length,
                        " \u043F\u0430\u0440")))) : null,
            s.matchPreview ? card('3. Подтвердите итог', React.createElement("div", null,
                React.createElement("div", { className: "metrics compact" },
                    React.createElement("div", { className: "metric" },
                        React.createElement("span", null, "\u0421\u0442\u0440\u043E\u043A \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u0430"),
                        React.createElement("strong", null, s.matchPreview.rows)),
                    React.createElement("div", { className: "metric" },
                        React.createElement("span", null, "\u041D\u0435\u0441\u043E\u043F\u043E\u0441\u0442\u0430\u0432\u043B\u0435\u043D\u043E \u0441\u043B\u0435\u0432\u0430"),
                        React.createElement("strong", null, s.matchPreview.left_unmatched)),
                    React.createElement("div", { className: "metric" },
                        React.createElement("span", null, "\u041D\u0435\u0441\u043E\u043F\u043E\u0441\u0442\u0430\u0432\u043B\u0435\u043D\u043E \u0441\u043F\u0440\u0430\u0432\u0430"),
                        React.createElement("strong", null, s.matchPreview.right_unmatched)),
                    React.createElement("div", { className: "metric" },
                        React.createElement("span", null, "\u041A\u043E\u043D\u0444\u043B\u0438\u043A\u0442\u043E\u0432 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0439"),
                        React.createElement("strong", null, s.matchPreview.conflict_count))),
                React.createElement("div", { className: "note-strip" },
                    React.createElement(I, { n: "alert" }),
                    React.createElement("div", null,
                        React.createElement("strong", null, "\u0418\u0437\u043D\u0430\u0447\u0430\u043B\u044C\u043D\u044B\u0435 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u044F \u0441\u043E\u0445\u0440\u0430\u043D\u044F\u044E\u0442\u0441\u044F"),
                        React.createElement("span", null, "\u041E\u0431\u044A\u0435\u0434\u0438\u043D\u0435\u043D\u0438\u0435 \u0441\u043E\u0437\u0434\u0430\u0441\u0442 \u043D\u043E\u0432\u0443\u044E \u0442\u0430\u0431\u043B\u0438\u0446\u0443. \u0418\u0441\u0442\u043E\u0447\u043D\u0438\u043A\u0438 \u043D\u0435 \u0431\u0443\u0434\u0443\u0442 \u043F\u0435\u0440\u0435\u0437\u0430\u043F\u0438\u0441\u0430\u043D\u044B."))),
                React.createElement("button", { className: "btn primary", onClick: () => this.commitMatch() }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u043E\u0431\u044A\u0435\u0434\u0438\u043D\u0451\u043D\u043D\u0443\u044E \u0442\u0430\u0431\u043B\u0438\u0446\u0443"))) : null);
    }
    renderReports() { const s = this.state; if (!s.table)
        return this.noDataset(); return React.createElement("div", null,
        this.datasetPicker(),
        card('Библиотека результатов', s.reports.length ? s.reports.map(r => { var _a, _b; return React.createElement("div", { className: "report-card", key: r.id },
            React.createElement("div", { className: "report-icon" },
                React.createElement(I, { n: "reports", size: 18 })),
            React.createElement("div", { className: "report-copy" },
                React.createElement("strong", null, r.title),
                React.createElement("small", null, (_a = r.text) === null || _a === void 0 ? void 0 : _a.slice(0, 230)),
                React.createElement("div", { className: "meta-row" },
                    "\u0412\u0435\u0440\u0441\u0438\u044F ",
                    r.source_version,
                    " \u00B7 ", (_b = r.created_at) === null || _b === void 0 ? void 0 :
                    _b.slice(0, 16),
                    " ",
                    r.stale ? chip('Устарел', 'warning') : chip('Актуален', 'teal'))),
            React.createElement("a", { className: "btn subtle", target: "_blank", rel: "noopener noreferrer", href: cloudDownloadUrl(u(s.projectId, s.datasetId, '/reports/' + r.id + '.html')) },
                "\u041E\u0442\u043A\u0440\u044B\u0442\u044C HTML ",
                React.createElement(I, { n: "arrow", size: 14 }))); }) : React.createElement("div", { className: "panel-empty" }, "\u041F\u043E\u043A\u0430 \u043D\u0435\u0442 \u0441\u043E\u0445\u0440\u0430\u043D\u0451\u043D\u043D\u044B\u0445 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u043E\u0432. \u0421\u043E\u0437\u0434\u0430\u0439\u0442\u0435 \u0440\u0430\u0441\u0447\u0451\u0442 \u0432 \u0440\u0430\u0437\u0434\u0435\u043B\u0435 \u00AB\u0410\u043D\u0430\u043B\u0438\u0442\u0438\u043A\u0430\u00BB.")),
        React.createElement("div", { className: "note-strip" },
            React.createElement(I, { n: "shield" }),
            React.createElement("span", null, "\u041E\u0442\u0447\u0451\u0442 \u0432\u0441\u0435\u0433\u0434\u0430 \u0441\u0441\u044B\u043B\u0430\u0435\u0442\u0441\u044F \u043D\u0430 \u043A\u043E\u043D\u043A\u0440\u0435\u0442\u043D\u0443\u044E \u0432\u0435\u0440\u0441\u0438\u044E \u0434\u0430\u043D\u043D\u044B\u0445. \u0423\u0441\u0442\u0430\u0440\u0435\u0432\u0448\u0438\u0435 \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u044B \u043D\u0435 \u0443\u0434\u0430\u043B\u044F\u044E\u0442\u0441\u044F \u0430\u0432\u0442\u043E\u043C\u0430\u0442\u0438\u0447\u0435\u0441\u043A\u0438."))); }
    renderHistory() {
        const s = this.state, t = s.table;
        if (!t)
            return this.noDataset();
        return React.createElement("div", null,
            this.datasetPicker(),
            card('История версий', React.createElement("div", { className: "history-timeline" }, s.versions.map(v => React.createElement("div", { className: "history-item", key: v.number },
                React.createElement("div", { className: "history-point" }),
                React.createElement("div", null,
                    React.createElement("div", { className: "row-between" },
                        React.createElement("strong", null,
                            "\u0412\u0435\u0440\u0441\u0438\u044F ",
                            v.number,
                            " \u00B7 ",
                            v.operation),
                        v.number === t.dataset.current_version ? chip('Текущая', 'teal') : null),
                    React.createElement("p", null,
                        v.created_at,
                        " \u00B7 ",
                        v.rows,
                        " \u0441\u0442\u0440\u043E\u043A \u00B7 ",
                        v.cols,
                        " \u0441\u0442\u043E\u043B\u0431\u0446\u043E\u0432"),
                    v.number !== t.dataset.current_version ? React.createElement("button", { className: "link-btn", onClick: async () => { if (!window.confirm('Создать новую версию из исторического снимка v' + v.number + '?'))
                            return; const r = await this.work(() => api(u(s.projectId, s.datasetId) + '/restore', 'POST', { target_version: v.number, expected_version: t.dataset.current_version }), 'Версия восстановлена как новый снимок'); if (r) {
                            await this.refreshProjects();
                            await this.refreshDataset();
                        } } }, "\u0412\u043E\u0441\u0441\u0442\u0430\u043D\u043E\u0432\u0438\u0442\u044C \u043A\u0430\u043A \u043D\u043E\u0432\u0443\u044E \u0432\u0435\u0440\u0441\u0438\u044E") : null)))), 'Исторические результаты остаются доступными'));
    }
    renderIdentity() {
        const s = this.state, t = s.table;
        if (!t)
            return this.noDataset();
        return React.createElement("div", null,
            this.datasetPicker(),
            card('Схема идентификаторов', React.createElement("div", null,
                React.createElement("div", { className: "form-grid two" },
                    field('Ключ пациента', React.createElement("select", { value: s.identPatient, onChange: (e) => this.setState({ identPatient: e.target.value, identAudit: null }) },
                        React.createElement("option", { value: "" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u043F\u043E\u043B\u0435"),
                        t.columns.map(c => React.createElement("option", { key: c }, c)))),
                    field('Ключ визита', React.createElement("select", { value: s.identVisit, onChange: (e) => this.setState({ identVisit: e.target.value, identAudit: null }) },
                        React.createElement("option", { value: "" }, "\u041D\u0435 \u0437\u0430\u0434\u0430\u043D"),
                        t.columns.filter(c => c !== s.identPatient).map(c => React.createElement("option", { key: c }, c)))),
                    field('Ключ измерения (необязательно)', React.createElement("select", { value: s.identMeasurement, onChange: (e) => this.setState({ identMeasurement: e.target.value, identAudit: null }) },
                        React.createElement("option", { value: "" }, "\u041D\u0435 \u0437\u0430\u0434\u0430\u043D"),
                        t.columns.filter(c => c !== s.identPatient && c !== s.identVisit).map(c => React.createElement("option", { key: c }, c))))),
                React.createElement("div", { className: "form-actions" },
                    React.createElement("button", { className: "btn secondary", onClick: () => this.auditIdentity() }, "\u041F\u0440\u043E\u0432\u0435\u0440\u0438\u0442\u044C \u0438\u0434\u0435\u043D\u0442\u0438\u0444\u0438\u043A\u0430\u0442\u043E\u0440\u044B"),
                    React.createElement("button", { className: "btn primary", disabled: !s.identPatient, onClick: () => this.saveIdentity() }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u0441\u0445\u0435\u043C\u0443 ID")),
                s.identity ? React.createElement("div", { className: "result-strip" },
                    s.identity.stale ? chip('Требует подтверждения', 'warning') : chip('Схема актуальна', 'teal'),
                    " \u041F\u0440\u0438\u0432\u044F\u0437\u0430\u043D\u0430 \u043A \u0432\u0435\u0440\u0441\u0438\u0438 ",
                    s.identity.source_version) : null,
                s.identAudit ? React.createElement("pre", { className: "json-panel" }, JSON.stringify(s.identAudit, null, 2)) : null), 'ФИО нельзя считать доказательством идентичности. Выбирайте проверенный ключ'));
    }
    renderVisits() {
        const s = this.state, t = s.table;
        if (!t)
            return this.noDataset();
        return React.createElement("div", null,
            this.datasetPicker(),
            !s.identity || s.identity.stale ? React.createElement("div", { className: "note-strip" },
                React.createElement(I, { n: "alert" }),
                React.createElement("div", null,
                    React.createElement("strong", null, "\u0421\u043D\u0430\u0447\u0430\u043B\u0430 \u043D\u0430\u0441\u0442\u0440\u043E\u0439\u0442\u0435 \u0438\u0434\u0435\u043D\u0442\u0438\u0444\u0438\u043A\u0430\u0442\u043E\u0440\u044B"),
                    React.createElement("span", null, "\u0414\u043B\u044F \u043F\u043E\u0432\u0442\u043E\u0440\u043D\u044B\u0445 \u0438\u0437\u043C\u0435\u0440\u0435\u043D\u0438\u0439 \u043D\u0435\u043E\u0431\u0445\u043E\u0434\u0438\u043C \u043F\u043E\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0451\u043D\u043D\u044B\u0439 \u043A\u043B\u044E\u0447 \u043F\u0430\u0446\u0438\u0435\u043D\u0442\u0430 \u0438 \u0432\u0438\u0437\u0438\u0442\u0430.")),
                React.createElement("button", { className: "btn subtle", onClick: () => this.navigate('identity') }, "\u041E\u0442\u043A\u0440\u044B\u0442\u044C ID")) : React.createElement("div", { className: "two-cols left-wide" },
                card('План повторных измерений', React.createElement("div", null,
                    field('Измеряемый показатель', React.createElement("select", { value: s.longitudinalOutcome, onChange: (e) => this.setState({ longitudinalOutcome: e.target.value, visitPreview: null }) }, t.columns.map(c => React.createElement("option", { key: c }, c)))),
                    field('Выберите два или больше визита', React.createElement("div", { className: "visits-list" }, s.visits.map(v => { const vkey = JSON.stringify(v); return React.createElement("label", { key: vkey },
                        React.createElement("input", { type: "checkbox", checked: s.visitsSelected.includes(vkey), onChange: (e) => this.setState({ visitsSelected: e.target.checked ? [...s.visitsSelected, vkey] : s.visitsSelected.filter(x => x !== vkey), visitPreview: null }) }),
                        React.createElement("span", null, v.join(' / '))); }))),
                    s.visitsSelected.length === 2 ? field('Метод сравнения', React.createElement("select", { value: s.longitudinalMethod, onChange: (e) => this.setState({ longitudinalMethod: e.target.value, visitPreview: null }) },
                        React.createElement("option", { value: "paired_t" }, "\u041F\u0430\u0440\u043D\u044B\u0439 t-\u043A\u0440\u0438\u0442\u0435\u0440\u0438\u0439"),
                        React.createElement("option", { value: "wilcoxon" }, "\u041A\u0440\u0438\u0442\u0435\u0440\u0438\u0439 \u0423\u0438\u043B\u043A\u043E\u043A\u0441\u043E\u043D\u0430"))) : null,
                    s.visitsSelected.length > 2 ? React.createElement("label", { className: "toggle-line" },
                        React.createElement("input", { type: "checkbox", checked: s.posthoc, onChange: (e) => this.setState({ posthoc: e.target.checked }) }),
                        " \u041F\u043E\u043F\u0430\u0440\u043D\u044B\u0435 \u0441\u0440\u0430\u0432\u043D\u0435\u043D\u0438\u044F \u0441 \u043F\u043E\u043F\u0440\u0430\u0432\u043A\u043E\u0439 \u0425\u043E\u043B\u043C\u0430") : null,
                    React.createElement("div", { className: "form-actions" },
                        React.createElement("button", { className: "btn secondary", disabled: s.visitsSelected.length < 2, onClick: () => this.previewVisit() }, "\u0420\u0430\u0441\u0441\u0447\u0438\u0442\u0430\u0442\u044C"),
                        s.visitPreview ? React.createElement("button", { className: "btn primary", onClick: () => this.saveVisit() }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442\u044C \u0440\u0430\u0441\u0447\u0451\u0442") : null)), 'Два визита: парные критерии. Три и более: критерий Фридмана'),
                card('Результат анализа', s.visitPreview ? React.createElement("pre", { className: "json-panel" }, JSON.stringify(s.visitPreview, null, 2)) : React.createElement("div", { className: "panel-empty" }, "\u0412\u044B\u0431\u0435\u0440\u0438\u0442\u0435 \u0432\u0438\u0437\u0438\u0442\u044B, \u0447\u0442\u043E\u0431\u044B \u0440\u0430\u0441\u0441\u0447\u0438\u0442\u0430\u0442\u044C \u0438\u0437\u043C\u0435\u043D\u0435\u043D\u0438\u044F \u043F\u043E\u043A\u0430\u0437\u0430\u0442\u0435\u043B\u044F"))),
            (s.pairedRuns.length || s.repeatedRuns.length) ? card('Сохранённые расчёты', React.createElement("div", null, [...s.pairedRuns, ...s.repeatedRuns].map(r => { var _a, _b; return React.createElement("div", { className: "library-row", key: r.id },
                React.createElement("div", null,
                    React.createElement("strong", null, ((_a = r.plan) === null || _a === void 0 ? void 0 : _a.outcome) || 'Повторные измерения'),
                    React.createElement("small", null,
                        ((_b = r.plan) === null || _b === void 0 ? void 0 : _b.method) || 'Статистическая модель',
                        " \u00B7 \u0432\u0435\u0440\u0441\u0438\u044F ",
                        r.source_version)),
                r.stale ? chip('Требует проверки', 'warning') : chip('Актуально', 'teal')); }))) : null);
    }
    renderSettings() {
        const s = this.state;
        return React.createElement("div", null,
            React.createElement("div", { className: "two-cols left-wide" },
                card('Проверка рабочего пространства', React.createElement("div", null,
                    React.createElement("p", { className: "text-note" }, "\u041F\u0440\u043E\u0432\u0435\u0440\u043A\u0430 \u043A\u043E\u043D\u0442\u0440\u043E\u043B\u044C\u043D\u044B\u0445 \u0441\u0443\u043C\u043C, \u0441\u0441\u044B\u043B\u043E\u043A \u043D\u0430 \u0438\u0441\u0442\u043E\u0440\u0438\u0447\u0435\u0441\u043A\u0438\u0435 \u0434\u0430\u043D\u043D\u044B\u0435 \u0438 \u0446\u0435\u043B\u043E\u0441\u0442\u043D\u043E\u0441\u0442\u0438 SQLite. \u0414\u0438\u0430\u0433\u043D\u043E\u0441\u0442\u0438\u043A\u0430 \u043D\u0435 \u0438\u0441\u043F\u0440\u0430\u0432\u043B\u044F\u0435\u0442 \u0444\u0430\u0439\u043B\u044B \u0430\u0432\u0442\u043E\u043C\u0430\u0442\u0438\u0447\u0435\u0441\u043A\u0438."),
                    React.createElement("button", { className: "btn secondary", onClick: () => this.runDoctor() },
                        React.createElement(I, { n: "refresh", size: 16 }),
                        " \u0417\u0430\u043F\u0443\u0441\u0442\u0438\u0442\u044C \u0434\u0438\u0430\u0433\u043D\u043E\u0441\u0442\u0438\u043A\u0443"),
                    s.doctor ? React.createElement("pre", { className: "json-panel" }, JSON.stringify(s.doctor, null, 2)) : null)),
                card('Резервная копия', React.createElement("div", null,
                    React.createElement("p", { className: "text-note" }, "\u0421\u043E\u0445\u0440\u0430\u043D\u0438\u0442 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u044F, \u0438\u0441\u0442\u043E\u0440\u0438\u044E, \u0440\u0435\u0437\u0443\u043B\u044C\u0442\u0430\u0442\u044B \u0438 \u0441\u043B\u0443\u0436\u0435\u0431\u043D\u044B\u0435 \u043A\u043B\u044E\u0447\u0438 \u0432 \u0430\u0440\u0445\u0438\u0432. \u041A\u043E\u043F\u0438\u044F \u043C\u043E\u0436\u0435\u0442 \u0441\u043E\u0434\u0435\u0440\u0436\u0430\u0442\u044C \u043F\u0435\u0440\u0441\u043E\u043D\u0430\u043B\u044C\u043D\u044B\u0435 \u0441\u0432\u0435\u0434\u0435\u043D\u0438\u044F \u2014 \u0445\u0440\u0430\u043D\u0438\u0442\u0435 \u0435\u0451 \u0437\u0430\u0449\u0438\u0449\u0451\u043D\u043D\u043E."),
                    React.createElement("button", { onClick: () => trackedDownload('/api/backup.zip', 'statobr_workspace_backup.zip'), className: "btn primary" },
                        React.createElement(I, { n: "download", size: 16 }),
                        " \u0421\u043A\u0430\u0447\u0430\u0442\u044C \u0440\u0435\u0437\u0435\u0440\u0432\u043D\u0443\u044E \u043A\u043E\u043F\u0438\u044E"),
                    React.createElement("div", { className: "note-strip" },
                        React.createElement(I, { n: "shield" }),
                        React.createElement("span", null, cloudBinding ? 'Закрытая серверная альфа. Используйте только синтетические данные и храните резервные копии отдельно.' : 'Сервер работает только на 127.0.0.1. Не публикуйте его в интернете без отдельной системы безопасности.'))))));
    }
    renderEditDrawer() {
        const s = this.state, sc = s.selectedCell;
        return React.createElement("div", { className: "modal-backdrop", onClick: () => this.setState({ selectedCell: null }) },
            React.createElement("div", { className: "edit-drawer", role: "dialog", "aria-modal": "true", "aria-label": "\u0418\u0437\u043C\u0435\u043D\u0438\u0442\u044C \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0435", onClick: (e) => e.stopPropagation() },
                React.createElement("div", { className: "drawer-head" },
                    React.createElement("div", null,
                        React.createElement("div", { className: "eyebrow" }, "\u0420\u0415\u0414\u0410\u041A\u0422\u0418\u0420\u041E\u0412\u0410\u041D\u0418\u0415 \u0414\u0410\u041D\u041D\u042B\u0425"),
                        React.createElement("h2", null, "\u0418\u0437\u043C\u0435\u043D\u0438\u0442\u044C \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0435")),
                    React.createElement("button", { className: "icon-btn", "aria-label": "\u0417\u0430\u043A\u0440\u044B\u0442\u044C \u0440\u0435\u0434\u0430\u043A\u0442\u043E\u0440", onClick: () => this.setState({ selectedCell: null }) },
                        React.createElement(I, { n: "close", size: 20 }))),
                React.createElement("div", { className: "drawer-body" },
                    React.createElement("div", { className: "info-pair" },
                        React.createElement("span", null, "\u0421\u0442\u0440\u043E\u043A\u0430"),
                        React.createElement("strong", null, sc.position + 1)),
                    React.createElement("div", { className: "info-pair" },
                        React.createElement("span", null, "\u0421\u0442\u043E\u043B\u0431\u0435\u0446"),
                        React.createElement("strong", null, sc.column)),
                    React.createElement("div", { className: "info-pair" },
                        React.createElement("span", null, "\u0418\u0441\u0445\u043E\u0434\u043D\u043E\u0435 \u0437\u043D\u0430\u0447\u0435\u043D\u0438\u0435"),
                        React.createElement("strong", null, exactCell(sc.old))),
                    field('Новое значение', React.createElement("input", { autoFocus: true, value: s.editValue, onChange: (e) => this.setState({ editValue: e.target.value }) }), 'Пустая строка будет сохранена как пропуск.'),
                    React.createElement("div", { className: "note-strip" },
                        React.createElement(I, { n: "shield" }),
                        React.createElement("span", null, "\u0414\u043E\u0431\u0430\u0432\u043B\u0435\u043D\u0438\u0435 \u0432 \u043E\u0447\u0435\u0440\u0435\u0434\u044C \u043F\u043E\u043A\u0430 \u043D\u0435 \u0438\u0437\u043C\u0435\u043D\u044F\u0435\u0442 \u0434\u0430\u043D\u043D\u044B\u0435. \u041F\u043E\u0441\u043B\u0435 \u043F\u0440\u043E\u0432\u0435\u0440\u043A\u0438 \u043F\u0440\u0430\u0432\u043A\u0430 \u0441\u043E\u0437\u0434\u0430\u0441\u0442 \u043D\u043E\u0432\u0443\u044E \u0432\u0435\u0440\u0441\u0438\u044E."))),
                React.createElement("div", { className: "drawer-actions" },
                    React.createElement("button", { className: "btn subtle", onClick: () => this.setState({ selectedCell: null }) }, "\u041E\u0442\u043C\u0435\u043D\u0430"),
                    React.createElement("button", { className: "btn primary", onClick: () => this.queueEdit() }, "\u0414\u043E\u0431\u0430\u0432\u0438\u0442\u044C \u0432 \u043E\u0447\u0435\u0440\u0435\u0434\u044C"))));
    }
    renderCreateDialog() { const s = this.state; return React.createElement("div", { className: "modal-backdrop", onClick: () => this.setState({ createProjectOpen: false }) },
        React.createElement("div", { className: "modal", role: "dialog", "aria-modal": "true", "aria-label": "\u041D\u043E\u0432\u044B\u0439 \u043F\u0440\u043E\u0435\u043A\u0442", onClick: (e) => e.stopPropagation() },
            React.createElement("div", { className: "drawer-head" },
                React.createElement("div", null,
                    React.createElement("div", { className: "eyebrow" }, "\u041D\u041E\u0412\u042B\u0419 \u041F\u0420\u041E\u0415\u041A\u0422"),
                    React.createElement("h2", null, "\u041D\u0430\u0447\u043D\u0438\u0442\u0435 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u0435")),
                React.createElement("button", { className: "icon-btn", "aria-label": "\u0417\u0430\u043A\u0440\u044B\u0442\u044C \u0441\u043E\u0437\u0434\u0430\u043D\u0438\u0435 \u043F\u0440\u043E\u0435\u043A\u0442\u0430", onClick: () => this.setState({ createProjectOpen: false }) },
                    React.createElement(I, { n: "close", size: 20 }))),
            React.createElement("div", { className: "form-grid" },
                field('Название проекта', React.createElement("input", { autoFocus: true, value: s.newName, onChange: (e) => this.setState({ newName: e.target.value }), placeholder: "\u041D\u0430\u043F\u0440\u0438\u043C\u0435\u0440, \u0418\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u0435 \u043F\u043E\u0441\u0442\u0443\u0440\u0430\u043B\u044C\u043D\u043E\u0433\u043E \u0431\u0430\u043B\u0430\u043D\u0441\u0430" })),
                field('Описание (необязательно)', React.createElement("textarea", { rows: 3, value: s.newDescription, onChange: (e) => this.setState({ newDescription: e.target.value }), placeholder: "\u0426\u0435\u043B\u044C \u0438 \u043A\u0440\u0430\u0442\u043A\u043E\u0435 \u043E\u043F\u0438\u0441\u0430\u043D\u0438\u0435 \u0438\u0441\u0441\u043B\u0435\u0434\u043E\u0432\u0430\u043D\u0438\u044F" }))),
            React.createElement("div", { className: "form-actions" },
                React.createElement("button", { className: "btn subtle", onClick: () => this.setState({ createProjectOpen: false }) }, "\u041E\u0442\u043C\u0435\u043D\u0430"),
                React.createElement("button", { className: "btn primary", disabled: !s.newName.trim() || s.busy, onClick: () => this.createProject() }, "\u0421\u043E\u0437\u0434\u0430\u0442\u044C \u043F\u0440\u043E\u0435\u043A\u0442")))); }
}
ReactDOM.render(React.createElement(RootGuard, null,
    React.createElement(App, null)), document.getElementById('root'));
