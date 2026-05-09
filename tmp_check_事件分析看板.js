
    const SERIES_COLORS = ["#db5c34", "#165d7a", "#228b6d", "#8f4ec9", "#d08c00", "#475569"];
    const DASHBOARD_STORAGE_KEY = "analytics_dashboard_state_v1";
    const DASHBOARD_STORAGE_BACKUP_KEY = "analytics_dashboard_state_backup_v1";
    const DASHBOARD_EDIT_STORAGE_KEY = "analytics_dashboard_edit_payload_v1";

    const state = {
      eventOptions: [],
      analysisCache: new Map(),
      queryRows: [],
      queryResults: new Map(),
      mergedRows: []
    };

    const queryRowsEl = document.getElementById("queryRows");
    const timePresetSelect = document.getElementById("timePreset");
    const startTimeInput = document.getElementById("startTime");
    const endTimeInput = document.getElementById("endTime");
    const formulaInput = document.getElementById("formulaInput");
    const formulaFormatSelect = document.getElementById("formulaFormat");
    const displayModeSelect = document.getElementById("displayMode");
    const chartTypeSelect = document.getElementById("chartType");
    const groupBySelect = document.getElementById("groupBy");
    const showLabelsSelect = document.getElementById("showLabels");
    const refreshButtonEl = document.getElementById("refreshButton");
    const saveDashboardButtonEl = document.getElementById("saveDashboardButton");
    const statusEl = document.getElementById("status");
    const chartWrap = document.getElementById("chartWrap");
    const legendWrap = document.getElementById("legendWrap");
    const tableWrap = document.getElementById("tableWrap");
    const tableMetaEl = document.getElementById("tableMeta");
    const pointCountEl = document.getElementById("pointCount");
    const metricLabelEl = document.getElementById("metricLabel");
    const chartMetaEl = document.getElementById("chartMeta");

    function setStatus(message) {
      statusEl.textContent = message;
    }

    function toDateTimeLocalValue(date) {
      const year = date.getFullYear();
      const month = String(date.getMonth() + 1).padStart(2, "0");
      const day = String(date.getDate()).padStart(2, "0");
      const hours = String(date.getHours()).padStart(2, "0");
      const minutes = String(date.getMinutes()).padStart(2, "0");
      return `${year}-${month}-${day}T${hours}:${minutes}`;
    }

    function getPresetRange(preset) {
      const now = new Date();
      const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 0, 0, 0);
      const endOfYesterday = new Date(startOfToday.getTime() - 60 * 1000);
      const startOfYesterday = new Date(endOfYesterday.getFullYear(), endOfYesterday.getMonth(), endOfYesterday.getDate(), 0, 0, 0);

      if (preset === "today") {
        return { start: startOfToday, end: now };
      }
      if (preset === "yesterday") {
        return { start: startOfYesterday, end: endOfYesterday };
      }
      if (preset === "last7") {
        const start = new Date(startOfToday);
        start.setDate(start.getDate() - 7);
        return { start, end: endOfYesterday };
      }
      if (preset === "last14") {
        const start = new Date(startOfToday);
        start.setDate(start.getDate() - 14);
        return { start, end: endOfYesterday };
      }
      return null;
    }

    async function applyTimePreset(preset) {
      if (preset === "custom") {
        return;
      }
      const range = getPresetRange(preset);
      if (!range) {
        return;
      }
      startTimeInput.value = toDateTimeLocalValue(range.start);
      endTimeInput.value = toDateTimeLocalValue(range.end);
      await refreshEventOptions();
    }

    function loadDashboardState() {
      try {
        const storageKeys = [DASHBOARD_STORAGE_KEY, DASHBOARD_STORAGE_BACKUP_KEY];
        for (const storageKey of storageKeys) {
          const raw = localStorage.getItem(storageKey);
          if (!raw) {
            continue;
          }
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed.boards) && parsed.boards.length) {
            return parsed;
          }
        }
      } catch (error) {
        console.warn("load dashboard state failed", error);
      }
      return null;
    }

    function saveDashboardState(dashboardState) {
      const serialized = JSON.stringify(dashboardState);
      localStorage.setItem(DASHBOARD_STORAGE_KEY, serialized);
      localStorage.setItem(DASHBOARD_STORAGE_BACKUP_KEY, serialized);
    }

    function createDashboardBoard(name) {
      return {
        id: `board_${Date.now().toString(36)}`,
        name,
        widgets: [],
        created_at: new Date().toISOString()
      };
    }

    function ensureDashboardState() {
      const current = loadDashboardState();
      if (current) {
        if (!current.activeBoardId || !current.boards.some((board) => board.id === current.activeBoardId)) {
          current.activeBoardId = current.boards[0].id;
        }
        return current;
      }

      const defaultBoard = createDashboardBoard("默认看板");
      const dashboardState = {
        boards: [defaultBoard],
        activeBoardId: defaultBoard.id
      };
      saveDashboardState(dashboardState);
      return dashboardState;
    }

    function getDashboardBoardByName(dashboardState, boardName) {
      return dashboardState.boards.find((item) => item.name === boardName) || null;
    }

    function loadEditPayload() {
      try {
        const raw = sessionStorage.getItem(DASHBOARD_EDIT_STORAGE_KEY);
        if (!raw) {
          return null;
        }
        const payload = JSON.parse(raw);
        if (payload && payload.model === "event_analysis") {
          return payload;
        }
      } catch (error) {
        console.warn("load edit payload failed", error);
      }
      return null;
    }

    function clearEditPayload() {
      sessionStorage.removeItem(DASHBOARD_EDIT_STORAGE_KEY);
    }

    async function applyEditPayload(payload) {
      if (!payload) {
        return;
      }

      timePresetSelect.value = payload.time_preset || "custom";
      startTimeInput.value = payload.start_time || "";
      endTimeInput.value = payload.end_time || "";
      formulaInput.value = payload.formula || "";
      formulaFormatSelect.value = payload.formula_format || "decimal";
      displayModeSelect.value = payload.display_mode || "formula_first";
      chartTypeSelect.value = payload.chart_type || "line";
      groupBySelect.value = payload.group_by || "event_date";
      showLabelsSelect.value = payload.show_labels ? "show" : "hide";

      state.queryRows = Array.isArray(payload.query_rows)
        ? payload.query_rows.map((row, index) => ({
            id: row.id || `row_${Date.now()}_${index}`,
            alias: row.alias || getAlias(index),
            event: row.event || "",
            aggColumn: row.aggColumn || "",
            aggMethod: row.aggMethod || "",
            filterColumn: row.filterColumn || "",
            filterOperator: row.filterOperator || "=",
            filterValue: row.filterValue || ""
          }))
        : [];

      if (!state.queryRows.length) {
        state.queryRows = [createQueryRowState()];
      }

      await refreshEventOptions();
      renderQueryRows();
      clearEditPayload();
      setStatus("已加载看板中的图表配置");
    }

    function getAlias(index) {
      return String.fromCharCode(65 + index);
    }

    function formatFieldLabel(fieldName) {
      if (!fieldName) {
        return "";
      }
      if (fieldName === "user_id") {
        return "用户ID / user_id";
      }
      return fieldName;
    }

    function getGroupByLabel(groupByValue) {
      if (groupByValue === "event_date") {
        return "日期";
      }
      return formatFieldLabel(groupByValue);
    }

    function buildGlobalParams() {
      const params = new URLSearchParams();
      if (startTimeInput.value) params.set("start_time", startTimeInput.value);
      if (endTimeInput.value) params.set("end_time", endTimeInput.value);
      return params;
    }

    function getAnalysisCacheKey(eventName) {
      return JSON.stringify({
        event: eventName || "",
        start_time: startTimeInput.value || "",
        end_time: endTimeInput.value || ""
      });
    }

    function createQueryRowState() {
      const index = state.queryRows.length;
      return {
        id: `row_${Date.now()}_${index}`,
        alias: getAlias(index),
        event: "",
        aggColumn: "",
        aggMethod: "",
        filterColumn: "",
        filterOperator: "=",
        filterValue: ""
      };
    }

    function normalizeQueryAliases() {
      state.queryRows.forEach((row, index) => {
        row.alias = getAlias(index);
      });
    }

    function renderQueryRows() {
      normalizeQueryAliases();
      queryRowsEl.innerHTML = "";

      state.queryRows.forEach((row) => {
        const rowEl = document.createElement("div");
        rowEl.className = "query-row";
        rowEl.innerHTML = `
          <div class="alias-chip">${row.alias}</div>
          <div class="field">
            <label>事件名</label>
            <select data-role="event"></select>
          </div>
          <div class="field">
            <label>聚合列</label>
            <select data-role="aggColumn"></select>
          </div>
          <div class="field">
            <label>聚合方式</label>
            <select data-role="aggMethod"></select>
          </div>
          <div class="field">
            <label>筛选列</label>
            <select data-role="filterColumn"></select>
          </div>
          <div class="field">
            <label>运算符</label>
            <select data-role="filterOperator">
              <option value="=">=</option>
              <option value="!=">!=</option>
              <option value=">">></option>
              <option value=">=">>=</option>
              <option value="<"><</option>
              <option value="<="><=</option>
              <option value="contains">contains</option>
            </select>
          </div>
          <div class="field">
            <label>筛选值</label>
            <input data-role="filterValue" placeholder="例如 1234">
          </div>
          <div class="field">
            <label>删除</label>
            <button class="button-danger" data-role="remove" type="button">删除</button>
          </div>
        `;

        const eventSelect = rowEl.querySelector('[data-role="event"]');
        const aggColumnSelect = rowEl.querySelector('[data-role="aggColumn"]');
        const aggMethodSelect = rowEl.querySelector('[data-role="aggMethod"]');
        const filterColumnSelect = rowEl.querySelector('[data-role="filterColumn"]');
        const filterOperatorSelect = rowEl.querySelector('[data-role="filterOperator"]');
        const filterValueInput = rowEl.querySelector('[data-role="filterValue"]');
        const removeButton = rowEl.querySelector('[data-role="remove"]');

        eventSelect.innerHTML = ['<option value="">请选择事件</option>']
          .concat(state.eventOptions.map((eventName) => `<option value="${eventName}">${eventName}</option>`))
          .join("");
        eventSelect.value = row.event;

        eventSelect.addEventListener("change", async () => {
          row.event = eventSelect.value;
          row.aggColumn = "";
          row.aggMethod = "";
          row.filterColumn = "";
          await populateQueryRowOptions(row, aggColumnSelect, aggMethodSelect, filterColumnSelect);
        });

        aggColumnSelect.addEventListener("change", async () => {
          row.aggColumn = aggColumnSelect.value;
          await populateMethodOptions(row, aggMethodSelect);
        });

        aggMethodSelect.addEventListener("change", () => {
          row.aggMethod = aggMethodSelect.value;
        });

        filterColumnSelect.addEventListener("change", () => {
          row.filterColumn = filterColumnSelect.value;
        });

        filterOperatorSelect.value = row.filterOperator;
        filterOperatorSelect.addEventListener("change", () => {
          row.filterOperator = filterOperatorSelect.value;
        });

        filterValueInput.value = row.filterValue;
        filterValueInput.addEventListener("input", () => {
          row.filterValue = filterValueInput.value;
        });

        removeButton.addEventListener("click", () => {
          state.queryRows = state.queryRows.filter((item) => item.id !== row.id);
          state.queryResults.delete(row.alias);
          renderQueryRows();
        });

        queryRowsEl.appendChild(rowEl);
        populateQueryRowOptions(row, aggColumnSelect, aggMethodSelect, filterColumnSelect);
      });
    }

    async function loadEventOptions() {
      const response = await fetch(`/api/event-options?${buildGlobalParams().toString()}`);
      if (!response.ok) {
        throw new Error("事件列表接口请求失败");
      }
      state.eventOptions = await response.json();
    }

    async function loadAnalysisForEvent(eventName) {
      if (!eventName) {
        return [];
      }

      const cacheKey = getAnalysisCacheKey(eventName);
      if (state.analysisCache.has(cacheKey)) {
        return state.analysisCache.get(cacheKey);
      }

      const params = buildGlobalParams();
      params.set("event", eventName);
      const response = await fetch(`/api/event-analysis?${params.toString()}`);
      if (!response.ok) {
        throw new Error("字段说明接口请求失败");
      }

      const rows = await response.json();
      state.analysisCache.set(cacheKey, rows);
      return rows;
    }

    async function populateQueryRowOptions(row, aggColumnSelect, aggMethodSelect, filterColumnSelect) {
      if (!row.event) {
        aggColumnSelect.innerHTML = '<option value="">请选择聚合列</option>';
        aggMethodSelect.innerHTML = '<option value="">请选择聚合方式</option>';
        filterColumnSelect.innerHTML = '<option value="">请选择筛选列</option>';
        return;
      }

      const analysisRows = await loadAnalysisForEvent(row.event);
      const dedup = new Map();
      analysisRows.forEach((item) => {
        if (!dedup.has(item.col_name) && item.col_name !== "event_time") {
          dedup.set(item.col_name, item.reason || []);
        }
      });

      const columnNames = Array.from(dedup.keys());
      aggColumnSelect.innerHTML = columnNames
        .map((name) => `<option value="${name}">${formatFieldLabel(name)}</option>`)
        .join("");
      filterColumnSelect.innerHTML = ['<option value="">不设置</option>']
        .concat(
          analysisRows
            .map((item) => item.col_name)
            .filter((value, index, arr) => arr.indexOf(value) === index)
            .map((name) => `<option value="${name}">${formatFieldLabel(name)}</option>`)
        )
        .join("");

      if (!row.aggColumn || !dedup.has(row.aggColumn)) {
        row.aggColumn = columnNames[0] || "";
      }
      aggColumnSelect.value = row.aggColumn;
      if (row.filterColumn) {
        filterColumnSelect.value = row.filterColumn;
      }

      await populateMethodOptions(row, aggMethodSelect, dedup);
    }

    async function populateMethodOptions(row, aggMethodSelect, dedup) {
      let reasonMap = dedup;
      if (!reasonMap) {
        const analysisRows = await loadAnalysisForEvent(row.event);
        reasonMap = new Map();
        analysisRows.forEach((item) => {
          if (!reasonMap.has(item.col_name) && item.col_name !== "event_time") {
            reasonMap.set(item.col_name, item.reason || []);
          }
        });
      }

      const methods = reasonMap.get(row.aggColumn) || [];
      aggMethodSelect.innerHTML = methods.map((name) => `<option value="${name}">${name}</option>`).join("");

      if (!row.aggMethod || !methods.includes(row.aggMethod)) {
        row.aggMethod = methods[0] || "";
      }
      aggMethodSelect.value = row.aggMethod;
    }

    function validateFormula(formula) {
      if (!formula.trim()) {
        return true;
      }
      return /^[A-Z0-9+\-*/().\s]+$/.test(formula);
    }

    function formatNumber(value, formatType = "decimal") {
      if (value == null || !Number.isFinite(Number(value))) {
        return "";
      }

      const numericValue = Number(value);
      if (formatType === "integer") {
        return String(Math.round(numericValue));
      }
      if (formatType === "percent") {
        return `${(numericValue * 100).toFixed(4)}%`;
      }
      return numericValue.toFixed(2);
    }

    function formatSeriesValue(key, value) {
      if (key === "formula_result") {
        return formatNumber(value, formulaFormatSelect.value);
      }
      return value == null || !Number.isFinite(Number(value)) ? "" : Number(value).toFixed(2);
    }

    async function querySingleSeries(row) {
      if (!row.event || !row.aggColumn || !row.aggMethod) {
        throw new Error(`请完整配置 ${row.alias} 的事件、聚合列和聚合方式`);
      }

      const params = buildGlobalParams();
      params.set("event", row.event);
      params.set("agg_column", row.aggColumn);
      params.set("agg_method", row.aggMethod);
      params.set("group_by", groupBySelect.value);
      if (row.filterColumn && row.filterValue !== "") {
        params.set("filter_column", row.filterColumn);
        params.set("filter_operator", row.filterOperator);
        params.set("filter_value", row.filterValue);
      }

      const response = await fetch(`/api/events-query?${params.toString()}`);
      if (!response.ok) {
        throw new Error(`${row.alias} 查询失败`);
      }

      const rows = await response.json();
      state.queryResults.set(row.alias, rows);
      return rows;
    }

    function buildMergedRows() {
      const allDates = new Set();
      state.queryRows.forEach((row) => {
        const rows = state.queryResults.get(row.alias) || [];
        rows.forEach((item) => {
          if (item.group_key !== undefined && item.group_key !== null) {
            allDates.add(String(item.group_key));
          }
        });
      });

      const mergedRows = Array.from(allDates)
        .sort()
        .map((groupKey) => {
          const result = { group_key: groupKey };
          state.queryRows.forEach((row) => {
            const current = (state.queryResults.get(row.alias) || []).find((item) => item.group_key === groupKey);
            result[row.alias] = current ? Number(current.value) || 0 : 0;
          });
          return result;
        });

      const formula = formulaInput.value.trim();
      if (formula) {
        if (!validateFormula(formula)) {
          throw new Error("公式包含非法字符");
        }
        const aliases = state.queryRows.map((row) => row.alias);
        const evaluator = new Function(...aliases, `return ${formula};`);
        mergedRows.forEach((row) => {
          const values = aliases.map((alias) => row[alias] || 0);
          const result = evaluator(...values);
          row.formula_result = Number.isFinite(Number(result)) ? Number(result) : null;
        });
      }

      state.mergedRows = mergedRows;
      return mergedRows;
    }

    function getChartSeries(mergedRows) {
      const mode = displayModeSelect.value;
      const series = state.queryRows.map((row, index) => ({
        key: row.alias,
        label: `${row.alias}: ${row.event} / ${row.aggColumn} / ${row.aggMethod}`,
        color: SERIES_COLORS[index % SERIES_COLORS.length],
        values: mergedRows.map((item) => Number(item[row.alias]) || 0)
      }));

      const hasFormula = formulaInput.value.trim() && mergedRows.some((row) => row.formula_result !== undefined);
      if (hasFormula) {
        const formulaSeries = {
          key: "formula_result",
          label: `公式结果: ${formulaInput.value.trim()}`,
          color: "#111827",
          values: mergedRows.map((item) => item.formula_result == null ? null : Number(item.formula_result))
        };

        if (mode === "formula_only") {
          return [formulaSeries];
        }
        if (mode === "formula_first") {
          return [formulaSeries].concat(series);
        }
      }

      if (mode === "formula_only") {
        return [];
      }
      return series;
    }

    function buildCardChart(series, mergedRows) {
      const primarySeries = series.find((item) => item.values.some((value) => value !== null && Number.isFinite(Number(value))));
      if (!primarySeries || !mergedRows.length) {
        return null;
      }

      const latestIndex = [...primarySeries.values]
        .map((value, index) => ({ value, index }))
        .filter((item) => item.value !== null && Number.isFinite(Number(item.value)))
        .map((item) => item.index)
        .pop();

      if (latestIndex === undefined) {
        return null;
      }

      const latestValue = Number(primarySeries.values[latestIndex]) || 0;
      let previousValue = null;
      for (let index = latestIndex - 1; index >= 0; index -= 1) {
        const current = primarySeries.values[index];
        if (current !== null && Number.isFinite(Number(current))) {
          previousValue = Number(current);
          break;
        }
      }

      const latestLabel = mergedRows[latestIndex]?.group_key ?? "";
      const diff = previousValue === null ? null : latestValue - previousValue;
      const diffRate = previousValue === null || previousValue === 0 ? null : diff / previousValue;

      return {
        label: primarySeries.label,
        color: primarySeries.color,
        latestLabel,
        latestValue,
        previousValue,
        diff,
        diffRate
      };
    }

    function saveCurrentChartToDashboard() {
      if (!state.mergedRows.length) {
        throw new Error("请先查询出图表数据后再保存");
      }

      const series = getChartSeries(state.mergedRows);
      if (!series.length) {
        throw new Error("当前图表没有可保存的序列");
      }
      const cardMetric = chartTypeSelect.value === "card" ? buildCardChart(series, state.mergedRows) : null;

      const dashboardState = ensureDashboardState();
      const activeBoard = dashboardState.boards.find((board) => board.id === dashboardState.activeBoardId) || dashboardState.boards[0];
      const targetBoardName = window.prompt("请输入目标看板名称", activeBoard ? activeBoard.name : "默认看板");
      if (targetBoardName === null) {
        return;
      }

      const normalizedBoardName = targetBoardName.trim() || "默认看板";
      let targetBoard = getDashboardBoardByName(dashboardState, normalizedBoardName);
      if (!targetBoard) {
        targetBoard = createDashboardBoard(normalizedBoardName);
        dashboardState.boards.push(targetBoard);
      }

      dashboardState.activeBoardId = targetBoard.id;

      const defaultTitle = state.queryRows
        .map((row) => `${row.alias}:${row.event || "-"}`)
        .join(" / ") || "事件分析图表";
      const widgetTitle = window.prompt("请输入图表名称", defaultTitle);
      if (widgetTitle === null) {
        return;
      }

      targetBoard.widgets = targetBoard.widgets || [];
      targetBoard.widgets.unshift({
        id: `widget_${Date.now().toString(36)}`,
        model: "event_analysis",
        model_name: "事件分析",
        title: widgetTitle.trim() || defaultTitle,
        size: chartTypeSelect.value === "card" ? "small" : "medium",
        show_labels: showLabelsSelect.value === "show",
        chart_type: chartTypeSelect.value,
        x_labels: state.mergedRows.map((item) => String(item.group_key ?? "")),
        series: series.map((item) => ({
          key: item.key,
          label: item.label,
          color: item.color,
          values: item.values
        })),
        card_metric: cardMetric,
        edit_payload: {
          model: "event_analysis",
          time_preset: timePresetSelect.value,
          start_time: startTimeInput.value,
          end_time: endTimeInput.value,
          formula: formulaInput.value.trim(),
          formula_format: formulaFormatSelect.value,
          display_mode: displayModeSelect.value,
          chart_type: chartTypeSelect.value,
          group_by: groupBySelect.value,
          show_labels: showLabelsSelect.value === "show",
          query_rows: state.queryRows.map((row) => ({
            id: row.id,
            alias: row.alias,
            event: row.event,
            aggColumn: row.aggColumn,
            aggMethod: row.aggMethod,
            filterColumn: row.filterColumn,
            filterOperator: row.filterOperator,
            filterValue: row.filterValue
          }))
        },
        tags: [
          chartTypeSelect.value === "bar" ? "柱状图" : chartTypeSelect.value === "card" ? "卡片图" : "折线图",
          `分组: ${getGroupByLabel(groupBySelect.value)}`,
          formulaInput.value.trim() ? `公式: ${formulaInput.value.trim()}` : "原始序列"
        ],
        saved_at: new Date().toISOString()
      });

      saveDashboardState(dashboardState);
      setStatus(`已保存到看板：${targetBoard.name}`);
    }

    function renderLegend(series) {
      legendWrap.innerHTML = series.map((item) => `
        <span class="legend-item">
          <span class="legend-dot" style="background:${item.color}"></span>
          ${item.label}
        </span>
      `).join("");
    }

    function renderChart(mergedRows) {
      const series = getChartSeries(mergedRows);
      renderLegend(series);

      if (!mergedRows.length || !series.length) {
        chartWrap.innerHTML = '<div class="empty">当前条件下没有可绘制的数据</div>';
        return;
      }

      if (chartTypeSelect.value === "card") {
        const cardMetric = buildCardChart(series, mergedRows);
        if (!cardMetric) {
          chartWrap.innerHTML = '<div class="empty">当前条件下没有可绘制的数据</div>';
          return;
        }
        const diffText = cardMetric.diff === null
          ? "无前一日可对比数据"
          : `${cardMetric.diff >= 0 ? "+" : ""}${formatSeriesValue(series[0].key, cardMetric.diff)}`;
        const diffRateText = cardMetric.diffRate === null
          ? ""
          : `${cardMetric.diffRate >= 0 ? "+" : ""}${(cardMetric.diffRate * 100).toFixed(2)}%`;
        chartWrap.innerHTML = `
          <div style="height:100%;display:grid;place-items:center;padding:24px;">
            <div style="width:min(420px,100%);padding:28px;border-radius:24px;background:linear-gradient(180deg, rgba(255,255,255,0.86), rgba(255,255,255,0.62));border:1px solid rgba(111,100,82,0.12);box-shadow:0 20px 42px rgba(48,42,31,0.12);display:grid;gap:14px;">
              <span style="color:#677184;font-size:13px;">${cardMetric.label}</span>
              <div style="font-size:42px;font-weight:800;color:${cardMetric.color};line-height:1;">${formatSeriesValue(series[0].key, cardMetric.latestValue)}</div>
              <div style="color:#677184;font-size:13px;">${cardMetric.latestLabel}</div>
              <div style="display:flex;justify-content:space-between;gap:12px;font-size:13px;color:#677184;">
                <span>前一日: ${cardMetric.previousValue === null ? "--" : formatSeriesValue(series[0].key, cardMetric.previousValue)}</span>
                <span style="color:${cardMetric.diff !== null && cardMetric.diff < 0 ? "#b42318" : "#0f766e"};">${diffText}${diffRateText ? ` (${diffRateText})` : ""}</span>
              </div>
            </div>
          </div>
        `;
        return;
      }

      const width = 980;
      const height = 380;
      const padding = { top: 28, right: 28, bottom: 42, left: 56 };
      const plotWidth = width - padding.left - padding.right;
      const plotHeight = height - padding.top - padding.bottom;
      const xStep = mergedRows.length > 1 ? plotWidth / (mergedRows.length - 1) : 0;

      const numericValues = series
        .flatMap((item) => item.values)
        .filter((value) => value !== null && Number.isFinite(Number(value)))
        .map((value) => Number(value));

      if (!numericValues.length) {
        chartWrap.innerHTML = '<div class="empty">当前公式没有可绘制的数值结果</div>';
        return;
      }

      const maxValue = Math.max(...numericValues);
      const minValue = Math.min(...numericValues);
      const yRange = maxValue - minValue || 1;

      const paths = series.map((item) => {
        const points = item.values.map((value, index) => {
          if (value === null || !Number.isFinite(Number(value))) {
            return null;
          }
          const x = padding.left + (mergedRows.length > 1 ? index * xStep : plotWidth / 2);
          const y = padding.top + plotHeight - (Number(value) - minValue) / yRange * plotHeight;
          return { x, y, label: mergedRows[index].group_key, value };
        });

        const validPoints = points.filter(Boolean);
        const polylinePoints = validPoints.map((point) => `${point.x},${point.y}`).join(" ");
        const bars = validPoints.map((point) => {
          const barWidth = Math.max(10, Math.min(28, plotWidth / Math.max(mergedRows.length, 12)));
          const barHeight = height - padding.bottom - point.y;
          return `<rect x="${point.x - barWidth / 2}" y="${point.y}" width="${barWidth}" height="${barHeight}" rx="4" fill="${item.color}" opacity="0.82"></rect>`;
        }).join("");
        const circles = validPoints.map((point) => `
          <g>
            ${chartTypeSelect.value === "line" ? `<circle cx="${point.x}" cy="${point.y}" r="4" fill="${item.color}"></circle>` : ""}
            ${showLabelsSelect.value === "show" ? `<text x="${point.x}" y="${point.y - 10}" text-anchor="middle" fill="${item.color}" font-size="11" font-weight="600">
              ${formatSeriesValue(item.key, point.value)}
            </text>` : ""}
            <title>${item.label} | ${point.label}: ${formatSeriesValue(item.key, point.value)}</title>
          </g>
        `).join("");

        return `
          ${chartTypeSelect.value === "bar" ? bars : `<polyline points="${polylinePoints}" fill="none" stroke="${item.color}" stroke-width="${item.key === "formula_result" ? 4 : 3}" stroke-linecap="round" stroke-linejoin="round" opacity="${item.key === "formula_result" ? 1 : 0.9}"></polyline>`}
          ${circles}
        `;
      }).join("");

      const xAxisLabels = mergedRows.map((row, index) => {
        const x = padding.left + (mergedRows.length > 1 ? index * xStep : plotWidth / 2);
        const anchor = index === 0 ? "start" : index === mergedRows.length - 1 ? "end" : "middle";
        return `
          <text x="${x}" y="${height - 16}" text-anchor="${anchor}" fill="#677184" font-size="12">
            ${row.group_key}
          </text>
        `;
      }).join("");

      chartWrap.innerHTML = `
        <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="事件聚合图表">
          <line x1="${padding.left}" y1="${height - padding.bottom}" x2="${width - padding.right}" y2="${height - padding.bottom}" stroke="#bcae96" stroke-width="1"></line>
          <line x1="${padding.left}" y1="${padding.top}" x2="${padding.left}" y2="${height - padding.bottom}" stroke="#bcae96" stroke-width="1"></line>
          ${paths}
          ${xAxisLabels}
        </svg>
      `;
    }

    function renderTable(mergedRows) {
      if (!mergedRows.length) {
        tableWrap.innerHTML = '<div class="empty" style="height: 180px;">暂无结果</div>';
        tableMetaEl.textContent = "0 rows";
        return;
      }

      const columns = ["group_key"]
        .concat(state.queryRows.map((row) => row.alias))
        .concat(formulaInput.value.trim() ? ["formula_result"] : []);

      const headerHtml = columns.map((column) => `<th>${column}</th>`).join("");
      const rowsHtml = mergedRows.map((row) => `
        <tr>${columns.map((column) => {
          if (column === "group_key") {
            return `<td>${row[column] ?? ""}</td>`;
          }
          return `<td>${formatSeriesValue(column, row[column])}</td>`;
        }).join("")}</tr>
      `).join("");

      tableWrap.innerHTML = `
        <table>
          <thead><tr>${headerHtml}</tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      `;
      tableMetaEl.textContent = `${mergedRows.length} rows`;
    }

    function refreshView() {
      renderChart(state.mergedRows);
      renderTable(state.mergedRows);
      pointCountEl.textContent = String(state.mergedRows.length);
      if (chartTypeSelect.value === "card") {
        chartMetaEl.textContent = `卡片图 · ${getGroupByLabel(groupBySelect.value)} · 展示最后一个分组值与前一分组对比`;
        return;
      }
      chartMetaEl.textContent = formulaInput.value.trim()
        ? `公式: ${formulaInput.value.trim()} · ${getGroupByLabel(groupBySelect.value)}`
        : `原始序列 · ${getGroupByLabel(groupBySelect.value)}`;
    }

    async function runQuery() {
      if (!state.queryRows.length) {
        throw new Error("请至少添加一个事件条件");
      }

      setStatus("正在查询多事件序列...");
      state.queryResults.clear();
      await Promise.all(state.queryRows.map((row) => querySingleSeries(row)));
      const mergedRows = buildMergedRows();
      refreshView();
      metricLabelEl.textContent = state.queryRows.map((row) => row.alias).join(", ");
      setStatus("查询完成");
    }

    async function refreshEventOptions() {
      state.analysisCache.clear();
      await loadEventOptions();
      renderQueryRows();
    }

    function addQueryRow() {
      if (state.queryRows.length >= 6) {
        setStatus("最多支持 6 个事件序列");
        return;
      }
      state.queryRows.push(createQueryRowState());
      renderQueryRows();
    }

    document.getElementById("addQueryButton").addEventListener("click", addQueryRow);
    document.getElementById("queryButton").addEventListener("click", async () => {
      try {
        await runQuery();
      } catch (error) {
        setStatus(error.message || "请求失败");
      }
    });
    refreshButtonEl.addEventListener("click", () => {
      refreshView();
    });
    if (saveDashboardButtonEl) {
      saveDashboardButtonEl.addEventListener("click", () => {
        try {
          saveCurrentChartToDashboard();
        } catch (error) {
          setStatus(error.message || "保存到看板失败");
        }
      });
    }

    startTimeInput.addEventListener("change", async () => {
      try {
        timePresetSelect.value = "custom";
        await refreshEventOptions();
      } catch (error) {
        setStatus(error.message || "刷新事件列表失败");
      }
    });

    endTimeInput.addEventListener("change", async () => {
      try {
        timePresetSelect.value = "custom";
        await refreshEventOptions();
      } catch (error) {
        setStatus(error.message || "刷新事件列表失败");
      }
    });

    timePresetSelect.addEventListener("change", async () => {
      try {
        await applyTimePreset(timePresetSelect.value);
      } catch (error) {
        setStatus(error.message || "应用快捷时间失败");
      }
    });

    window.addEventListener("load", async () => {
      try {
        await loadEventOptions();
        const editPayload = loadEditPayload();
        if (editPayload) {
          await applyEditPayload(editPayload);
        } else {
          addQueryRow();
        }
      } catch (error) {
        setStatus(error.message || "初始化失败");
      }
    });
  
