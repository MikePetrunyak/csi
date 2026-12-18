'use strict';

(() => {
    const form = document.getElementById('obr-form');
    const obrModal = document.getElementById('obr-modal');
    const themeSelect = document.getElementById('theme-select');
    const sbszhFactorySelect = document.getElementById('sbszh-factory-select');
    const selectedWeeksSummary = document.getElementById('selected-weeks-summary');
    const submit = document.getElementById('obr-submit-btn');
    const info = document.getElementById('obr-data-info');
    const monthPicker = document.getElementById('week-months');
    const obrReportDivisionLabels = {broker: 'Brokerage', ukp: 'УКП', sfn: 'СФН', sbszh: 'СБСЖ'};
    let selectedWeekKeys = [];
    let catalog;
    let pending;

    function setObrMenuCollapsed(collapsed) {
        if (!obrModal) return;
        obrModal.classList.toggle('obr-menu-collapsed', collapsed);
        const toggleBtn = document.getElementById('obr-panel-toggle-btn');
        const headTop = document.querySelector('#obr-control-panel .obr-modal-head-top');
        const resultsPanel = document.getElementById('obr-results-panel');
        if (toggleBtn) {
            if (collapsed && resultsPanel) {
                resultsPanel.insertBefore(toggleBtn, resultsPanel.firstChild);
            } else if (headTop) {
                headTop.appendChild(toggleBtn);
            }
            toggleBtn.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
            const label = collapsed ? 'Раскрыть меню' : 'Свернуть меню';
            toggleBtn.setAttribute('aria-label', label);
            toggleBtn.title = label;
        }
    }
    const obrPanelToggleBtn = document.getElementById('obr-panel-toggle-btn');
    if (obrPanelToggleBtn) {
        obrPanelToggleBtn.addEventListener('click', function() {
            setObrMenuCollapsed(!obrModal.classList.contains('obr-menu-collapsed'));
        });
    }

    function getObrReportTribe() {
        return form.elements['tribe-obr'].value;
    }

    function getObrReportFactory() {
        return getObrReportTribe() === 'sbszh' ? sbszhFactorySelect.value : '';
    }

    function getObrThemeOptions() {
        let themes = catalog?.themes || [];
        if (getObrReportTribe() === 'sbszh') {
            const factory = catalog?.factories.find(item => item.id === getObrReportFactory());
            themes = factory ? factory.operations.filter(operation => !selectedWeekKeys.length ||
                selectedWeekKeys.some(key => factory.operations_by_week[key]?.[operation] > 0)) : [];
        }
        return themes.map(theme => ({value: theme, text: theme}));
    }

    function updateTopics() {
        const isFactory = getObrReportTribe() === 'sbszh';
        const current = themeSelect.value;
        const label = isFactory ? 'Операция' : 'Тематика обращения';
        document.getElementById('theme-label-obr').textContent = label;
        const options = getObrThemeOptions();
        themeSelect.replaceChildren(new Option(isFactory ? 'Выберите операцию' : 'Выберите тематику', ''));
        for (const option of options) themeSelect.add(new Option(option.text, option.value));
        if (options.some(option => option.value === current)) themeSelect.value = current;
        themeSelect.disabled = !options.length;
        updateSubmit();
    }

    function updateSubmit() {
        submit.disabled = !themeSelect.value || selectedWeekKeys.length === 0;
    }

    async function loadCatalog() {
        if (pending) pending.abort();
        pending = new AbortController();
        const tribe = getObrReportTribe();
        syncDivisionCards(form);
        document.getElementById('sbszh-factory-group').hidden = tribe !== 'sbszh';
        sbszhFactorySelect.value = '';
        themeSelect.value = '';
        selectedWeekKeys = [];
        broMonitoringCache = {};
        catalog = null;
        monthPicker.replaceChildren();
        info.textContent = 'Загрузка периодов…';
        updateWeekSelectionDisplay();
        updateObrResultsDefaultView();
        try {
            const res = await fetch('/api/broker-week-reports?tribe=' + tribe, {
                signal: pending.signal, cache: 'no-store'
            });
            const data = await res.json();
            if (!res.ok || !data.success) throw new Error(data.error);
            catalog = data;
            const latest = data.weeks.map(week => week.end_date).sort().pop();
            info.textContent = latest ? 'Данные по ' + latest.split('-').reverse().join('.') : 'Нет загруженных недель';
            for (const option of sbszhFactorySelect.options) {
                option.disabled = !!option.value && !data.factories.some(item => item.id === option.value);
            }
            resetWeeks();
        } catch (error) {
            if (error.name !== 'AbortError') info.textContent = 'Не удалось загрузить список недель';
        }
    }

    function resetWeeks() {
        selectedWeekKeys = [];
        themeSelect.value = '';
        delete monthPicker.dataset.activeMonth;
        updateWeekSelectionDisplay();
        renderWeekTiles();
        updateObrResultsDefaultView();
    }

    function reset() {
        form.reset();
        setObrMenuCollapsed(false);
        loadCatalog();
    }
    form.addEventListener('change', event => {
        if (event.target.name === 'tribe-obr') loadCatalog();
        else if (event.target === sbszhFactorySelect) resetWeeks();
        else if (event.target === themeSelect) updateSubmit();
    });
    form.addEventListener('submit', event => {
        event.preventDefault();
        if (!submit.disabled) loadAndShowBrokerWeekReports(themeSelect.value, selectedWeekKeys);
    });
    document.getElementById('obr-clear-form-btn').addEventListener('click', reset);
    setupDialog('obr', reset, () => {
        if (pending) pending.abort();
        broMonitoringRequestId++;
        hideObrReportView();
    });

    const monthNames = [
        'Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь',
        'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь'
    ];

    function parseISOLocal(iso) {
        const parts = iso.split('-');
        return new Date(parseInt(parts[0], 10), parseInt(parts[1], 10) - 1, parseInt(parts[2], 10));
    }

    function localISODate(date) {
        const y = date.getFullYear();
        const m = String(date.getMonth() + 1).padStart(2, '0');
        const d = String(date.getDate()).padStart(2, '0');
        return y + '-' + m + '-' + d;
    }

    function weekKeyToFilenameToken(weekKey) {
        return catalog.weeks.find(item => item.week_key === weekKey).week;
    }

    function updateWeekSelectionDisplay() {
        updateTopics();
        if (!selectedWeeksSummary) return;
        if (!selectedWeekKeys.length) {
            selectedWeeksSummary.textContent = '';
            selectedWeeksSummary.classList.add('is-empty');
            return;
        }
        selectedWeeksSummary.classList.remove('is-empty');
        selectedWeeksSummary.textContent = 'Выбрано недель: ' + selectedWeekKeys.length;
    }

    function renderWeekTiles() {
        const weeks = (catalog?.weeks || []).filter(week => getObrReportTribe() !== 'sbszh' ||
            week.factories.includes(getObrReportFactory()));
        if (!weeks.length) {
            monthPicker.replaceChildren();
            return;
        }
        const root = monthPicker;
        const rootId = root.id;
        const monthKeys = [...new Set(weeks.map(week => week.week_key.slice(0, 7) + '-01'))];
        const months = monthKeys.map(parseISOLocal);
        const active = monthKeys.includes(root.dataset.activeMonth) ? root.dataset.activeMonth : monthKeys[monthKeys.length - 1];
        root.dataset.activeMonth = active;
        const panelId = rootId + '-weeks-panel';
        let html = '<div class="obr-period-month-nav" role="tablist" aria-label="Месяц обращений" aria-orientation="vertical">';
        months.forEach(function(date, index) {
            if (!index || date.getFullYear() !== months[index - 1].getFullYear()) html += '<div class="obr-period-year">' + date.getFullYear() + '</div>';
            const key = localISODate(date);
            html += '<button type="button" role="tab" id="' + rootId + '-month-' + index + '" class="obr-period-month' + (key === active ? ' is-active' : '') + '" data-month-start="' + key + '" aria-label="' + monthNames[date.getMonth()] + ' ' + date.getFullYear() + '" aria-selected="' + (key === active) + '" aria-controls="' + panelId + '">' + monthNames[date.getMonth()] + '<span aria-hidden="true">›</span></button>';
        });
        const date = parseISOLocal(active);
        const activeIndex = months.findIndex(function(item) { return localISODate(item) === active; });
        html += '</div><div class="obr-period-weeks-panel" id="' + panelId + '" role="tabpanel" aria-labelledby="' + rootId + '-month-' + activeIndex + '"><div class="obr-period-weeks-head"><h3>' + monthNames[date.getMonth()] + ' ' + date.getFullYear() + '</h3><label class="obr-period-select-all"><input type="checkbox"><span>Все недели</span></label></div><div class="obr-week-tiles-grid"></div></div>';
        root.innerHTML = html;

        const keys = selectedWeekKeys;
        const grid = root.querySelector('.obr-week-tiles-grid');
        for (const week of weeks.filter(item => item.week_key.startsWith(active.slice(0, 7)))) {
            const btn = document.createElement('button');
            const selected = keys.includes(week.week_key);
            btn.type = 'button';
            btn.className = 'obr-week-tile' + (selected ? ' is-selected' : '');
            btn.textContent = week.week.replace('-', '–');
            btn.dataset.weekKey = week.week_key;
            btn.setAttribute('aria-pressed', String(selected));
            btn.addEventListener('click', () => toggleMainWeek(week.week_key));
            grid.appendChild(btn);
        }
        const availableKeys = Array.from(root.querySelectorAll('.obr-week-tile:not(:disabled)')).map(function(button) { return button.dataset.weekKey; });
        const allWeeks = root.querySelector('.obr-period-select-all input');
        const selectedCount = availableKeys.filter(function(key) { return keys.includes(key); }).length;
        allWeeks.disabled = !availableKeys.length;
        allWeeks.checked = availableKeys.length > 0 && selectedCount === availableKeys.length;
        allWeeks.indeterminate = selectedCount > 0 && selectedCount < availableKeys.length;
        allWeeks.addEventListener('change', function() {
            const checked = allWeeks.checked;
            const changed = availableKeys.filter(function(key) { return keys.includes(key) !== checked; });
            toggleMainWeek(changed);
            root.querySelector('.obr-period-select-all input').focus();
        });
        function toggleMainWeek(key) {
            (Array.isArray(key) ? key : [key]).forEach(function(weekKey) {
                const idx = selectedWeekKeys.indexOf(weekKey);
                if (idx >= 0) selectedWeekKeys.splice(idx, 1);
                else selectedWeekKeys.push(weekKey);
            });
                    selectedWeekKeys.sort();
                    updateWeekSelectionDisplay();
                    renderWeekTiles();
                    refreshBroMonitoringTableIfVisible();
        }
    }

    function wireObrMonthToggles(root) {
        if (!root || root.dataset.monthToggleBound === '1') return;
        root.dataset.monthToggleBound = '1';
        function activate(button) {
            root.dataset.activeMonth = button.dataset.monthStart;
            renderWeekTiles();
        }
        root.addEventListener('click', function(event) {
            const button = event.target.closest('[data-month-start]');
            if (button && root.contains(button)) activate(button);
        });
        root.addEventListener('keydown', function(event) {
            const button = event.target.closest('[data-month-start]');
            if (!button || !['ArrowUp', 'ArrowDown', 'Home', 'End'].includes(event.key)) return;
            event.preventDefault();
            const buttons = Array.from(root.querySelectorAll('[data-month-start]'));
            const index = buttons.indexOf(button);
            const next = event.key === 'Home' ? 0 : event.key === 'End' ? buttons.length - 1 : (index + (event.key === 'ArrowDown' ? 1 : -1) + buttons.length) % buttons.length;
            const id = buttons[next].id;
            activate(buttons[next]);
            document.getElementById(id).focus();
        });
    }
    wireObrMonthToggles(document.getElementById('week-months'));

    // Таблица мониторинга и выбор темы.

    function formatObrCount(value) {
        return String(value).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
    }

    function calcObrWeekDelta(prev, curr) {
        if (!prev) {
            return { text: '—', className: 'delta-neutral' };
        }
        const pct = ((curr - prev) / prev) * 100;
        const abs = Math.abs(pct).toFixed(2).replace('.', ',');
        if (pct > 0) {
            return {
                text: '↑ +' + abs + '%',
                className: 'delta-up'
            };
        }
        if (pct < 0) {
            return {
                text: '↓ -' + abs + '%',
                className: 'delta-down'
            };
        }
        return { text: '0,00%', className: 'delta-neutral' };
    }

    function isExcludedBroMonitoringCategory(name) {
        return getObrReportTribe() === 'broker' && name === 'Другое';
    }

    function getBroMonitoringDefaultCategories() {
        return getObrThemeOptions().map(option => option.text).filter(name => !isExcludedBroMonitoringCategory(name));
    }

    function buildBroMonitoringEmptyBodyHtml() {
        const categories = getBroMonitoringDefaultCategories();
        let html = categories.map(function(category) {
            return '<tr><td>' + escapeObrHtml(category) + '</td></tr>';
        }).join('');
        html += '<tr class="is-total"><td>' + escapeObrHtml('Общий итог, в т.ч.') + '</td></tr>';
        return html;
    }
    let broMonitoringCache = {};
    let broMonitoringRequestId = 0;

    function getSortedSelectedWeekKeys() {
        return selectedWeekKeys.slice().sort();
    }

    function formatBroMonitoringCellValue(value) {
        if (value == null || value === '') {
            return { text: '—', className: 'is-empty-cell' };
        }
        return { text: formatObrCount(value), className: '' };
    }

    function parseBrokerCategoryStats(payload) {
        const block = payload['обращения_по_категориям'] || payload.obrashcheniia_po_kategoriiam || {};
        const rows = Array.isArray(block.строки) ? block.строки : (Array.isArray(block.rows) ? block.rows : []);
        const categories = {};
        let total = 0;
        rows.forEach(function(row) {
            const name = row['глобальная_категория'] || row.global_category || '';
            const count = Number(row['количество'] != null ? row['количество'] : row.count);
            if (!name || isNaN(count)) return;
            categories[name] = count;
            total += count;
        });
        return { categories: categories, total: total };
    }

    function loadBroMonitoringWeekData(weekKey) {
        const tribe = getObrReportTribe();
        const factory = getObrReportFactory();
        const cacheKey = tribe + ':' + factory + ':' + weekKey;
        if (broMonitoringCache[cacheKey]) {
            return Promise.resolve(broMonitoringCache[cacheKey]);
        }
        const weekToken = weekKeyToFilenameToken(weekKey);
        const url = '/api/broker-week-report?week=' + encodeURIComponent(weekToken) +
            '&week_key=' + encodeURIComponent(weekKey) + '&tribe=' + encodeURIComponent(tribe) +
            '&factory=' + encodeURIComponent(factory);
        return fetch(url, { cache: 'no-store' })
            .then(function(res) { return res.json().then(function(data) { return { ok: res.ok, data: data }; }); })
            .then(function(result) {
                let entry;
                if (!result.ok || !result.data || !result.data.success) {
                    entry = {
                        weekKey: weekKey,
                        label: weekToken,
                        categories: {},
                        total: null,
                        missing: true
                    };
                } else {
                    const parsed = parseBrokerCategoryStats(result.data.data || {});
                    entry = {
                        weekKey: weekKey,
                        label: weekToken,
                        categories: parsed.categories,
                        total: parsed.total,
                        reportRoot: result.data.data['отчет_для_команд'] || result.data.data.otchet_dlia_komand || {},
                        missing: false
                    };
                }
                broMonitoringCache[cacheKey] = entry;
                return entry;
            })
            .catch(function() {
                const entry = {
                    weekKey: weekKey,
                    label: weekToken,
                    categories: {},
                    total: null,
                    missing: true
                };
                broMonitoringCache[cacheKey] = entry;
                return entry;
            });
    }

    function buildBroMonitoringCategoryList(weeksData) {
        const categories = new Set(getBroMonitoringDefaultCategories());
        for (const week of weeksData) {
            for (const name of Object.keys(week.categories)) {
                if (!isExcludedBroMonitoringCategory(name)) categories.add(name);
            }
        }
        return [...categories];
    }

    function buildBroMonitoringRows(weeksData) {
        const categories = buildBroMonitoringCategoryList(weeksData);
        const latestWeek = weeksData.reduce(function(latest, week) {
            return !latest || (week.weekKey || '') >= (latest.weekKey || '') ? week : latest;
        }, null);
        const rows = categories.map(function(category) {
            const values = weeksData.map(function(weekData) {
                if (weekData.missing) return null;
                return weekData.categories[category] != null ? weekData.categories[category] : 0;
            });
            return { category: category, values: values, isTotal: false };
        });
        if (latestWeek && !latestWeek.missing) {
            rows.sort(function(a, b) {
                return (Number(latestWeek.categories[b.category]) || 0) -
                    (Number(latestWeek.categories[a.category]) || 0);
            });
        }
        const totalValues = weeksData.map(function(weekData) {
            if (weekData.missing) return null;
            const keys = getObrReportTribe() === 'sbszh' ? categories : Object.keys(weekData.categories);
            return keys.reduce(function(sum, key) {
                if (isExcludedBroMonitoringCategory(key)) return sum;
                return sum + (weekData.categories[key] || 0);
            }, 0);
        });
        rows.push({ category: 'Общий итог, в т.ч.', values: totalValues, isTotal: true });
        return rows;
    }

    function buildBroMonitoringSubtitle(weeksData) {
        if (!weeksData.length) {
            return { text: 'Выберите один или несколько периодов в календаре', isEmpty: true };
        }
        const labels = weeksData.map(function(weekData) { return weekData.label; });
        return {
            text: 'Периоды: ' + labels.join(', '),
            isEmpty: false
        };
    }

    function broMonitoringColumnCount(weekCount) {
        return 1 + weekCount + Math.max(0, weekCount - 1);
    }

    function buildBroMonitoringRowsHtml(rows, options) {
        const linkThemes = !!(options && options.linkThemes) && getSortedSelectedWeekKeys().length > 0;
        return rows.map(function(row) {
            const rowClass = row.isTotal ? 'is-total' : '';
            const canOpen = linkThemes && !row.isTotal && getObrThemeOptions().some(function(opt) {
                return opt.text === row.category;
            });
            const nameHtml = canOpen
                ? '<button type="button" class="obr-bro-theme-link">' + escapeObrHtml(row.category) + '</button>'
                : escapeObrHtml(row.category);
            let cells = '<td>' + nameHtml + '</td>';
            row.values.forEach(function(value, index) {
                const formatted = formatBroMonitoringCellValue(value);
                cells += '<td class="' + formatted.className + '">' + formatted.text + '</td>';
                if (index < 1) return;
                let deltaCell = { text: '—', className: 'delta-neutral' };
                const prevValue = row.values[index - 1];
                if (prevValue != null && value != null) {
                    deltaCell = calcObrWeekDelta(prevValue, value);
                }
                cells += '<td class="' + deltaCell.className + '">' + deltaCell.text + '</td>';
            });
            return '<tr class="' + rowClass + '">' + cells + '</tr>';
        }).join('');
    }

    function buildBroMonitoringHeadHtml(weeksData) {
        return weeksData.map(function(weekData, index) {
            const latestClass = index === weeksData.length - 1 ? ' is-latest-period' : '';
            let html = '<th class="' + latestClass.trim() + '">' + escapeObrHtml(weekData.label) + '</th>';
            if (index >= 1) {
                const previous = weeksData[index - 1];
                html += '<th class="is-delta-period">' +
                    '<span class="obr-delta-period-line">' + escapeObrHtml(weekData.label) + '</span>' +
                    '<span class="obr-delta-period-line">vs ' + escapeObrHtml(previous.label) + '</span>' +
                '</th>';
            }
            return html;
        }).join('');
    }

    function buildBroMonitoringTableHtml(subtitle, headPeriodCols, bodyHtml, options) {
        const settings = options || {};
        const title = settings.title || 'Еженедельный мониторинг';
        const iconHtml = settings.hideIcon ? '' :
            '<span class="obr-bro-stats-title-icon" aria-hidden="true"><i class="fas fa-chart-column"></i></span>';
        const subtitleClass = subtitle.isEmpty ? 'obr-bro-stats-subtitle is-empty' : 'obr-bro-stats-subtitle';
        const subtitleHtml = settings.hideSubtitle ? '' :
            '<p class="' + subtitleClass + '">' + escapeObrHtml(subtitle.text) + '</p>';
        return '<div class="obr-bro-stats-head">' +
                '<h3 class="obr-bro-stats-title">' + iconHtml + escapeObrHtml(title) + '</h3>' +
                subtitleHtml +
            '</div>' +
            '<div class="obr-bro-stats-scroll">' +
                '<table class="obr-bro-stats-table">' +
                    '<thead><tr>' +
                        '<th>' + (getObrReportTribe() === 'sbszh' ? 'Операция' : 'Причина обращения') + '</th>' +
                        headPeriodCols +
                    '</tr></thead>' +
                    '<tbody>' + bodyHtml + '</tbody>' +
                '</table>' +
            '</div>';
    }

    function renderBroMonitoringTableShell(subtitle, headPeriodCols, bodyHtml) {
        const tableWrap = document.getElementById('obr-bro-default-table');
        if (!tableWrap) return;
        tableWrap.innerHTML = buildBroMonitoringTableHtml(subtitle, headPeriodCols, bodyHtml);
        tableWrap.dataset.rendered = '1';
    }

    function renderBroDefaultResultsTable() {
        const tableWrap = document.getElementById('obr-bro-default-table');
        if (!tableWrap) return;
        const weekKeys = getSortedSelectedWeekKeys();
        const requestId = ++broMonitoringRequestId;
        if (!weekKeys.length) {
            renderBroMonitoringTableShell(
                buildBroMonitoringSubtitle([]),
                '',
                buildBroMonitoringEmptyBodyHtml()
            );
            return;
        }
        renderBroMonitoringTableShell(
            { text: 'Загрузка данных по выбранным периодам...', isEmpty: true },
            buildBroMonitoringHeadHtml(weekKeys.map(function(weekKey) {
                return { label: weekKeyToFilenameToken(weekKey) };
            })),
            '<tr class="is-placeholder"><td colspan="' + broMonitoringColumnCount(weekKeys.length) + '">Загрузка...</td></tr>'
        );
        Promise.all(weekKeys.map(loadBroMonitoringWeekData)).then(function(weeksData) {
            if (requestId !== broMonitoringRequestId) return;
            const rows = buildBroMonitoringRows(weeksData);
            const subtitle = buildBroMonitoringSubtitle(weeksData);
            const headPeriodCols = buildBroMonitoringHeadHtml(weeksData);
            const bodyRows = buildBroMonitoringRowsHtml(rows, { linkThemes: true });
            renderBroMonitoringTableShell(subtitle, headPeriodCols, bodyRows);
        });
    }

    function refreshBroMonitoringTableIfVisible() {
        const broTable = document.getElementById('obr-bro-default-table');
        if (broTable && !broTable.hidden) {
            renderBroDefaultResultsTable();
        }
    }

    function openBrokerReportFromMonitoringTheme(themeLabel) {
        const weekKeys = getSortedSelectedWeekKeys();
        if (!weekKeys.length) {
            alert('Пожалуйста, выберите одну или несколько недель');
            return;
        }
        const theme = getObrThemeOptions().find(function(opt) { return opt.text === themeLabel; });
        if (theme) themeSelect.value = theme.value;
        updateSubmit();
        loadAndShowBrokerWeekReports(themeLabel, weekKeys);
    }
    const broMonitoringTable = document.getElementById('obr-bro-default-table');
    if (broMonitoringTable && broMonitoringTable.dataset.themeLinkBound !== '1') {
        broMonitoringTable.dataset.themeLinkBound = '1';
        broMonitoringTable.addEventListener('click', function(event) {
            const button = event.target.closest('.obr-bro-theme-link');
            if (!button || !broMonitoringTable.contains(button)) return;
            openBrokerReportFromMonitoringTheme(button.textContent.trim());
        });
    }

    function escapeObrHtml(value) {
        return String(value == null ? '' : value)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    function setObrReportDownloadVisible(visible) {
        const btn = document.getElementById('obr-report-download-btn');
        if (btn) btn.hidden = !visible;
    }

    function sanitizeObrExportFilename(value) {
        return String(value || 'report')
            .replace(/[<>:"/\\|?*]/g, '_')
            .replace(/\s+/g, '_')
            .slice(0, 80);
    }

    // Графики, показатели и динамика выбранных недель.

    function renderObrDynamicsChartHtml(state, subcategory) {
        const tabsState = window.__obrReportTabsState;
        const tabs = tabsState && tabsState.tabs || [];
        if (!tabs.length) return '';
        const values = tabs.map(function(tab) {
            if (!tab.analyticsState) return null;
            if (!subcategory) return Number(tab.analyticsState.categoryData.total);
            const sub = tab.analyticsState.subcats.find(function(item) { return getObrSubcategoryKey(item) === getObrSubcategoryKey(subcategory); }) || tab.analyticsState.subcats.find(function(item) { return item.name === subcategory.name; });
            return sub ? Number(sub.count) : null;
        });
        const peak = Math.max(1, ...values.filter(function(value) { return Number.isFinite(value); }));
        const step = Math.pow(10, Math.floor(Math.log10(peak))) / 2;
        const ceiling = Math.ceil(peak * 1.45 / step) * step;
        const isScrollable = tabs.length > 4;
        const width = Math.max(400, tabs.length * 110 + 60), height = isScrollable ? 220 : 260;
        const left = 48, right = width - 20, top = 24, bottom = height - 52;
        const y = function(value) { return bottom - value / ceiling * (bottom - top); };
        const slots = tabs.length * 2 - 1;
        const spacing = (right - left) / slots * .88;
        const plotInset = isScrollable ? 0 : (right - left - spacing * slots) / 2;
        const barWidth = Math.min(64, spacing * .89);
        let svg = '<svg class="obr-analytics-bars" preserveAspectRatio="' + (isScrollable ? 'xMinYMid meet' : 'xMidYMid meet') + '" viewBox="0 0 ' + width + ' ' + height + '" style="min-width:' + (isScrollable ? width : 0) + 'px" role="img" aria-label="' + (subcategory ? 'Динамика подкатегории ' + escapeObrHtml(subcategory.name) : 'Количество обращений по выбранным неделям и изменения между ними') + '">';
        for (let tick = 0; tick <= 4; tick++) {
            const value = ceiling * tick / 4, yy = y(value);
            svg += '<line x1="' + left + '" x2="' + right + '" y1="' + yy + '" y2="' + yy + '" class="obr-analytics-chart-grid"/>' +
                '<text x="' + (left - 8) + '" y="' + (yy + 4) + '" text-anchor="end" class="obr-analytics-chart-axis">' + formatObrCount(Math.round(value)) + '</text>';
        }
        tabs.forEach(function(tab, index) {
            const value = values[index], x = left + plotInset + (index * 2 + .5) * spacing;
            const active = index === tabsState.activeTabIdx;
            if (value != null && Number.isFinite(value)) {
                svg += '<rect x="' + (x - barWidth / 2) + '" y="' + y(value) + '" width="' + barWidth + '" height="' + Math.max(0, bottom - y(value)) + '" rx="5" class="obr-analytics-volume-bar' + (active ? ' is-active' : '') + '" data-chart-tab="' + index + '" tabindex="0" role="button" aria-label="Открыть неделю ' + escapeObrHtml(tab.weekLabel) + ': ' + value + ' обращений"><title>' + escapeObrHtml(tab.weekLabel) + ': ' + formatObrCount(value) + '</title></rect>' +
                    (active ? '<rect data-export-active-label="" x="' + (x - 29) + '" y="' + (y(value) - 26) + '" width="58" height="22" rx="8" fill="#11141B" stroke="#4FCA65"/>' : '') +
                    '<text x="' + x + '" y="' + (y(value) - 10) + '" text-anchor="middle" class="obr-analytics-chart-value">' + formatObrCount(value) + '</text>';
            } else {
                svg += '<text x="' + x + '" y="' + (bottom - 12) + '" text-anchor="middle" class="obr-analytics-chart-axis">' + (tab.status === 'loading' ? 'Загрузка…' : 'Нет данных') + '</text>';
            }
            svg += '<text x="' + x + '" y="' + (height - 28) + '" text-anchor="middle" class="obr-analytics-chart-axis">' + escapeObrHtml(tab.weekLabel) + '</text>';
            if (!index || value == null || values[index - 1] == null) return;
            const previous = values[index - 1], delta = value - previous;
            const dx = x - spacing, upper = y(Math.max(previous, value));
            const color = delta > 0 ? '#ff514e' : delta < 0 ? '#4FCA65' : '#a9b1bd';
            const deltaText = (delta > 0 ? '+' : '') + formatObrCount(delta);
            const percentage = previous > 0 ? (delta > 0 ? '+' : '') + formatObrPercent((delta / previous * 100).toFixed(2)) + '%' : '—';
            const startX = x - 2 * spacing + barWidth / 2 + 5, endX = x - barWidth / 2 - 6;
            const startY = y(previous) + 1, endY = y(value) + 1;
            const controlY = delta > 0 ? endY + Math.max(12, (startY - endY) * .35) : delta < 0 ? upper - 14 : endY;
            const angle = Math.atan2(endY - controlY, endX - dx);
            const arrowX = endX - 7 * Math.cos(angle), arrowY = endY - 7 * Math.sin(angle);
            const triangle = endX + ',' + endY + ' ' + (arrowX + 4 * Math.sin(angle)) + ',' + (arrowY - 4 * Math.cos(angle)) + ' ' + (arrowX - 4 * Math.sin(angle)) + ',' + (arrowY + 4 * Math.cos(angle));
            const badgeY = Math.max(4, upper - 55), badgeWidth = Math.max(64, (deltaText.length + 2) * 7 + 14);
            svg += '<g data-chart-delta="' + delta + '"><title>Изменение ' + escapeObrHtml(tabs[index - 1].weekLabel + ' → ' + tab.weekLabel) + ': ' + deltaText + ' (' + percentage + ')</title>' +
                '<path d="M ' + startX + ' ' + startY + ' Q ' + dx + ' ' + controlY + ' ' + endX + ' ' + endY + '" fill="none" stroke="' + color + '" stroke-width="1.5" stroke-dasharray="4 4"/>' +
                '<polygon points="' + triangle + '" fill="' + color + '"/>' +
                '<rect x="' + (dx - badgeWidth / 2) + '" y="' + badgeY + '" width="' + badgeWidth + '" height="23" rx="8" fill="' + color + '" fill-opacity=".10" stroke="' + color + '" stroke-opacity=".65"/>' +
                '<text x="' + dx + '" y="' + (badgeY + 16) + '" text-anchor="middle" fill="' + color + '" class="obr-analytics-chart-value">' + (delta > 0 ? '↑ ' : delta < 0 ? '↓ ' : '→ ') + deltaText + '</text>' +
                '<text x="' + dx + '" y="' + (badgeY + 37) + '" text-anchor="middle" fill="' + color + '" class="obr-analytics-chart-percent">' + percentage + '</text></g>';
        });
        svg += '</svg>';
        return '<section class="obr-analytics-chart-card"><h2><i class="fas fa-chart-column" aria-hidden="true"></i>' + (subcategory ? 'Динамика подкатегории' : 'Динамика обращений') + '</h2>' +
            '<div class="obr-analytics-chart-scroll">' + svg + '</div></section>';
    }

    function renderObrSubcategoryChartHtml(state) {
        const total = Number(state.categoryData.total) || 0;
        const colors = ['#4FCA65', '#5ba8ff', '#b68aff', '#f4b65e', '#f277a8', '#4dd4c4', '#ed7d59', '#94a8c7', '#7b8cf0', '#dfc86c', '#cb87d9', '#77b9c9'];
        const parts = state.subcats.map(function(sub, index) {
            return { name: sub.name, count: Math.max(0, Number(sub.count) || 0), index: index };
        });
        const partsTotal = parts.reduce(function(sum, part) { return sum + part.count; }, 0);
        const lastPartIndex = parts.reduce(function(last, part, index) { return part.count > 0 ? index : last; }, -1);
        const radius = 62, circumference = 2 * Math.PI * radius;
        let offset = 0;
        let svg = '<svg viewBox="0 0 170 170" class="obr-analytics-donut" role="img" aria-label="Структура подкатегорий: ' + total + ' обращений"><circle cx="85" cy="85" r="62" fill="none" stroke="#252c36" stroke-width="22"/>';
        let legend = '';
        parts.forEach(function(part, index) {
            const color = colors[index] || 'hsl(' + (index * 137.5 % 360) + ' 65% 65%)';
            const share = total > 0 ? part.count / total * 100 : 0;
            // Normalize geometry to the available subcategories; keep reported percentages relative to the category total.
            const length = partsTotal > 0 && part.count > 0
                ? (index === lastPartIndex ? circumference - offset : part.count / partsTotal * circumference)
                : 0;
            const subActive = obrCategoryNavigation.mode === 'subcategory' && state.selectedSubIdx === part.index;
            if (length > 0) svg += '<circle data-donut-sub="' + part.index + '" class="' + (subActive ? 'is-active' : '') + '" cx="85" cy="85" r="' + radius + '" fill="none" stroke="' + color + '" stroke-width="22" stroke-dasharray="' + length + ' ' + circumference + '" stroke-dashoffset="' + (-offset) + '" transform="rotate(-90 85 85)"><title>' + escapeObrHtml(part.name) + ': ' + formatObrCount(part.count) + ' (' + formatObrPercent(share.toFixed(1)) + '%)</title></circle>';
            offset += length;
            const label = '<i style="background:' + color + '"></i><span>' + escapeObrHtml(part.name) + '</span><strong><span>' + formatObrPercent(share.toFixed(1)) + '%</span><span class="obr-analytics-donut-count">' + formatObrCount(part.count) + '</span></strong>';
            legend += '<button type="button" class="obr-analytics-donut-item' + (subActive ? ' is-active' : '') + '" data-chart-sub="' + part.index + '">' + label + '</button>';
        });
        svg += '<text x="85" y="84" text-anchor="middle" class="obr-analytics-donut-total">' + formatObrCount(total) + '</text><text x="85" y="103" text-anchor="middle" class="obr-analytics-chart-axis">всего</text></svg>';
        return '<section class="obr-analytics-chart-card"><h2><i class="fas fa-chart-pie" aria-hidden="true"></i>Структура подкатегорий</h2><div class="obr-analytics-donut-layout">' + svg + '<div class="obr-analytics-donut-legend"><h3>Подкатегории:</h3><div class="obr-analytics-donut-list">' + (total ? legend : '<p class="obr-analytics-chart-note">Нет обращений за период.</p>') + '</div></div></div></section>';
    }

    function renderObrSubcategoryDynamicsHtml(state) {
        const selected = state.subcats[state.selectedSubIdx];
        return selected ? renderObrDynamicsChartHtml(state, selected) : '';
    }

    function getObrCategoryContributions(state) {
        const previous = state.previousCategory;
        if (!previous) return null;
        const oldSubs = Array.isArray(previous.subcategories) ? previous.subcategories : [];
        const used = new Set();
        const nameKey = function(sub) { return String(sub.name || '').trim().toLocaleLowerCase('ru'); };
        const rows = state.subcats.map(function(sub) {
            let index = oldSubs.findIndex(function(old, i) { return !used.has(i) && sub.subcategory_id && old.subcategory_id === sub.subcategory_id; });
            if (index < 0) index = oldSubs.findIndex(function(old, i) { return !used.has(i) && nameKey(old) === nameKey(sub); });
            if (index >= 0) used.add(index);
            return {name: sub.name, current: Number(sub.count) || 0, previous: index >= 0 ? Number(oldSubs[index].count) || 0 : 0};
        });
        oldSubs.forEach(function(sub, i) { if (!used.has(i)) rows.push({name:sub.name, current:0, previous:Number(sub.count) || 0}); });
        rows.forEach(function(row) { row.delta = row.current - row.previous; row.percent = row.previous > 0 ? row.delta / row.previous * 100 : null; });
        const growth = rows.filter(function(row) { return row.delta > 0; }).sort(function(a,b) { return b.delta-a.delta; });
        const decline = rows.filter(function(row) { return row.delta < 0; }).sort(function(a,b) { return a.delta-b.delta; });
        const delta = Number(state.categoryData.total || 0) - Number(previous.total || 0);
        return {rows:rows, growth:growth, decline:decline, delta:delta, previous:Number(previous.total || 0), residual:delta-rows.reduce(function(sum,row) { return sum+row.delta; },0)};
    }

    function getObrContributionRows(result) {
        return result.rows.slice().sort(function(a,b) { return Math.abs(b.delta)-Math.abs(a.delta); });
    }

    function renderObrCategoryContributionsHtml(state) {
        const tabsState = window.__obrReportTabsState;
        const result = getObrCategoryContributions(state);
        const signed = function(value) { return (value > 0 ? '+' : value < 0 ? '−' : '') + formatObrCount(Math.abs(value)); };
        let content = '';
        if (!result) content = '<p class="obr-contribution-note">'+(state.deltaReady ? 'Нет данных за предыдущую календарную неделю для сравнения.' : 'Загружаем данные предыдущей недели…')+'</p>';
        else {
            const rows = getObrContributionRows(result, Number(state.categoryData.total)||0);
            const max = Math.max(1, ...rows.map(function(row) { return Math.abs(row.delta); }));
            const tab = tabsState && (tabsState.tabs[state.tabIdx] || tabsState.tabs[tabsState.activeTabIdx]);
            const label = tab ? tab.weekLabel+' относительно предыдущей недели' : 'Относительно предыдущей недели';
            content = '<p class="obr-contribution-summary">'+escapeObrHtml(label)+'</p>';
            content += rows.length ? '<div class="obr-contribution-scroll" tabindex="0" role="region" aria-label="Вклад всех подкатегорий"><ol class="obr-contribution-diverging">'+rows.map(function(row) {
                const pct = row.percent == null ? (row.delta > 0 ? 'Новая подкатегория' : '—') : (row.percent>0?'+':row.percent<0?'−':'')+formatObrPercent(Math.abs(row.percent).toFixed(1))+'%';
                const type = row.delta>0?'is-up':row.delta<0?'is-down':'is-flat';
                return '<li class="'+type+'" data-contribution-delta="'+row.delta+'" style="--bar-width:'+(Math.abs(row.delta)/max*36)+'%"><div class="obr-contribution-row-heading"><span>'+escapeObrHtml(row.name || 'Без названия')+'</span><span class="obr-contribution-percent">'+pct+'</span></div><div class="obr-contribution-lane"><span class="obr-contribution-bar"></span><strong class="obr-contribution-value">'+signed(row.delta)+'</strong></div></li>';
            }).join('')+'</ol></div>' : '<p class="obr-contribution-note">Нет подкатегорий для сравнения.</p>';
            content += '<div class="obr-contribution-total '+(result.delta>0?'is-up':result.delta<0?'is-down':'is-flat')+'"><span>Итоговое изменение</span><strong>'+signed(result.delta)+'<small>обращений</small></strong></div>';
        }
        return '<section class="obr-analytics-chart-card obr-category-contributions"><h2><i class="fas fa-chart-simple" aria-hidden="true"></i>Вклад подкатегорий в изменение категории</h2>'+content+'</section>';
    }

    function renderObrOverviewChartsHtml(state) {
        return (obrCategoryNavigation.mode === 'category' ? renderObrDynamicsChartHtml(state) : renderObrSubcategoryDynamicsHtml(state)) + renderObrSubcategoryChartHtml(state) + renderObrCategoryContributionsHtml(state);
    }

    function refreshObrOverviewCharts() {
        const tabsState = window.__obrReportTabsState;
        if (!tabsState) return;
        tabsState.tabs.forEach(function(tab, index) {
            const slot = document.querySelector('.obr-report-tab-pane[data-tab-idx="' + index + '"] .obr-analytics-overview-charts');
            if (!slot || !tab.analyticsState) return;
            slot.innerHTML = renderObrOverviewChartsHtml(tab.analyticsState);
            if (slot.dataset.bound === '1') return;
            slot.dataset.bound = '1';
            function selectChartItem(event) {
                if (event.type === 'keydown' && !['Enter', ' '].includes(event.key)) return;
                const target = event.target.closest('[data-chart-tab], [data-chart-sub]');
                if (!target) return;
                if (event.type === 'keydown') {
                    if (target.tagName.toLowerCase() === 'button') return;
                    event.preventDefault();
                }
                if (target.hasAttribute('data-chart-tab')) setActiveObrReportTab(Number(target.dataset.chartTab));
                else selectObrNavigationSubcategory(Number(target.dataset.chartSub));
            }
            slot.addEventListener('click', selectChartItem);
            slot.addEventListener('keydown', selectChartItem);
        });
    }

    function renderObrReportHeadingHtml(categoryData, themeLabel) {
        const summary = String(categoryData && categoryData.category_summary || '').trim();
        return '<div class="obr-analytics-report-heading"><h1><i class="fas ' + getObrCategoryIcon(themeLabel) + '" aria-hidden="true"></i><span>' + escapeObrHtml(themeLabel) + '</span><strong class="obr-category-total">' + formatObrCount(categoryData && categoryData.total || 0) + '</strong></h1>' +
            '<details class="obr-analytics-description obr-category-description-toggle" open><summary><span class="when-open">Скрыть описание</span><span class="when-closed">Раскрыть описание</span></summary><p class="obr-analytics-lead">' + escapeObrHtml(summary || 'Анализ обращений, проблем и ключевых выводов по тематике.') + '</p></details></div>';
    }

    function mountObrAnalyticsMonitorTable(themeLabel) {
        const slot = document.getElementById('obr-report-monitor');
        const tabsState = window.__obrReportTabsState;
        if (!slot || !tabsState) return;
        const tab = tabsState.tabs[tabsState.activeTabIdx];
        const state = tab && tab.analyticsState;
        slot.hidden = false;
        slot.innerHTML = renderObrReportHeadingHtml(state && state.categoryData, themeLabel);
        tabsState.monitorTableHtml = '';
    }

    function updateObrSelectedPeriodDeltas(tabsState) {
        if (!tabsState) return;
        tabsState.tabs.forEach(function(tab, index) {
            const state = tab.analyticsState;
            if (!state) return;
            const previousTab = index > 0 ? tabsState.tabs[index - 1] : null;
            const previousState = previousTab && previousTab.analyticsState;
            state.comparisonHasPrevious = !!previousTab;
            state.comparisonPeriodLabel = previousTab ? previousTab.weekLabel : '';
            state.comparisonReady = !previousTab || !!previousState || previousTab.status === 'error';
            state.weekDelta = null;
            state.subcategoryDeltas = {};
            if (!previousState) return;
            const previousCount = Number(previousState.categoryData.total);
            if (previousCount > 0) state.weekDelta = (Number(state.categoryData.total || 0) - previousCount) / previousCount * 100;
            state.subcats.forEach(function(sub) {
                const normalizedName = String(sub.name || '').trim().toLocaleLowerCase('ru');
                const match = previousState.subcats.find(function(item) { return sub.subcategory_id && item.subcategory_id === sub.subcategory_id; }) ||
                    previousState.subcats.find(function(item) { return String(item.name || '').trim().toLocaleLowerCase('ru') === normalizedName; });
                const count = match ? Number(match.count) : null;
                if (count > 0 && Number.isFinite(Number(sub.count))) state.subcategoryDeltas[getObrSubcategoryKey(sub)] = (Number(sub.count) - count) / count * 100;
            });
        });
    }

    function getObrComparisonCaption(state, hasDelta) {
        if (!state || !state.comparisonHasPrevious) return 'нет предыдущего выбранного периода';
        if (!state.comparisonReady) return 'загрузка периода сравнения';
        return hasDelta ? 'к ' + state.comparisonPeriodLabel : 'нет данных для сравнения';
    }

    function loadObrPreviousWeekDelta(tab, tabsState) {
        const state = tab.analyticsState;
        if (!state) return;
        const previous = parseISOLocal(tab.weekKey);
        previous.setDate(previous.getDate() - 7);
        const previousKey = localISODate(previous);
        if (!catalog.weeks.some(item => item.week_key === previousKey)) {
            state.deltaReady = true;
            return;
        }
        loadBroMonitoringWeekData(previousKey).then(function(data) {
            if (window.__obrReportTabsState !== tabsState || tab.analyticsState !== state) return;
            state.deltaReady = true;
            const previousCategory = data && !data.missing ? findBrokerCategoryData(data.reportRoot, state.themeLabel) : null;
            state.previousCategory = previousCategory;
            renderObrCategoryNavigation();
            refreshObrOverviewCharts();
            const pane = document.querySelector('.obr-report-tab-pane[data-tab-idx="' + state.tabIdx + '"]');
            const hero = pane && pane.querySelector('.obr-analytics-hero');
            if (hero) hero.outerHTML = renderObrAnalyticsHeroHtml(state.categoryData, state.themeLabel, '', countObrMainProblems(state.subcats), state.subcats, { hideHeading: true });
        });
    }

    function renderObrAnalyticsHeroHtml(categoryData, themeLabel, periodText, mainProblemsCount, subcats, options) {
        options = options || {};
        const tabs = window.__obrReportTabsState && window.__obrReportTabsState.tabs || [];
        const tab = tabs.find(function(item) { return item.analyticsState && item.analyticsState.categoryData === categoryData; });
        const state = tab && tab.analyticsState;
        const delta = state && state.weekDelta;
        const hasDelta = delta != null && Number.isFinite(delta);
        const deltaText = hasDelta ? (delta > 0 ? '+' : '') + formatObrPercent(delta.toFixed(2)) + '%' : '—';
        const deltaClass = hasDelta ? (delta > 0 ? ' is-up' : delta < 0 ? ' is-down' : '') : '';
        const deltaCaption = getObrComparisonCaption(state, hasDelta);
        function card(icon, value, label, extra) {
            return '<div class="obr-analytics-kpi' + (extra || '') + '"><span class="obr-analytics-kpi-icon" aria-hidden="true"><i class="fas ' + icon + '"></i></span><div class="obr-analytics-kpi-body"><strong>' + value + '</strong><span>' + label + '</span></div></div>';
        }
        return '<section class="obr-analytics-hero">' +
            (options.hideHeading ? '' : renderObrReportHeadingHtml(categoryData, themeLabel)) +
            '<div class="obr-analytics-kpis">' +
            card('fa-comment-dots', formatObrCount(categoryData.total || 0), 'обращений за период') +
            card('fa-chart-column', formatObrPercent(categoryData.percent) + '%', categoryData.factory ? 'от обращений фабрики' : 'от всех обращений') +
            card('fa-list', formatObrCount(categoryData.total_subcategories != null ? categoryData.total_subcategories : (subcats || []).length), 'подкатегорий в тематике') +
            card('fa-layer-group', mainProblemsCount, 'основные проблемы') +
            card(hasDelta && delta < 0 ? 'fa-arrow-trend-down' : 'fa-arrow-trend-up', deltaText, deltaCaption, ' obr-analytics-kpi-delta' + deltaClass) +
            '</div></section>';
    }

    // Автономный HTML сохраняет переключение недель и подкатегорий.

    function runObrSnapshotExport() {
        const data = JSON.parse(document.getElementById('obr-snapshot-data').textContent);
        const root = document.getElementById('obr-report-view');
        const body = document.getElementById('obr-report-view-body');
        const tree = document.getElementById('obr-category-tree');
        function persist() { document.getElementById('obr-snapshot-data').textContent = JSON.stringify(data).replace(/</g, '\\u003c'); }
        function nav() {
            const summarySlot = document.getElementById('obr-selected-subcategory-summary');
            const selectedCard = root.querySelector('.obr-report-tab-pane.is-active .obr-analytics-subcategory-section > .obr-analytics-detail-card:first-child');
            if (summarySlot) summarySlot.innerHTML = selectedCard ? selectedCard.outerHTML : '';
            const tab = data.tabs[data.active];
            if (!tab) return;
            const category = data.mode === 'category';
            const breadcrumbSub = document.getElementById('obr-report-breadcrumb-subcategory');
            const selectedTitle = !category && selectedCard && selectedCard.querySelector('.obr-analytics-detail-title');
            if (breadcrumbSub) {
                breadcrumbSub.hidden = !selectedTitle;
                breadcrumbSub.textContent = selectedTitle ? ' / ' + selectedTitle.textContent : '';
                breadcrumbSub.classList.toggle('is-active', !!selectedTitle);
                document.getElementById('obr-report-breadcrumb-theme').classList.toggle('is-active', !selectedTitle);
            }
            root.classList.toggle('is-category-overview', category);
            document.getElementById('obr-report-monitor').classList.toggle('is-active', category);
            document.getElementById('obr-report-monitor').setAttribute('aria-pressed', String(category));
            if(category && summarySlot) {
                summarySlot.innerHTML = tab.heading;
                const description = summarySlot.querySelector('.obr-category-description-toggle');
                if (description) description.open = data.descriptionOpen !== false;
            }
            else if(summarySlot && tab.subcategoryKpis) {
                const description = summarySlot.querySelector('.obr-subcategory-description');
                if(description) {
                    const row = document.createElement('div'); row.className = 'obr-subcategory-summary-body';
                    description.parentNode.insertBefore(row, description); row.appendChild(description);
                    row.insertAdjacentHTML('beforeend', tab.subcategoryKpis[tab.selected]);
                }
            }
            const charts = root.querySelector('.obr-report-tab-pane.is-active .obr-analytics-overview-charts');
            if(charts && tab.categoryChart) charts.firstElementChild.outerHTML = category ? tab.categoryChart : tab.subcategoryCharts[tab.selected];
            const list = tree.querySelector('.obr-category-children');
            list.innerHTML = tab.nav.slice(0, data.showAll ? tab.nav.length : 5).join('');
            list.querySelectorAll('[data-sub-index]').forEach(function(button) {
                const active = data.mode !== 'category' && Number(button.dataset.subIndex) === tab.selected;
                button.classList.toggle('is-active', active);
                if (active) button.setAttribute('aria-current', 'true'); else button.removeAttribute('aria-current');
            });
            root.querySelectorAll('.obr-report-tab-pane.is-active [data-donut-sub]').forEach(function(segment) {
                segment.classList.toggle('is-active', data.mode !== 'category' && Number(segment.dataset.donutSub) === tab.selected);
            });
            const old = tree.querySelector('.obr-category-expand');
            if (old) old.remove();
            if (!data.showAll && tab.nav.length > 5) {
                const button = document.createElement('button');
                button.type = 'button'; button.className = 'obr-category-expand'; button.textContent = 'Все подкатегории';
                button.setAttribute('aria-expanded', 'false');
                list.after(button);
            }
        }
        function selectSub(index) {
            const tab = data.tabs[data.active];
            if (!tab || !tab.details[index]) return;
            data.mode = 'subcategory';
            tab.selected = index;
            const pane = root.querySelector('.obr-report-tab-pane.is-active');
            pane.querySelector('.obr-analytics-detail').innerHTML = tab.details[index];
            pane.querySelectorAll('[data-chart-sub]').forEach(function(button) { button.classList.toggle('is-active', Number(button.dataset.chartSub) === index); });
            nav(); body.scrollTop = 0; persist();
        }
        function selectWeek(index) {
            if (!data.tabs[index]) return;
            data.active = index;
            root.querySelectorAll('.obr-report-tab-pane').forEach(function(pane) { pane.classList.toggle('is-active', Number(pane.dataset.tabIdx) === index); });
            root.querySelectorAll('.obr-report-period-tab').forEach(function(button) {
                const active = Number(button.dataset.tabIdx) === index;
                button.classList.toggle('is-active', active); button.setAttribute('aria-selected', String(active));
                if (button.hasAttribute('aria-pressed')) button.setAttribute('aria-pressed', String(active));
            });
            root.querySelectorAll('[data-chart-tab]').forEach(function(bar) { bar.classList.toggle('is-active', Number(bar.dataset.chartTab) === index); });
            root.querySelectorAll('.obr-analytics-bars').forEach(function(svg) {
                const currentLabel = svg.querySelector('rect[data-export-active-label]');
                if (currentLabel) currentLabel.remove();
                const bar = svg.querySelector('[data-chart-tab="' + index + '"]');
                if (!bar) return;
                const label = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
                label.setAttribute('data-export-active-label', '');
                label.setAttribute('x', Number(bar.getAttribute('x')) + Number(bar.getAttribute('width')) / 2 - 29);
                label.setAttribute('y', Number(bar.getAttribute('y')) - 26);
                label.setAttribute('width', '58'); label.setAttribute('height', '22'); label.setAttribute('rx', '8');
                label.setAttribute('fill', '#11141B'); label.setAttribute('stroke', '#4FCA65');
                bar.after(label);
            });
            document.getElementById('obr-report-monitor').innerHTML = data.tabs[index].heading;
            nav(); body.scrollTop = 0; persist();
        }
        function download() {
            const chart = root.querySelector('.obr-report-tab-pane.is-active .obr-analytics-chart-scroll');
            data.scroll = { body: body.scrollTop, nav: tree.scrollTop, chart: chart ? chart.scrollLeft : 0 };
            persist();
            const snapshot = document.documentElement.cloneNode(true);
            const url = URL.createObjectURL(new Blob(['<!DOCTYPE html>\n' + snapshot.outerHTML], { type: 'text/html;charset=utf-8' }));
            const link = document.createElement('a'); link.href = url; link.download = data.filename; link.click();
            setTimeout(function() { URL.revokeObjectURL(url); }, 1000);
        }
        root.addEventListener('toggle', function(event) {
            if (event.target.matches('.obr-category-description-toggle') && event.target.closest('#obr-selected-subcategory-summary') && root.contains(event.target)) {
                data.descriptionOpen = event.target.open; persist();
            }
        }, true);
        root.addEventListener('click', function(event) {
            if(event.target.closest('#obr-report-monitor') && !event.target.closest('details')) { data.mode = 'category'; nav(); body.scrollTop = 0; persist(); return; }
            const button = event.target.closest('button,[data-chart-tab]');
            if (!button) return;
            if (button.matches('.obr-report-period-tab')) selectWeek(Number(button.dataset.tabIdx));
            else if (button.hasAttribute('data-chart-tab')) selectWeek(Number(button.dataset.chartTab));
            else if (button.matches('.obr-category-sub')) selectSub(Number(button.dataset.subIndex));
            else if (button.hasAttribute('data-chart-sub')) selectSub(Number(button.dataset.chartSub));
            else if (button.matches('.obr-category-expand')) { data.showAll = true; nav(); persist(); }
            else if (button.matches('.obr-analytics-accordion-btn')) {
                const panel = document.getElementById(button.getAttribute('aria-controls'));
                if (panel) {
                    const expanded = button.getAttribute('aria-expanded') !== 'true';
                    panel.hidden = !expanded; button.setAttribute('aria-expanded', String(expanded));
                    const icon = button.querySelector('.obr-analytics-accordion-icon i');
                    if (icon) icon.className = 'fas ' + (expanded ? 'fa-chevron-up' : 'fa-chevron-down');
                }
            } else if (button.id === 'obr-report-back-btn') location.href = data.home;
            else if (button.id === 'obr-report-download-btn') download();
        });
        root.addEventListener('keydown', function(event) {
            if ((event.key === 'Enter' || event.key === ' ') && event.target.hasAttribute('data-chart-tab')) { event.preventDefault(); selectWeek(Number(event.target.dataset.chartTab)); }
        });
        const scroll = data.scroll;
        requestAnimationFrame(function() {
            body.scrollTop = scroll.body;
            tree.scrollTop = scroll.nav;
            const chart = root.querySelector('.obr-report-tab-pane.is-active .obr-analytics-chart-scroll');
            if (chart) chart.scrollLeft = scroll.chart;
        });
    }

    async function downloadObrBrokerReportHtml() {
        const source = document.getElementById('obr-report-view');
        const tabsState = window.__obrReportTabsState;
        if (!source || source.hidden || !window.__obrAnalyticsState || !tabsState) {
            alert('Нет данных отчёта для скачивания.'); return;
        }
        const button = document.getElementById('obr-report-download-btn');
        button.disabled = true;
        try {
            const clone = source.cloneNode(true);
            clone.querySelector('#obr-report-download-btn').disabled = false;
            const activePane = source.querySelector('.obr-report-tab-pane.is-active');
            const chart = activePane && activePane.querySelector('.obr-analytics-chart-scroll');
            const filename = 'Обращения_' + sanitizeObrExportFilename(tabsState.themeLabel) + '_' + new Date().toISOString().slice(0, 10) + '.html';
            const data = {
                active: tabsState.activeTabIdx, showAll: obrCategoryNavigation.showAll, mode: obrCategoryNavigation.mode, filename: filename,
                descriptionOpen: obrCategoryNavigation.descriptionOpen.get(tabsState.themeLabel) !== false,
                home: window.location.origin + '/',
                scroll: { body: document.getElementById('obr-report-view-body').scrollTop, nav: document.getElementById('obr-category-tree').scrollTop, chart: chart ? chart.scrollLeft : 0 },
                tabs: tabsState.tabs.map(function(tab, index) {
                    if (!tab.analyticsState) return null;
                    const state = tab.analyticsState;
                    return {
                        selected: state.selectedSubIdx,
                        subcategoryKpis: state.subcats.map(function(sub, i) { return renderObrSubcategoryKpisHtml(Object.assign({}, state, {selectedSubIdx:i})); }),
                        categoryChart: renderObrDynamicsChartHtml(state),
                        subcategoryCharts: state.subcats.map(function(sub, i) { return renderObrSubcategoryDynamicsHtml(Object.assign({}, state, {selectedSubIdx:i})); }),
                        heading: index === tabsState.activeTabIdx ? document.getElementById('obr-report-monitor').innerHTML : renderObrReportHeadingHtml(state.categoryData, state.themeLabel),
                        nav: state.subcats.map(function(sub, subIndex) {
                            const share = sub.share != null ? sub.share : state.categoryData.total ? (sub.count || 0) / state.categoryData.total * 100 : 0;
                            return '<button type="button" class="obr-category-sub" data-sub-index="' + subIndex + '">' + renderObrNavigationTitle(sub, state) + renderObrNavigationShare(share, sub.count) + '</button>';
                        }),
                        details: state.subcats.map(function(sub, subIndex) {
                            return '<section class="obr-analytics-subcategory-section" aria-label="' + escapeObrHtml(sub.name || 'Подкатегория') + '">' + renderObrAnalyticsDetailHtml(sub, state.categoryData.total, { examplesPanelId: state.examplesPanelId + '-sub-' + subIndex }) + '</section>';
                        })
                    };
                })
            };

            const content = clone.outerHTML;
            const serialized = JSON.stringify(data);
            const styles = await exportStyles();
            const sizing = 'html,body{margin:0;padding:0;width:100%;height:100%;overflow:hidden}#obr-modal{display:block;position:static;width:100%;height:100vh;padding:0;margin:0}#obr-modal #obr-report-view{width:100%;height:100%;border-radius:0}';
            const doc = '<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + escapeObrHtml(tabsState.themeLabel) + '</title>' + '<style>' + styles + '\n' + sizing + '</style></head><body><div id="obr-modal" class="obr-is-report-view">' + content + '</div><script id="obr-snapshot-data" type="application/json">' + serialized.replace(/</g, '\\u003c') + '<\/script><script>(' + runObrSnapshotExport.toString() + ')();' + '<\/script></body></html>';
            const url = URL.createObjectURL(new Blob([doc], { type: 'text/html;charset=utf-8' }));
            const link = document.createElement('a'); link.href = url; link.download = filename; document.body.appendChild(link); link.click(); link.remove();
            setTimeout(function() { URL.revokeObjectURL(url); }, 1000);
        } catch (error) {
            console.error('HTML report export failed:', error);
            alert('Не удалось скачать HTML-отчёт. Попробуйте ещё раз.');
        } finally { button.disabled = false; }
    }

    function showObrReportView() {
        if (obrModal) obrModal.classList.add('obr-is-report-view');
        const reportView = document.getElementById('obr-report-view');
        if (reportView) reportView.hidden = false;
    }

    function hideObrReportView() {
        if (obrModal) obrModal.classList.remove('obr-is-report-view');
        setObrReportDownloadVisible(false);
        const reportView = document.getElementById('obr-report-view');
        if (reportView) reportView.hidden = true;
        const reportBody = document.getElementById('obr-report-view-body');
        if (reportBody) reportBody.innerHTML = '';
        const tabsWrap = document.getElementById('obr-report-tabs-wrap');
        if (tabsWrap) tabsWrap.hidden = true;
        const tabsBar = document.getElementById('obr-report-period-tabs');
        if (tabsBar) tabsBar.innerHTML = '';
        const reportMonitor = document.getElementById('obr-report-monitor');
        if (reportMonitor) {
            reportMonitor.hidden = true;
            reportMonitor.innerHTML = '';
        }
        window.__obrAnalyticsState = null;
        window.__obrReportTabsState = null;
    }

    // Навигация, подкатегории и примеры обращений.

    function findBrokerCategoryData(reportRoot, themeLabel) {
        if (!reportRoot || typeof reportRoot !== 'object') return null;
        if (reportRoot[themeLabel]) return reportRoot[themeLabel];
        const keys = Object.keys(reportRoot);
        const exactCi = keys.find(function(key) {
            return key.trim().toLowerCase() === themeLabel.trim().toLowerCase();
        });
        if (exactCi) return reportRoot[exactCi];
        return null;
    }
    const obrCategoryNavigation = { query: '', showAll: false, mode: 'category', selections: new Map(), descriptionOpen: new Map() };

    function getObrCategoryIcon(name) {
        const icons = {
            "Открытие и закрытие счетов": "fa-file-circle-check",
            "Вывод средств": "fa-arrow-right-from-bracket",
            "Налоги и вычеты": "fa-receipt",
            "Брокерский счет (общие вопросы)": "fa-wallet",
            "Квалификация инвесторов": "fa-user-graduate",
            "Отчетность и документы": "fa-file-lines",
            "Комиссии и тарифы": "fa-percent",
            "Пополнение счета": "fa-circle-plus",
            "Торговля акциями и облигациями": "fa-chart-line",
            "Программы лояльности и акции": "fa-gift",
            "Консультации и обучение": "fa-chalkboard-user",
            "Дивиденды и купоны": "fa-coins",
            "ИнвестКопилка": "fa-piggy-bank",
            "Маржинальная торговля": "fa-scale-balanced",
            "Безопасность и доступ": "fa-shield-halved",
            "Мобильное приложение": "fa-mobile-screen-button",
            "Портфель и позиции": "fa-briefcase",
            "Торговый терминал QUIK": "fa-desktop",
            "Срочный рынок (Фьючерсы и опционы)": "fa-stopwatch",
            "Котировки и торговая информация": "fa-chart-column",
            "Цифровые финансовые активы (ЦФА)": "fa-cubes",
            "Валютные операции": "fa-money-bill-transfer",
            "ЕБС (Единый брокерский счет)": "fa-building-columns",
            "Личный кабинет (Веб)": "fa-id-card"
        };
        if (icons[name]) return icons[name];
        if (/Открытие|Брокерский счет|ЕБС/.test(name)) return 'fa-file-invoice';
        if (/Вывод|Пополнение|Валют/.test(name)) return 'fa-money-bill-transfer';
        if (/Налог|Комисси/.test(name)) return 'fa-calculator';
        if (/Торгов|рынок|Котиров/.test(name)) return 'fa-chart-column';
        if (/Портфель|актив|Дивиденд|ИнвестКопилка/.test(name)) return 'fa-layer-group';
        if (/приложение|терминал/.test(name)) return 'fa-gear';
        if (/кабинет|доступ/.test(name)) return 'fa-user-shield';
        if (/документ/.test(name)) return 'fa-file-lines';
        return 'fa-circle-question';
    }

    function getObrSubcategoryKey(sub) {
        return String(sub.subcategory_id || sub.name || '');
    }

    function rememberObrCategorySelection(state) {
        if (!state) return;
        const sub = state.subcats[state.selectedSubIdx];
        obrCategoryNavigation.selections.set(state.themeLabel, sub ? getObrSubcategoryKey(sub) : null);
    }

    function renderObrNavigationTitle(sub, state) {
        const delta = state.subcategoryDeltas && state.subcategoryDeltas[getObrSubcategoryKey(sub)];
        const hasDelta = delta != null && Number.isFinite(delta);
        const label = hasDelta ? (delta > 0 ? '↑ +' : delta < 0 ? '↓ ' : '') + formatObrPercent(delta.toFixed(1)) + '%' : '';
        return '<span class="obr-category-item-head"><span>' + escapeObrHtml(sub.name || 'Без названия') + '</span>' +
            (hasDelta ? '<span class="obr-category-delta' + (delta > 0 ? ' is-up' : delta < 0 ? ' is-down' : '') + '" title="К предыдущему выбранному периоду: ' + escapeObrHtml(state.comparisonPeriodLabel || '') + '">' + label + '</span>' : '') + '</span>';
    }

    function renderObrNavigationShare(value, count) {
        const share = Math.max(0, Math.min(100, Number(value) || 0));
        const label = formatObrPercent(Math.round(share * 10) / 10) + '% · ' + formatObrCount(count || 0);
        return '<span class="obr-category-share">' + label + '</span>' +
            '<span class="obr-category-progress" role="meter" aria-label="Доля обращений тематики" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + share + '"><span style="width:' + share + '%"></span></span>';
    }

    function renderObrSubcategoryKpisHtml(state) {
        const sub = state.subcats[state.selectedSubIdx];
        if (!sub) return '';
        const count = Number(sub.count) || 0;
        const categoryTotal = Number(state.categoryData && state.categoryData.total) || 0;
        const categoryPercent = Number(state.categoryData && state.categoryData.percent) || 0;
        const shareOfCategory = sub.share != null
            ? Number(sub.share)
            : (categoryTotal > 0 ? count / categoryTotal * 100 : 0);
        const shareOfAll = categoryPercent ? shareOfCategory * categoryPercent / 100 : shareOfCategory;
        const delta = state.subcategoryDeltas && state.subcategoryDeltas[getObrSubcategoryKey(sub)];
        const hasDelta = delta != null && Number.isFinite(delta);
        const deltaText = hasDelta ? (delta > 0 ? '+' : '') + formatObrPercent(delta.toFixed(2)) + '%' : '—';
        const deltaClass = hasDelta ? (delta > 0 ? ' is-up' : delta < 0 ? ' is-down' : '') : '';
        const deltaCaption = getObrComparisonCaption(state, hasDelta);
        const shareLabel = state.categoryData && state.categoryData.factory ? 'от обращений фабрики' : 'от всех обращений';
        function card(icon, value, label, extra) {
            return '<div class="obr-analytics-kpi' + (extra || '') + '"><span class="obr-analytics-kpi-icon" aria-hidden="true"><i class="fas ' + icon + '"></i></span><div class="obr-analytics-kpi-body"><strong>' + value + '</strong><span>' + label + '</span></div></div>';
        }
        return '<div class="obr-subcategory-kpis">' +
            card('fa-comment-dots', formatObrCount(count), 'обращений за период') +
            card('fa-chart-column', formatObrPercent(shareOfAll.toFixed(1)) + '%', shareLabel) +
            card('fa-chart-pie', formatObrPercent(shareOfCategory.toFixed(1)) + '%', 'от обращений категории') +
            card(hasDelta && delta < 0 ? 'fa-arrow-trend-down' : 'fa-arrow-trend-up', deltaText, deltaCaption, ' obr-analytics-kpi-delta' + deltaClass) +
            '</div>';
    }

    function mountObrSubcategorySummaryKpis(slot, state) {
        const text = slot.querySelector('.obr-analytics-detail-head-text');
        const description = text && text.querySelector('.obr-subcategory-description');
        if (!description) return;
        const row = document.createElement('div');
        row.className = 'obr-subcategory-summary-body';
        description.parentNode.insertBefore(row, description);
        row.appendChild(description);
        row.insertAdjacentHTML('beforeend', renderObrSubcategoryKpisHtml(state));
    }

    function renderObrCategoryNavigation() {
        const comparisonTabs = window.__obrReportTabsState;
        updateObrSelectedPeriodDeltas(comparisonTabs);
        if (comparisonTabs) comparisonTabs.tabs.forEach(function(tab) {
            const state = tab.analyticsState;
            if (!state) return;
            const pane = document.querySelector('.obr-report-tab-pane[data-tab-idx="' + state.tabIdx + '"]');
            const hero = pane && pane.querySelector('.obr-analytics-hero');
            if (hero) hero.outerHTML = renderObrAnalyticsHeroHtml(state.categoryData, state.themeLabel, '', countObrMainProblems(state.subcats), state.subcats, {hideHeading:true});
        });
        const summarySlot = document.getElementById('obr-selected-subcategory-summary');
        const selectedCard = document.querySelector('.obr-report-tab-pane.is-active .obr-analytics-subcategory-section > .obr-analytics-detail-card:first-child');
        if (summarySlot) summarySlot.innerHTML = selectedCard ? selectedCard.outerHTML : '';
        const tree = document.getElementById('obr-category-tree');
        const status = document.getElementById('obr-category-status');
        const tabsState = window.__obrReportTabsState;
        if (!tree || !tabsState) return;
        const tab = tabsState.tabs[tabsState.activeTabIdx];
        const state = tab && tab.analyticsState;
        const name = tabsState.themeLabel;
        const isCategory = obrCategoryNavigation.mode === 'category';
        const breadcrumbSub = document.getElementById('obr-report-breadcrumb-subcategory');
        const selectedSub = !isCategory && state && state.subcats[state.selectedSubIdx];
        if (breadcrumbSub) {
            breadcrumbSub.hidden = !selectedSub;
            breadcrumbSub.textContent = selectedSub ? ' / ' + selectedSub.name : '';
            breadcrumbSub.classList.toggle('is-active', !!selectedSub);
            document.getElementById('obr-report-breadcrumb-theme').classList.toggle('is-active', !selectedSub);
        }
        document.getElementById('obr-report-view').classList.toggle('is-category-overview', isCategory);
        const monitor = document.getElementById('obr-report-monitor');
        monitor.classList.toggle('is-active', isCategory);
        monitor.setAttribute('role', 'button'); monitor.tabIndex = 0;
        monitor.setAttribute('aria-pressed', String(isCategory));
        if (isCategory && summarySlot) {
            summarySlot.innerHTML = renderObrReportHeadingHtml(state && state.categoryData, name);
            const description = summarySlot.querySelector('.obr-category-description-toggle');
            if (description) description.open = obrCategoryNavigation.descriptionOpen.get(name) !== false;
        }
        else if (state && summarySlot) mountObrSubcategorySummaryKpis(summarySlot, state);
        const query = obrCategoryNavigation.query.trim().toLocaleLowerCase('ru');
        const scrollTop = tree.scrollTop;
        let html = '<div class="obr-category-group is-current"><h2 class="obr-category-list-heading">Подкатегории обращений</h2>';
        if (!state) {
            tree.innerHTML = html + '</div>';
            if (status) status.textContent = tab && tab.status === 'loading'
                ? 'Загрузка подкатегорий…' : 'Подкатегории за эту неделю недоступны.';
            return;
        }
        const matched = state.subcats.map(function(sub, index) { return { sub: sub, index: index }; }).filter(function(item) {
            return !query || String(item.sub.name || '').toLocaleLowerCase('ru').includes(query);
        });
        html += '<div class="obr-category-children" id="obr-category-visible-subcategories">';
        const visible = obrCategoryNavigation.showAll ? matched : matched.slice(0, 5);
        visible.forEach(function(item) {
            const sub = item.sub;
            const active = obrCategoryNavigation.mode === 'subcategory' && state.selectedSubIdx === item.index;
            html += '<button type="button" class="obr-category-sub' + (active ? ' is-active' : '') + '" data-sub-index="' + item.index + '"' + (active ? ' aria-current="true"' : '') + '>' +
                renderObrNavigationTitle(sub, state) + renderObrNavigationShare(sub.share != null ? sub.share : (state.categoryData.total ? (sub.count || 0) / state.categoryData.total * 100 : 0), sub.count) + '</button>';
        });
        html += '</div>';
        if (matched.length > 5 && !obrCategoryNavigation.showAll) {
            html += '<button type="button" class="obr-category-expand" aria-expanded="false" aria-controls="obr-category-visible-subcategories">Все подкатегории</button>';
        }
        tree.innerHTML = html + '</div>';
        tree.scrollTop = scrollTop;
        if (status) status.textContent = query ? (matched.length ? 'Найдено подкатегорий: ' + matched.length : 'Ничего не найдено в выбранной тематике. Измените запрос.') : '';
    }

    function renderObrSelectedDetails(state) {
        if (obrCategoryNavigation.mode === 'category') return '';
        const selected = state.selectedSubIdx === -1 ? state.subcats : [state.subcats[state.selectedSubIdx]];
        return selected.map(function(sub) {
            const index = state.subcats.indexOf(sub);
            return '<section class="obr-analytics-subcategory-section" aria-label="' + escapeObrHtml(sub.name || 'Подкатегория') + '">' +
                renderObrAnalyticsDetailHtml(sub, state.categoryData.total, {
                    examplesPanelId: state.examplesPanelId + '-sub-' + index
                }) + '</section>';
        }).join('');
    }

    function selectObrNavigationSubcategory(index) {
        const tabsState = window.__obrReportTabsState;
        const tab = tabsState && tabsState.tabs[tabsState.activeTabIdx];
        const state = tab && tab.analyticsState;
        if (!state || !Number.isInteger(index) || index < -1 || index >= state.subcats.length) return;
        obrCategoryNavigation.mode = 'subcategory';
        state.selectedSubIdx = index;
        window.__obrAnalyticsState = state;
        refreshObrAnalyticsPanels();
        const body = document.getElementById('obr-report-view-body');
        if (body) body.scrollTop = 0;
    }

    function selectObrCategoryOverview(event) {
        if (event.target.closest('details')) return;
        obrCategoryNavigation.mode = 'category';
        refreshObrOverviewCharts(); renderObrCategoryNavigation();
        const body = document.getElementById('obr-report-view-body');
        if(body) body.scrollTop = 0;
    }
    document.getElementById('obr-selected-subcategory-summary').addEventListener('toggle', function(event) {
        if (!event.target.matches('.obr-category-description-toggle') || !this.contains(event.target)) return;
        const tabsState = window.__obrReportTabsState;
        if (tabsState) obrCategoryNavigation.descriptionOpen.set(tabsState.themeLabel, event.target.open);
    }, true);
    document.getElementById('obr-report-monitor').addEventListener('click', selectObrCategoryOverview);
    document.getElementById('obr-report-monitor').addEventListener('keydown', function(event) {
        if(event.key === 'Enter' || event.key === ' ') { event.preventDefault(); selectObrCategoryOverview(event); }
    });
    const obrCategoryTree = document.getElementById('obr-category-tree');
    if (obrCategoryTree) obrCategoryTree.addEventListener('click', function(event) {
        const expand = event.target.closest('.obr-category-expand');
        if (expand && obrCategoryTree.contains(expand)) {
            obrCategoryNavigation.showAll = true;
            renderObrCategoryNavigation();
            return;
        }
        const button = event.target.closest('button[data-sub-index]');
        if (!button || !obrCategoryTree.contains(button)) return;
        selectObrNavigationSubcategory(Number(button.dataset.subIndex));
    });

    function formatObrPercent(value) {
        if (value == null || value === '') return '0';
        return String(value).replace('.', ',');
    }

    function getObrSeverityClass(severity) {
        const s = String(severity || '').toLowerCase();
        if (s.indexOf('высок') >= 0) return 'severity-high';
        if (s.indexOf('низк') >= 0) return 'severity-low';
        return 'severity-medium';
    }

    function getObrSeverityLabel(severity) {
        const s = String(severity || '').toLowerCase();
        if (s.indexOf('высок') >= 0) return 'Высокая критичность';
        if (s.indexOf('низк') >= 0) return 'Низкая критичность';
        return 'Средняя критичность';
    }

    function formatObrSignalsLabel(count) {
        const n = Math.abs(Number(count) || 0) % 100;
        const n1 = n % 10;
        if (n > 10 && n < 20) return count + ' сигналов';
        if (n1 > 1 && n1 < 5) return count + ' сигнала';
        if (n1 === 1) return count + ' сигнал';
        return count + ' сигналов';
    }

    function countObrMainProblems(subcats) {
        return subcats.reduce(function(total, sub) {
            const deep = sub.deep_analysis || {};
            const problems = Array.isArray(deep.main_problems) ? deep.main_problems : [];
            return total + problems.length;
        }, 0);
    }

    function wireObrSubnavListScroll(nav) {
        if (!nav) return;
        const list = nav.querySelector('.obr-analytics-subnav-list');
        if (!list || list.dataset.scrollBound === '1') return;
        list.dataset.scrollBound = '1';
        list.addEventListener('wheel', function(e) {
            if (list.scrollHeight <= list.clientHeight + 1) return;
            const delta = e.deltaY;
            const atTop = list.scrollTop <= 0;
            const atBottom = list.scrollTop + list.clientHeight >= list.scrollHeight - 1;
            if ((delta < 0 && !atTop) || (delta > 0 && !atBottom)) {
                e.stopPropagation();
            }
        }, { passive: true });
    }

    function getActiveObrReportPane() {
        const activePane = document.querySelector('.obr-report-tab-pane.is-active');
        if (activePane) return activePane;
        return document.getElementById('obr-report-view-body');
    }

    function syncObrAnalyticsStateToActiveTab(state) {
        const tabsState = window.__obrReportTabsState;
        if (tabsState && tabsState.tabs[tabsState.activeTabIdx]) {
            tabsState.tabs[tabsState.activeTabIdx].analyticsState = state;
        }
        window.__obrAnalyticsState = state;
    }

    function renderObrReportPeriodTabs() {
        const tabsState = window.__obrReportTabsState;
        const tabsBar = document.getElementById('obr-report-period-tabs');
        const tabsWrap = document.getElementById('obr-report-tabs-wrap');
        if (!tabsBar || !tabsState) return;
        renderObrCategoryNavigation();
        mountObrAnalyticsMonitorTable(tabsState.themeLabel);
        refreshObrOverviewCharts();
        if (tabsWrap) tabsWrap.hidden = false;
        tabsBar.innerHTML = tabsState.tabs.map(function(tab, idx) {
            const activeClass = idx === tabsState.activeTabIdx ? ' is-active' : '';
            const loadingClass = tab.status === 'loading' ? ' is-loading' : '';
            const errorClass = tab.status === 'error' ? ' is-error' : '';
            return '<button type="button" class="obr-report-period-tab' + activeClass + loadingClass + errorClass + '" data-tab-idx="' + idx + '" role="tab" aria-selected="' + (idx === tabsState.activeTabIdx ? 'true' : 'false') + '">' +
                '<span class="obr-report-period-tab-icon" aria-hidden="true"><i class="fas fa-calendar-days"></i></span>' +
                '<span class="obr-report-period-tab-label">' + escapeObrHtml(tab.weekLabel) + '</span>' +
            '</button>';
        }).join('');
        tabsBar.querySelectorAll('.obr-report-period-tab').forEach(function(btn) {
            btn.addEventListener('click', function() {
                const idx = parseInt(btn.getAttribute('data-tab-idx'), 10);
                if (!isNaN(idx)) setActiveObrReportTab(idx);
            });
        });
    }

    function setActiveObrReportTab(idx) {
        const tabsState = window.__obrReportTabsState;
        if (!tabsState || !tabsState.tabs[idx]) return;
        tabsState.activeTabIdx = idx;
        document.querySelectorAll('.obr-report-tab-pane').forEach(function(pane) {
            const paneIdx = parseInt(pane.getAttribute('data-tab-idx'), 10);
            pane.classList.toggle('is-active', paneIdx === idx);
        });
        renderObrReportPeriodTabs();
        const tab = tabsState.tabs[idx];
        if (tab.analyticsState) {
            const state = tab.analyticsState;
            const remembered = obrCategoryNavigation.selections.get(state.themeLabel);
            if (obrCategoryNavigation.selections.has(state.themeLabel)) {
                const found = state.subcats.findIndex(function(sub) { return getObrSubcategoryKey(sub) === remembered; });
                state.selectedSubIdx = remembered == null || found < 0 ? -1 : found;
                const detail = getActiveObrReportPane().querySelector('.obr-analytics-detail');
                if (detail) detail.innerHTML = renderObrSelectedDetails(state);
            }
        }
        renderObrCategoryNavigation();
        window.__obrAnalyticsState = tab.analyticsState || null;
        refreshObrOverviewCharts();
        if (tab.analyticsState) {
            wireObrAnalyticsInteractions();
            setObrReportDownloadVisible(true);
        } else {
            setObrReportDownloadVisible(false);
        }
    }

    function wireObrAnalyticsInteractions() {
        const state = window.__obrAnalyticsState;
        if (!state) return;
        const pane = getActiveObrReportPane();
        if (!pane) return;
        const nav = pane.querySelector('.obr-analytics-subnav');
        if (nav) {
            wireObrSubnavListScroll(nav);
            nav.querySelectorAll('[data-sub-index]').forEach(function(btn) {
                btn.addEventListener('click', function() {
                    const idx = parseInt(btn.getAttribute('data-sub-index'), 10);
                    if (isNaN(idx)) return;
                    state.selectedSubIdx = idx;
                    refreshObrAnalyticsPanels();
                });
            });
            const showAllBtn = nav.querySelector('#obr-analytics-show-all-subcats, .obr-analytics-subnav-show-all');
            if (showAllBtn) {
                showAllBtn.addEventListener('click', function() {
                    state.showAllSubcategories = true;
                    refreshObrAnalyticsPanels();
                });
            }
        }
        pane.querySelectorAll('.obr-analytics-accordion-btn').forEach(function(btn) {
            if (btn.dataset.accordionBound === '1') return;
            btn.dataset.accordionBound = '1';
            btn.addEventListener('click', function() {
                const targetId = btn.getAttribute('aria-controls');
                const panel = targetId ? pane.querySelector('#' + targetId) : null;
                if (!panel) return;
                const expanded = btn.getAttribute('aria-expanded') === 'true';
                btn.setAttribute('aria-expanded', expanded ? 'false' : 'true');
                if (expanded) {
                    panel.setAttribute('hidden', '');
                } else {
                    panel.removeAttribute('hidden');
                }
                const icon = btn.querySelector('.obr-analytics-accordion-icon i');
                if (icon) {
                    const isExpanded = btn.getAttribute('aria-expanded') === 'true';
                    icon.className = 'fas ' + (isExpanded ? 'fa-chevron-up' : 'fa-chevron-down');
                }
            });
        });
    }

    function renderObrAnalyticsSubnavHtml(subcats, selectedIdx, showAll) {
        const subnavLimit = 3;
        const hasMore = subcats.length > subnavLimit;
        const visibleSubcats = showAll || !hasMore ? subcats : subcats.slice(0, subnavLimit);
        let html = '<h4 class="obr-analytics-subnav-title">ПОДКАТЕГОРИИ ПРИЧИН ОБРАЩЕНИЙ</h4><div class="obr-analytics-subnav-list">';
        visibleSubcats.forEach(function(sub) {
            const index = subcats.indexOf(sub);
            const share = sub.share || 0;
            const width = share > 0 ? Math.max(4, Math.round(share)) : 0;
            html += '<button type="button" class="obr-analytics-subnav-item' + (index === selectedIdx ? ' is-active' : '') + '" data-sub-index="' + index + '">' +
                '<div class="obr-analytics-subnav-item-head">' +
                    '<span class="obr-analytics-subnav-radio" aria-hidden="true"></span>' +
                    '<span class="obr-analytics-subnav-name">' + escapeObrHtml(sub.name || 'Без названия') + '</span>' +
                '</div>' +
                '<div class="obr-analytics-subnav-meta">' +
                    '<span>' + formatObrPercent(share) + '%</span>' +
                    '<span>' + formatObrCount(sub.count || 0) + ' обращений</span>' +
                '</div>' +
                '<div class="obr-analytics-subnav-bar"><div class="obr-analytics-subnav-bar-fill" style="width:' + width + '%"></div></div>' +
            '</button>';
        });
        if (hasMore && !showAll) {
            html += '<button type="button" class="obr-analytics-subnav-show-all" id="obr-analytics-show-all-subcats">Смотреть все подкатегории</button>';
        }
        html += '</div>';
        return html;
    }

    function renderObrSubcategoryDescription(value) {
        const text = String(value || 'Описание подкатегории отсутствует.').trim();
        const sentences = Array.from(text.matchAll(/[.!?]+[»”")]*(?=\s+[А-ЯЁA-Z]|$)/g));
        const third = sentences[2];
        const end = third ? third.index + third[0].length : text.length;
        const first = text.slice(0, end);
        const rest = text.slice(end).trim();
        return '<div class="obr-subcategory-description"><span>' + escapeObrHtml(first) + '</span>' +
            (rest ? ' <details><summary>Подробнее</summary><p>' + escapeObrHtml(rest) + '</p></details>' : '') + '</div>';
    }

    function renderObrAnalyticsDetailHtml(sub, categoryTotal, options) {
        options = options || {};
        const examplesPanelId = options.examplesPanelId || 'obr-analytics-examples-panel';
        if (!sub) {
            return '<div class="obr-report-error">Подкатегория не выбрана.</div>';
        }
        const deep = sub.deep_analysis || {};
        const share = sub.share != null ? formatObrPercent(sub.share) : '0';
        const examples = Array.isArray(deep.report_examples) && deep.report_examples.length
            ? deep.report_examples
            : (Array.isArray(sub.examples) ? sub.examples : []);
        const scenarios = Array.isArray(deep.typical_scenarios) ? deep.typical_scenarios : [];
        const problems = Array.isArray(deep.main_problems) ? deep.main_problems : [];
        const signals = Array.isArray(deep.signals_for_team) ? deep.signals_for_team : [];

        let html = '<div class="obr-analytics-detail-card">' +
            '<div class="obr-analytics-detail-head">' +
                '<div class="obr-analytics-detail-head-left">' +
                    '<span class="obr-analytics-detail-icon"><i class="fas fa-calculator"></i></span>' +
                    '<div class="obr-analytics-detail-head-text">' +
                        '<div class="obr-analytics-detail-title-row">' +
                            '<h2 class="obr-analytics-detail-title">' + escapeObrHtml(sub.name || 'Без названия') + '</h2>' +
                        '</div>' +
                        renderObrSubcategoryDescription(deep.detailed_summary) +
                    '</div>' +
                '</div>' +
            '</div>';

        html += '</div>';

        if (scenarios.length) {
            html += '<div class="obr-analytics-detail-card obr-analytics-scenarios">' +
                '<div class="obr-analytics-scenarios-head"><span class="obr-analytics-detail-icon" aria-hidden="true"><i class="fas fa-route"></i></span><h3 class="obr-analytics-detail-title">Ключевые сценарии</h3></div>' +
                '<div class="obr-analytics-scenarios-grid">';
            scenarios.forEach(function(item, idx) {
                html += '<div class="obr-analytics-scenario-card">' +
                    '<div class="obr-analytics-scenario-card-body">' +
                        '<span class="obr-analytics-scenario-num">' + (idx + 1) + '</span>' +
                        '<div class="obr-analytics-scenario-content">' +
                            '<h4 class="obr-analytics-scenario-title">' + escapeObrHtml(item.scenario || 'Сценарий') + '</h4>' +
                            (item.description ? '<p class="obr-analytics-scenario-text">' + escapeObrHtml(item.description) + '</p>' : '') +
                        '</div>' +
                    '</div>' +
                '</div>';
            });
            html += '</div></div>';
        }

        if (problems.length) {
            html += '<div class="obr-analytics-detail-card obr-analytics-problems">' +
                '<div class="obr-analytics-scenarios-head"><span class="obr-analytics-detail-icon" aria-hidden="true"><i class="fas fa-exclamation-triangle"></i></span><h3 class="obr-analytics-detail-title">Основные проблемы</h3></div>' +
                '<div class="obr-analytics-problems-grid">';
            problems.forEach(function(item) {
                html += '<div class="obr-analytics-problem-card">' +
                    '<div class="obr-analytics-problem-top">' +
                        '<span class="obr-analytics-tag ' + getObrSeverityClass(item.severity) + '">' + escapeObrHtml(getObrSeverityLabel(item.severity)) + '</span>' +
                    '</div>' +
                    '<h4 class="obr-analytics-problem-title">' + escapeObrHtml(item.problem || 'Проблема') + '</h4>' +
                    '<p class="obr-analytics-problem-text">' + escapeObrHtml(item.description || '') + '</p>' +
                '</div>';
            });
            html += '</div></div>';
        }

        if (signals.length) {
            html += '<div class="obr-analytics-detail-card obr-analytics-signals">' +
                '<div class="obr-analytics-signals-layout">' +
                    '<div class="obr-analytics-signals-main">' +
                        '<div class="obr-analytics-signals-head">' +
                            '<h3 class="obr-analytics-section-heading">Что это значит для команды</h3>' +
                            '<span class="obr-analytics-signals-badge">' + escapeObrHtml(formatObrSignalsLabel(signals.length)) + '</span>' +
                        '</div>' +
                        '<div class="obr-analytics-signals-grid">';
            signals.forEach(function(item, idx) {
                html += '<div class="obr-analytics-signal-item">' +
                    '<span class="obr-analytics-signal-icon" aria-hidden="true"><i class="fas fa-bullseye"></i></span>' +
                    '<div>' +
                        '<h4 class="obr-analytics-signal-title">' + escapeObrHtml(item.signal || 'Сигнал') + '</h4>' +
                        '<p class="obr-analytics-signal-text">' + escapeObrHtml(item.description || '') + '</p>' +
                    '</div>' +
                '</div>';
            });
            html += '</div></div></div></div>';
        }

        if (examples.length) {
            html += '<div class="obr-analytics-content-block">' +
                '<button type="button" class="obr-analytics-examples-toggle obr-analytics-accordion-btn" aria-expanded="false" aria-controls="' + examplesPanelId + '">' +
                    '<span class="obr-analytics-section-heading">Примеры обращений</span>' +
                    '<span class="obr-analytics-accordion-icon" aria-hidden="true"><i class="fas fa-chevron-down"></i></span>' +
                '</button>' +
                '<div id="' + examplesPanelId + '" class="obr-analytics-examples-panel" hidden>' +
                '<ul class="obr-analytics-examples-list">';
            examples.forEach(function(example) {
                html += '<li class="obr-analytics-example-card">' +
                    '<span class="obr-analytics-example-icon" aria-hidden="true"><i class="fas fa-bullhorn"></i></span>' +
                    '<span class="obr-analytics-example-text">' + escapeObrHtml(example) + '</span>' +
                '</li>';
            });
            html += '</ul></div></div>';

        }

        return html;
    }

    function refreshObrAnalyticsPanels() {
        const state = window.__obrAnalyticsState;
        if (!state) return;
        if (!state.showAllSubcategories && state.subcats.length > 3 && state.selectedSubIdx >= 3) {
            state.showAllSubcategories = true;
        }
        const pane = getActiveObrReportPane();
        if (!pane) return;
        const nav = pane.querySelector('.obr-analytics-subnav');
        const detail = pane.querySelector('.obr-analytics-detail');
        if (nav) {
            nav.innerHTML = renderObrAnalyticsSubnavHtml(state.subcats, state.selectedSubIdx, state.showAllSubcategories);
        }
        if (detail) {
            detail.innerHTML = renderObrSelectedDetails(state);
        }
        rememberObrCategorySelection(state);
        syncObrAnalyticsStateToActiveTab(state);
        refreshObrOverviewCharts();
        renderObrCategoryNavigation();
        wireObrAnalyticsInteractions();
    }

    function renderBrokerCategoryReportInto(paneEl, categoryData, themeLabel, weekLabel, periodInfo, tabIdx) {
        if (!paneEl) return null;
        const subcats = Array.isArray(categoryData.subcategories) ? categoryData.subcategories.slice() : [];
        subcats.sort(function(a, b) { return (b.count || 0) - (a.count || 0); });
        const periodText = periodInfo && periodInfo.start && periodInfo.end
            ? 'Период: ' + periodInfo.start + ' — ' + periodInfo.end
            : 'Неделя: ' + weekLabel;
        const mainProblemsCount = countObrMainProblems(subcats);
        const examplesPanelId = 'obr-analytics-examples-panel-' + tabIdx;

        if (!subcats.length) {
            paneEl.innerHTML = '<div class="obr-analytics-page"><div class="obr-report-error">Подкатегории для выбранной тематики не найдены.</div></div>';
            return null;
        }

        paneEl.innerHTML =
            '<div class="obr-analytics-page">' +
                renderObrAnalyticsHeroHtml(categoryData, themeLabel, periodText, mainProblemsCount, subcats, { hideHeading: true }) +
                '<div class="obr-analytics-overview-charts"></div>' +
                '<div class="obr-analytics-layout">' +
                    '<div class="obr-analytics-detail"></div>' +
                '</div>' +
            '</div>';

        const analyticsState = {
            categoryData: categoryData,
            themeLabel: themeLabel,
            weekLabel: weekLabel,
            periodInfo: periodInfo,
            subcats: subcats,
            selectedSubIdx: -1,
            showAllSubcategories: true,
            tabIdx: tabIdx,
            examplesPanelId: examplesPanelId
        };
        if (obrCategoryNavigation.selections.has(themeLabel)) {
            const remembered = obrCategoryNavigation.selections.get(themeLabel);
            const found = subcats.findIndex(function(sub) { return getObrSubcategoryKey(sub) === remembered; });
            analyticsState.selectedSubIdx = remembered == null || found < 0 ? -1 : found;
        }
        const nav = paneEl.querySelector('.obr-analytics-subnav');
        const detail = paneEl.querySelector('.obr-analytics-detail');
        if (nav) {
            nav.innerHTML = renderObrAnalyticsSubnavHtml(analyticsState.subcats, analyticsState.selectedSubIdx, analyticsState.showAllSubcategories);
        }
        if (detail) {
            detail.innerHTML = renderObrSelectedDetails(analyticsState);
        }
        mountObrAnalyticsMonitorTable(themeLabel);
        return analyticsState;
    }

    function newObrReportBatchId() {
        return 'obr-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 11);
    }

    function loadBrokerWeekReportIntoTab(themeLabel, weekKey, tabIdx, reportBatchId) {
        const weekToken = weekKeyToFilenameToken(weekKey);
        const pane = document.querySelector('.obr-report-tab-pane[data-tab-idx="' + tabIdx + '"]');
        const tabsState = window.__obrReportTabsState;
        if (!pane || !tabsState || !tabsState.tabs[tabIdx]) return;

        const batchId = reportBatchId
            || (tabsState && tabsState.reportBatchId)
            || newObrReportBatchId();
        const reportUrl = '/api/broker-week-report?week=' + encodeURIComponent(weekToken) +
            '&tribe=' + encodeURIComponent(tabsState.tribe) +
            '&factory=' + encodeURIComponent(tabsState.factory || '') +
            '&week_key=' + encodeURIComponent(weekKey) +
            '&theme=' + encodeURIComponent(themeLabel) +
            '&report_batch_id=' + encodeURIComponent(batchId);
        fetch(reportUrl, { cache: 'no-store' })
            .then(function(res) { return res.json().then(function(data) { return { ok: res.ok, data: data }; }); })
            .then(function(result) {
                if (!window.__obrReportTabsState || window.__obrReportTabsState !== tabsState) return;
                if (!result.ok || !result.data || !result.data.success) {
                    const err = (result.data && result.data.error) ? result.data.error : 'Не удалось загрузить отчёт';
                    tabsState.tabs[tabIdx].status = 'error';
                    tabsState.tabs[tabIdx].error = err;
                    pane.innerHTML = '<div class="obr-report-error">' + escapeObrHtml(err) + '</div>';
                    renderObrReportPeriodTabs();
                    renderObrCategoryNavigation();
                    if (tabIdx === tabsState.activeTabIdx) setObrReportDownloadVisible(false);
                    return;
                }
                const payload = result.data.data || {};
                const reportRoot = payload['отчет_для_команд'] || payload.otchet_dlia_komand || {};
                themeLabel = tabsState.themeLabel;
                const categoryData = findBrokerCategoryData(reportRoot, themeLabel);
                if (!categoryData) {
                    const errText = (tabsState.tribe === 'sbszh' ? 'Операция «' : 'Тематика «') + themeLabel + '» не найдена в JSON за неделю ' + weekToken + '.';
                    tabsState.tabs[tabIdx].status = 'error';
                    tabsState.tabs[tabIdx].error = errText;
                    pane.innerHTML = '<div class="obr-report-error">' + escapeObrHtml(errText) + '</div>';
                    renderObrReportPeriodTabs();
                    renderObrCategoryNavigation();
                    if (tabIdx === tabsState.activeTabIdx) setObrReportDownloadVisible(false);
                    return;
                }
                const period = payload['период_выгрузки'];
                const periodInfo = {start: period['дата_начала'], end: period['дата_окончания']};
                const analyticsState = renderBrokerCategoryReportInto(
                    pane,
                    categoryData,
                    themeLabel,
                    weekToken,
                    periodInfo,
                    tabIdx
                );
                tabsState.tabs[tabIdx].status = analyticsState ? 'ready' : 'error';
                tabsState.tabs[tabIdx].analyticsState = analyticsState;
                loadObrPreviousWeekDelta(tabsState.tabs[tabIdx], tabsState);
                renderObrReportPeriodTabs();
                renderObrCategoryNavigation();
                if (tabIdx === tabsState.activeTabIdx) {
                    window.__obrAnalyticsState = analyticsState;
                    if (analyticsState) {
                        wireObrAnalyticsInteractions();
                        setObrReportDownloadVisible(true);
                    } else {
                        setObrReportDownloadVisible(false);
                    }
                }
            })
            .catch(function(err) {
                if (!window.__obrReportTabsState || window.__obrReportTabsState !== tabsState) return;
                tabsState.tabs[tabIdx].status = 'error';
                tabsState.tabs[tabIdx].error = err.message || String(err);
                pane.innerHTML = '<div class="obr-report-error">Ошибка загрузки: ' + escapeObrHtml(err.message || err) + '</div>';
                renderObrReportPeriodTabs();
                renderObrCategoryNavigation();
                if (tabIdx === tabsState.activeTabIdx) setObrReportDownloadVisible(false);
            });
    }

    function loadAndShowBrokerWeekReports(themeLabel, weekKeys) {
        const sortedWeekKeys = (weekKeys || []).slice().sort();
        if (!sortedWeekKeys.length) return;

        showObrReportView();
        setObrReportDownloadVisible(false);

        const breadcrumbDivision = document.getElementById('obr-report-breadcrumb-division');
        if (breadcrumbDivision) breadcrumbDivision.textContent = obrReportDivisionLabels[getObrReportTribe()] || 'Brokerage';
        const breadcrumbTheme = document.getElementById('obr-report-breadcrumb-theme');
        if (breadcrumbTheme) breadcrumbTheme.textContent = (getObrReportFactory() ? getObrReportFactory() + ' / ' : '') + themeLabel;

        obrCategoryNavigation.query = '';
        obrCategoryNavigation.showAll = false;
        obrCategoryNavigation.mode = 'category';
        obrCategoryNavigation.selections.clear();
        const reportBatchId = newObrReportBatchId();
        window.__obrReportTabsState = {
            tribe: getObrReportTribe(),
            factory: getObrReportFactory(),
            themeLabel: themeLabel,
            reportBatchId: reportBatchId,
            tabs: sortedWeekKeys.map(function(weekKey) {
                return {
                    weekKey: weekKey,
                    weekLabel: weekKeyToFilenameToken(weekKey),
                    analyticsState: null,
                    status: 'loading',
                    error: ''
                };
            }),
            activeTabIdx: sortedWeekKeys.length - 1
        };
        mountObrAnalyticsMonitorTable(themeLabel);
        renderObrReportPeriodTabs();
        renderObrCategoryNavigation();

        const reportBody = document.getElementById('obr-report-view-body');
        if (reportBody) {
            reportBody.innerHTML = sortedWeekKeys.map(function(weekKey, idx) {
                const activeClass = idx === sortedWeekKeys.length - 1 ? ' is-active' : '';
                const weekLabel = weekKeyToFilenameToken(weekKey);
                return '<div class="obr-report-tab-pane' + activeClass + '" data-tab-idx="' + idx + '" role="tabpanel">' +
                    '<div class="obr-report-loading"><span class="loader" style="display:inline-block"></span> Загрузка отчёта за ' + escapeObrHtml(weekLabel) + '...</div>' +
                '</div>';
            }).join('');
        }

        sortedWeekKeys.forEach(function(weekKey, idx) {
            loadBrokerWeekReportIntoTab(themeLabel, weekKey, idx, reportBatchId);
        });
    }

    function updateObrResultsDefaultView() {
        const ready = getObrReportTribe() !== 'sbszh' || !!getObrReportFactory();
        document.getElementById('obr-results-placeholder').hidden = ready;
        document.getElementById('obr-bro-default-table').hidden = !ready;
        broMonitoringRequestId++;
        if (ready) renderBroDefaultResultsTable();
    }

    async function exportStyles() {
        const sheets = [...document.querySelectorAll('link[rel="stylesheet"]')].filter(link =>
            ['analysis.css', 'fonts.css', 'icons.css'].some(name => link.href.endsWith('/' + name))
        );
        const parts = await Promise.all(sheets.map(async link => {
            const response = await fetch(link.href);
            if (!response.ok) throw new Error('Не удалось загрузить стили отчёта');
            return response.text();
        }));
        let css = parts.join('\n');
        const assets = new Set([...css.matchAll(/url\(['"]?(\/static\/[^'")]+)['"]?\)/g)].map(match => match[1]));
        for (const path of assets) {
            const response = await fetch(path);
            if (!response.ok) throw new Error('Не удалось загрузить ресурсы отчёта');
            const blob = await response.blob();
            const value = await new Promise((resolve, reject) => {
                const reader = new FileReader();
                reader.onload = () => resolve(reader.result);
                reader.onerror = reject;
                reader.readAsDataURL(blob);
            });
            css = css.replaceAll(path, value);
        }
        return css;
    }
    const obrReportBackBtn = document.getElementById('obr-report-back-btn');
    if (obrReportBackBtn) {
        obrReportBackBtn.addEventListener('click', function() {
            hideObrReportView();
            updateObrResultsDefaultView();
        });
    }
    const obrReportDownloadBtn = document.getElementById('obr-report-download-btn');
    if (obrReportDownloadBtn) {
        obrReportDownloadBtn.addEventListener('click', function() {
            downloadObrBrokerReportHtml();
        });
    }
})();
