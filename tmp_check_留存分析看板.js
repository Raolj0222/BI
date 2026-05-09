
    const DASHBOARD_STORAGE_KEY = "analytics_dashboard_state_v1";
    const DASHBOARD_STORAGE_BACKUP_KEY = "analytics_dashboard_state_backup_v1";
    const DASHBOARD_EDIT_STORAGE_KEY = "analytics_dashboard_edit_payload_v1";
    const timePresetEl = document.getElementById("timePreset");
    const startEventEl = document.getElementById("startEvent");
    const endEventEl = document.getElementById("endEvent");
    const startTimeEl = document.getElementById("startTime");
    const endTimeEl = document.getElementById("endTime");
    const maxDayEl = document.getElementById("maxDay");
    const startFilterColumnEl = document.getElementById("startFilterColumn");
    const startFilterOperatorEl = document.getElementById("startFilterOperator");
    const startFilterValueEl = document.getElementById("startFilterValue");
    const endFilterColumnEl = document.getElementById("endFilterColumn");
    const endFilterOperatorEl = document.getElementById("endFilterOperator");
    const endFilterValueEl = document.getElementById("endFilterValue");
    const displayModeEl = document.getElementById("displayMode");
    const displayDayEl = document.getElementById("displayDay");
    const refreshButtonEl = document.getElementById("refreshButton");
    const saveDashboardButtonEl = document.getElementById("saveDashboardButton");
    const statusEl = document.getElementById("status");
    const chartWrap = document.getElementById("chartWrap");
    const tableWrap = document.getElementById("tableWrap");
    const chartMetaEl = document.getElementById("chartMeta");
    const tableMetaEl = document.getElementById("tableMeta");
    const pointCountEl = document.getElementById("pointCount");
    const metricLabelEl = document.getElementById("metricLabel");

    let retentionRows = [];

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

    function formatFieldLabel(fieldName) {
      if (!fieldName) {
        return "";
      }
      if (fieldName === "user_id") {
        return "用户ID / user_id";
      }
      return fieldName;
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
      startTimeEl.value = toDateTimeLocalValue(range.start);
      endTimeEl.value = toDateTimeLocalValue(range.end);
      await bootstrap();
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
        if (payload && payload.model === "retention_analysis") {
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

      timePresetEl.value = payload.time_preset || "custom";
      startTimeEl.value = payload.start_time || "";
      endTimeEl.value = payload.end_time || "";
      maxDayEl.value = payload.max_day || "7";
      displayModeEl.value = payload.display_mode || "default";
      displayDayEl.value = payload.display_day ?? "";
      startFilterOperatorEl.value = payload.start_filter_operator || "=";
      startFilterValueEl.value = payload.start_filter_value || "";
      endFilterOperatorEl.value = payload.end_filter_operator || "=";
      endFilterValueEl.value = payload.end_filter_value || "";

      await bootstrap();

      startEventEl.value = payload.start_event || "";
      endEventEl.value = payload.end_event || "";
      await refreshFilterSchemas();

      startFilterColumnEl.value = payload.start_filter_column || "";
      endFilterColumnEl.value = payload.end_filter_column || "";
      clearEditPayload();
      setStatus("已加载看板中的图表配置");
    }

    function buildParams() {
      const params = new URLSearchParams();
      if (startEventEl.value) params.set("start_event", startEventEl.value);
      if (endEventEl.value) params.set("end_event", endEventEl.value);
      if (startTimeEl.value) params.set("start_time", startTimeEl.value);
      if (endTimeEl.value) params.set("end_time", endTimeEl.value);
      params.set("max_day", maxDayEl.value || "7");

      if (startFilterColumnEl.value && startFilterValueEl.value !== "") {
        params.set("start_filter_column", startFilterColumnEl.value);
        params.set("start_filter_operator", startFilterOperatorEl.value);
        params.set("start_filter_value", startFilterValueEl.value);
      }

      if (endFilterColumnEl.value && endFilterValueEl.value !== "") {
        params.set("end_filter_column", endFilterColumnEl.value);
        params.set("end_filter_operator", endFilterOperatorEl.value);
        params.set("end_filter_value", endFilterValueEl.value);
      }

      return params;
    }

    async function loadEventOptions() {
      const params = new URLSearchParams();
      if (startTimeEl.value) params.set("start_time", startTimeEl.value);
      if (endTimeEl.value) params.set("end_time", endTimeEl.value);

      const response = await fetch(`/api/retention-event-options?${params.toString()}`);
      if (!response.ok) {
        throw new Error("事件列表接口请求失败");
      }

      const rows = await response.json();
      const options = ['<option value="">请选择事件</option>']
        .concat(rows.map((eventName) => `<option value="${eventName}">${eventName}</option>`))
        .join("");

      const currentStart = startEventEl.value;
      const currentEnd = endEventEl.value;
      startEventEl.innerHTML = options;
      endEventEl.innerHTML = options;
      if (currentStart) startEventEl.value = currentStart;
      if (currentEnd) endEventEl.value = currentEnd;
    }

    async function loadFieldSchemaForEvent(eventName, targetSelect, currentValue = "") {
      const params = new URLSearchParams();
      if (eventName) params.set("event", eventName);
      if (startTimeEl.value) params.set("start_time", startTimeEl.value);
      if (endTimeEl.value) params.set("end_time", endTimeEl.value);

      const response = await fetch(`/api/retention-field-schema?${params.toString()}`);
      if (!response.ok) {
        throw new Error("字段列表接口请求失败");
      }

      const rows = await response.json();
      const uniqueFields = [...new Set(rows.map((item) => item.col_name))];
      const options = ['<option value="">不设置</option>']
        .concat(uniqueFields.map((name) => `<option value="${name}">${formatFieldLabel(name)}</option>`))
        .join("");

      targetSelect.innerHTML = options;
      if (currentValue && uniqueFields.includes(currentValue)) {
        targetSelect.value = currentValue;
      }
    }

    async function refreshFilterSchemas() {
      await Promise.all([
        loadFieldSchemaForEvent(startEventEl.value, startFilterColumnEl, startFilterColumnEl.value),
        loadFieldSchemaForEvent(endEventEl.value, endFilterColumnEl, endFilterColumnEl.value),
      ]);
    }

    function getSelectedRetentionDay() {
      if (displayDayEl.value === "") {
        return 1;
      }
      return Math.max(0, Math.min(Number(displayDayEl.value), 30));
    }

    function getDisplayRows() {
      if (!retentionRows.length) {
        return [];
      }

      const selectedDay = getSelectedRetentionDay();
      if (displayModeEl.value === "cohort_day") {
        return retentionRows
          .filter((row) => Number(row.day_offset) === selectedDay)
          .map((row) => ({
            x_label: row.cohort_date,
            retention_rate: Number(row.retention_rate) || 0,
            retained_users: Number(row.retained_users) || 0,
            cohort_users: Number(row.cohort_users) || 0,
          }))
          .sort((a, b) => String(a.x_label).localeCompare(String(b.x_label)));
      }

      const grouped = new Map();
      retentionRows.forEach((row) => {
        const day = Number(row.day_offset);
        if (!grouped.has(day)) {
          grouped.set(day, { retained_users: 0, cohort_users: 0 });
        }
        const current = grouped.get(day);
        current.retained_users += Number(row.retained_users) || 0;
        current.cohort_users += Number(row.cohort_users) || 0;
      });

      return Array.from(grouped.entries())
        .sort((a, b) => a[0] - b[0])
        .map(([day, value]) => ({
          x_label: `D${day}`,
          retention_rate: value.cohort_users ? value.retained_users / value.cohort_users : 0,
          retained_users: value.retained_users,
          cohort_users: value.cohort_users,
        }));
    }

    function getDetailRows() {
      if (!retentionRows.length) {
        return [];
      }

      const selectedDay = getSelectedRetentionDay();
      return retentionRows
        .filter((row) => Number(row.day_offset) === selectedDay)
        .map((row) => ({
          date: row.cohort_date,
          cohort_users: Number(row.cohort_users) || 0,
          retained_users: Number(row.retained_users) || 0,
          retention_rate: Number(row.retention_rate) || 0,
        }))
        .sort((a, b) => String(a.date).localeCompare(String(b.date)));
    }

    function saveCurrentChartToDashboard() {
      const displayRows = getDisplayRows();
      if (!displayRows.length) {
        throw new Error("请先查询出留存图表后再保存");
      }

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

      const selectedDay = getSelectedRetentionDay();
      const defaultTitle = displayModeEl.value === "cohort_day"
        ? `${startEventEl.value || "-"} 到 ${endEventEl.value || "-"} 第 ${selectedDay} 日留存`
        : `${startEventEl.value || "-"} 到 ${endEventEl.value || "-"} 留存曲线`;
      const widgetTitle = window.prompt("请输入图表名称", defaultTitle);
      if (widgetTitle === null) {
        return;
      }

      targetBoard.widgets = targetBoard.widgets || [];
      targetBoard.widgets.unshift({
        id: `widget_${Date.now().toString(36)}`,
        model: "retention_analysis",
        model_name: "留存分析",
        title: widgetTitle.trim() || defaultTitle,
        size: "medium",
        show_labels: true,
        chart_type: "line",
        x_labels: displayRows.map((row) => String(row.x_label ?? "")),
        series: [
          {
            key: "retention_rate",
            label: displayModeEl.value === "cohort_day" ? `${selectedDay}日留存率` : "留存率",
            color: "#cf5f35",
            values: displayRows.map((row) => Number(row.retention_rate) || 0)
          }
        ],
        edit_payload: {
          model: "retention_analysis",
          time_preset: timePresetEl.value,
          start_event: startEventEl.value,
          end_event: endEventEl.value,
          start_time: startTimeEl.value,
          end_time: endTimeEl.value,
          max_day: maxDayEl.value,
          start_filter_column: startFilterColumnEl.value,
          start_filter_operator: startFilterOperatorEl.value,
          start_filter_value: startFilterValueEl.value,
          end_filter_column: endFilterColumnEl.value,
          end_filter_operator: endFilterOperatorEl.value,
          end_filter_value: endFilterValueEl.value,
          display_mode: displayModeEl.value,
          display_day: displayDayEl.value
        },
        tags: [
          "留存分析",
          displayModeEl.value === "cohort_day" ? `第 ${selectedDay} 日` : "默认曲线",
          `${startEventEl.value || "-"} -> ${endEventEl.value || "-"}`
        ],
        saved_at: new Date().toISOString()
      });

      saveDashboardState(dashboardState);
      setStatus(`已保存到看板：${targetBoard.name}`);
    }

    function renderChart(rows) {
      if (!rows.length) {
        chartWrap.innerHTML = '<div class="empty">当前条件下没有数据</div>';
        return;
      }

      const values = rows.map((row) => Number(row.retention_rate) || 0);
      const maxValue = Math.max(...values, 1);
      const width = 920;
      const height = 360;
      const padding = { top: 28, right: 24, bottom: 42, left: 54 };
      const plotWidth = width - padding.left - padding.right;
      const plotHeight = height - padding.top - padding.bottom;
      const xStep = rows.length > 1 ? plotWidth / (rows.length - 1) : 0;

      const points = rows.map((row, index) => {
        const x = padding.left + (rows.length > 1 ? index * xStep : plotWidth / 2);
        const y = padding.top + plotHeight - ((Number(row.retention_rate) || 0) / maxValue) * plotHeight;
        return { x, y, label: row.x_label, value: row.retention_rate };
      });

      const polylinePoints = points.map((point) => `${point.x},${point.y}`).join(" ");
      const circles = points.map((point) => `
        <g>
          <circle cx="${point.x}" cy="${point.y}" r="4" fill="#cf5f35"></circle>
          <text x="${point.x}" y="${point.y - 10}" text-anchor="middle" fill="#cf5f35" font-size="11" font-weight="600">
            ${(Number(point.value) * 100).toFixed(2)}%
          </text>
          <title>${point.label}: ${(Number(point.value) * 100).toFixed(2)}%</title>
        </g>
      `).join("");

      const xAxisLabels = points.map((point, index) => `
        <text x="${point.x}" y="${height - 16}" text-anchor="${index === 0 ? "start" : index === points.length - 1 ? "end" : "middle"}" fill="#677184" font-size="12">
          ${point.label}
        </text>
      `).join("");

      chartWrap.innerHTML = `
        <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="留存曲线">
          <line x1="${padding.left}" y1="${height - padding.bottom}" x2="${width - padding.right}" y2="${height - padding.bottom}" stroke="#bcae96" stroke-width="1"></line>
          <line x1="${padding.left}" y1="${padding.top}" x2="${padding.left}" y2="${height - padding.bottom}" stroke="#bcae96" stroke-width="1"></line>
          <polyline points="${polylinePoints}" fill="none" stroke="#cf5f35" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"></polyline>
          ${circles}
          ${xAxisLabels}
        </svg>
      `;
    }

    function renderTable() {
      const rows = getDetailRows();
      const selectedDay = getSelectedRetentionDay();

      if (!rows.length) {
        tableWrap.innerHTML = '<div class="empty" style="height: 180px;">暂无结果</div>';
        tableMetaEl.textContent = "0 rows";
        return;
      }

      const bodyHtml = rows.map((row) => `
        <tr>
          <td>${row.date}</td>
          <td>${row.cohort_users}</td>
          <td>${row.retained_users}</td>
          <td>${(Number(row.retention_rate) * 100).toFixed(2)}%</td>
        </tr>
      `).join("");

      tableWrap.innerHTML = `
        <table>
          <thead>
            <tr>
              <th>日期</th>
              <th>开始事件用户数</th>
              <th>${selectedDay}日留存用户</th>
              <th>留存率</th>
            </tr>
          </thead>
          <tbody>${bodyHtml}</tbody>
        </table>
      `;
      tableMetaEl.textContent = `${rows.length} rows`;
    }

    function refreshView() {
      const displayRows = getDisplayRows();
      const selectedDay = getSelectedRetentionDay();
      renderChart(displayRows);
      renderTable();
      pointCountEl.textContent = String(displayRows.length);

      if (displayModeEl.value === "cohort_day") {
        metricLabelEl.textContent = `第 ${selectedDay} 日留存`;
        chartMetaEl.textContent = `按日期展示第 ${selectedDay} 日留存`;
        return;
      }

      metricLabelEl.textContent = `${startEventEl.value || "-"} -> ${endEventEl.value || "-"}`;
      chartMetaEl.textContent = `默认展示 0-${Math.min(Number(maxDayEl.value || 7), 30)} 日留存曲线，明细表显示第 ${selectedDay} 日`;
    }

    async function runQuery() {
      if (!startEventEl.value || !endEventEl.value) {
        throw new Error("开始事件和结束事件不能为空");
      }

      setStatus("正在计算留存...");
      const response = await fetch(`/api/retention-query?${buildParams().toString()}`);
      if (!response.ok) {
        throw new Error("留存接口请求失败");
      }

      retentionRows = await response.json();
      refreshView();
      setStatus("查询完成");
    }

    async function bootstrap() {
      await loadEventOptions();
      await refreshFilterSchemas();
    }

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
    saveDashboardButtonEl.addEventListener("click", () => {
      try {
        saveCurrentChartToDashboard();
      } catch (error) {
        setStatus(error.message || "保存到看板失败");
      }
    });

    startEventEl.addEventListener("change", async () => {
      try {
        startFilterColumnEl.value = "";
        await loadFieldSchemaForEvent(startEventEl.value, startFilterColumnEl);
      } catch (error) {
        setStatus(error.message || "开始事件字段加载失败");
      }
    });

    endEventEl.addEventListener("change", async () => {
      try {
        endFilterColumnEl.value = "";
        await loadFieldSchemaForEvent(endEventEl.value, endFilterColumnEl);
      } catch (error) {
        setStatus(error.message || "结束事件字段加载失败");
      }
    });

    startTimeEl.addEventListener("change", () => {
      timePresetEl.value = "custom";
      bootstrap();
    });
    endTimeEl.addEventListener("change", () => {
      timePresetEl.value = "custom";
      bootstrap();
    });
    timePresetEl.addEventListener("change", async () => {
      try {
        await applyTimePreset(timePresetEl.value);
      } catch (error) {
        setStatus(error.message || "应用快捷时间失败");
      }
    });

    window.addEventListener("load", async () => {
      try {
        await bootstrap();
        const editPayload = loadEditPayload();
        if (editPayload) {
          await applyEditPayload(editPayload);
        }
      } catch (error) {
        setStatus(error.message || "初始化失败");
      }
    });
  
