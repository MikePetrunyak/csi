'use strict';

(() => {
    function applyCsiPlatformReportStyles(cssText) {
        clearCsiPlatformReportStyles();
        const styleEl = document.createElement('style');
        styleEl.id = 'csi-platform-report-styles';
        styleEl.type = 'text/css';
        styleEl.appendChild(document.createTextNode(cssText || ''));
        document.getElementById('csi-report-theme').before(styleEl);
    }
    function clearCsiPlatformReportStyles() {
        const headStyle = document.getElementById('csi-platform-report-styles');
        if (headStyle) headStyle.remove();
    }
    function wireCsiPlatformPeriodTabs(rootEl, tabsBar) {
        if (!rootEl || !tabsBar) return;
        function setActiveTab(idx) {
            tabsBar.querySelectorAll('.obr-report-period-tab').forEach(function (btn) {
                const tabIdx = parseInt(btn.getAttribute('data-tab-idx'), 10);
                const isActive = tabIdx === idx;
                btn.classList.toggle('is-active', isActive);
                btn.setAttribute('aria-selected', isActive ? 'true' : 'false');
            });
            rootEl.querySelectorAll('.csi-report-tab-pane').forEach(function (pane) {
                const paneIdx = parseInt(pane.getAttribute('data-tab-idx'), 10);
                pane.classList.toggle('is-active', paneIdx === idx);
            });
            rootEl.querySelectorAll('.csi-report-meta-pane').forEach(function (pane) {
                const paneIdx = parseInt(pane.getAttribute('data-tab-idx'), 10);
                pane.classList.toggle('is-active', paneIdx === idx);
            });
        }
        tabsBar.querySelectorAll('.obr-report-period-tab').forEach(function (btn) {
            btn.addEventListener('click', function () {
                const idx = parseInt(btn.getAttribute('data-tab-idx'), 10);
                if (!isNaN(idx)) setActiveTab(idx);
            });
        });
    }
    function renderCsiReportPeriodTabs(months, activeIdx) {
        const buttons = months.map(function (month, idx) {
            const active = idx === activeIdx;
            const label = String(month.period || ('Период ' + (idx + 1)))
                .replace(/&/g, '&amp;').replace(/</g, '&lt;');
            return '<button type="button" class="obr-report-period-tab' + (active ? ' is-active' : '') +
                '" data-tab-idx="' + idx + '" role="tab" aria-selected="' + active + '">' + label + '</button>';
        }).join('');
        return '<div id="csi-report-tabs-wrap">' +
            '<div class="obr-report-tabs-row"><div id="csi-report-period-tabs" class="obr-report-period-tabs" role="tablist" aria-label="Периоды отчёта CSI">' +
            buttons + '</div></div></div>';
    }
    function mountCsiPlatformReport(view) {
        const body = document.getElementById('csi-report-view-body');
        if (!body || !view) return;
        applyCsiPlatformReportStyles(view.styles);
        let inner = '<div id="csi-platform-report-root" class="csi-platform-report-root"><div class="page">';
        const months = Array.isArray(view.months) ? view.months : [];
        if (!months.length) {
            throw new Error('Пустой отчёт');
        }
        const activeIdx = view.active_tab_idx != null ? view.active_tab_idx : (months.length - 1);
        const hasHeroMeta = months.some(function (month) {
            return String(month.meta_html || '').trim().length > 0;
        });
        inner += '<div class="csi-report-hero-shell' + (hasHeroMeta ? ' has-meta-panes' : '') + '">' +
            '<div class="hero-branding">' +
                '<h1 class="report-main-title">CSI-отчет</h1>' +
                '<p class="report-subtitle">' + (view.report_subtitle_html || String(view.report_subtitle || '').replace(/</g, '&lt;')) + '</p>' +
            '</div>' + renderCsiReportPeriodTabs(months, activeIdx);
        if (hasHeroMeta) {
            inner += '<div class="csi-report-meta-panes">';
            months.forEach(function (month, idx) {
                const activeClass = idx === activeIdx ? ' is-active' : '';
                inner += '<div class="csi-report-meta-pane' + activeClass + '" data-tab-idx="' + idx + '">' +
                    (month.meta_html || '') + '</div>';
            });
            inner += '</div>';
        }
        inner += '</div>';
        months.forEach(function (month, idx) {
            const activeClass = idx === activeIdx ? ' is-active' : '';
            inner += '<div class="csi-report-tab-pane' + activeClass + '" data-tab-idx="' + idx + '" role="tabpanel">' +
                (month.body_html || '') + '</div>';
        });
        inner += '</div></div>';
        body.innerHTML = inner;
        wireCsiPlatformPeriodTabs(
            document.getElementById('csi-platform-report-root'),
            document.getElementById('csi-report-period-tabs')
        );
    }
    function showCsiReportView(triggerLabel) {
        const modal = document.getElementById('csi-modal');
        if (modal) modal.classList.add('csi-is-report-view');
        const breadcrumb = document.getElementById('csi-report-breadcrumb-trigger');
        if (breadcrumb) breadcrumb.textContent = triggerLabel || 'Отчёт';
        const reportView = document.getElementById('csi-report-view');
        if (reportView) reportView.hidden = false;
    }
    function hideCsiReportView() {
        const modal = document.getElementById('csi-modal');
        if (modal) modal.classList.remove('csi-is-report-view');
        const reportView = document.getElementById('csi-report-view');
        if (reportView) reportView.hidden = true;
        const reportBody = document.getElementById('csi-report-view-body');
        if (reportBody) reportBody.innerHTML = '';
        clearCsiPlatformReportStyles();
        download.hidden = true;
        if (pending) pending.abort();
    }

    const form = document.getElementById('csi-form');
    const select = document.getElementById('event-type');
    const info = document.getElementById('data-info');
    const yearLabel = document.getElementById('csi-calendar-year');
    const prev = document.getElementById('csi-prev-year');
    const next = document.getElementById('csi-next-year');
    const calendar = document.getElementById('period-popup');
    const buttons = [...calendar.querySelectorAll('.period-btn')];
    const submit = document.getElementById('submit-btn');
    const download = document.getElementById('csi-report-download-btn');
    const back = document.getElementById('csi-report-back-btn');
    const body = document.getElementById('csi-report-view-body');
    let triggers = [];
    let periods = [];
    let years = [];
    let year;
    let selection = [];
    let pending;
    let query;

    function redraw() {
        yearLabel.textContent = year || '—';
        const index = years.indexOf(year);
        prev.disabled = index <= 0;
        next.disabled = index < 0 || index === years.length - 1;
        submit.disabled = !select.value || !selection.length;
        buttons.forEach((button, i) => {
            const token = year + '-' + (i ? String(i).padStart(2, '0') : 'all');
            button.dataset.value = token;
            button.disabled = i ? !periods.includes(token) : !year;
            const between = !button.disabled && i > 0 && selection.length === 2 &&
                selection[0] < token && token < selection[1];
            button.classList.toggle('selected', selection.includes(token));
            button.classList.toggle('in-range', between);
            button.setAttribute('aria-pressed', String(between || selection.includes(token)));
        });
    }

    function resetPeriod() {
        const trigger = triggers.find(t => String(t.id) === select.value);
        periods = trigger ? trigger.periods : [];
        years = [...new Set(periods.map(token => token.slice(0, 4)))];
        year = years[years.length - 1];
        selection = [];
        redraw();
    }

    prev.addEventListener('click', () => { year = years[years.indexOf(year) - 1]; redraw(); });
    next.addEventListener('click', () => { year = years[years.indexOf(year) + 1]; redraw(); });
    calendar.addEventListener('click', event => {
        const button = event.target.closest('.period-btn');
        if (!button || button.disabled) return;
        const token = button.dataset.value;
        if (token.endsWith('all') || selection.length !== 1 || selection[0].endsWith('all')) {
            selection = [token];
        } else {
            selection = [selection[0], token].sort();
        }
        redraw();
    });
    select.addEventListener('change', resetPeriod);

    async function fetchReport(url) {
        if (pending) pending.abort();
        pending = new AbortController();
        const response = await fetch(url, {signal: pending.signal, cache: 'no-store'});
        const data = await response.json();
        if (!response.ok || !data.success) throw new Error(data.error || 'Ошибка чтения данных CSI');
        return data;
    }

    async function loadCatalog() {
        syncDivisionCards(form);
        triggers = [];
        select.replaceChildren(new Option('Выберите номер триггера', ''));
        select.disabled = true;
        resetPeriod();
        info.textContent = 'Загрузка периодов…';
        try {
            const data = await fetchReport('/api/csi-broker-report/catalog?tribe=' + form.elements.tribe.value);
            triggers = data.triggers;
            for (const item of triggers) {
                select.add(new Option([item.id, item.name].filter(Boolean).join(' — '), item.id));
            }
            select.disabled = !triggers.length;
            info.textContent = triggers.length ? 'Доступно триггеров – ' + triggers.length : 'Нет загруженных отчётов CSI';
        } catch (error) {
            if (error.name !== 'AbortError') info.textContent = 'Не удалось загрузить список триггеров';
        }
    }
    form.addEventListener('change', event => {
        if (event.target.name === 'tribe') loadCatalog();
    });
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (submit.disabled) return;
        const period = selection.length === 1 ? selection[0] : periods.filter(
            token => !token.endsWith('all') && selection[0] <= token && token <= selection[1]
        ).join(',');
        query = new URLSearchParams({
            tribe: form.elements.tribe.value, event_type: select.value, period_type: period
        });
        showCsiReportView(select.selectedOptions[0].textContent);
        back.focus();
        body.innerHTML = '<div class="csi-report-loading" role="status">Формирование отчёта…</div>';
        try {
            const result = await fetchReport('/api/csi-broker-report-view?' + query);
            mountCsiPlatformReport(result.view);
            body.scrollTop = 0;
            download.hidden = false;
        } catch (error) {
            if (error.name === 'AbortError') return;
            body.replaceChildren();
            const message = document.createElement('p');
            message.className = 'csi-report-error';
            message.textContent = error.message;
            body.appendChild(message);
        }
    });
    download.addEventListener('click', () => {
        const link = document.createElement('a');
        link.href = '/api/csi-broker-report-download?' + query;
        link.download = '';
        link.click();
    });
    back.addEventListener('click', () => {
        hideCsiReportView();
        submit.focus();
    });
    function reset() {
        form.reset();
        loadCatalog();
    }
    document.getElementById('csi-clear-form-btn').addEventListener('click', reset);
    setupDialog('csi', reset, hideCsiReportView);
})();
