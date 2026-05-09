
    const DASHBOARD_STORAGE_KEY = "analytics_dashboard_state_v1";
    const DASHBOARD_STORAGE_BACKUP_KEY = "analytics_dashboard_state_backup_v1";
    const ZH = {
      noRange: "\u672a\u8bbe\u7f6e\u65f6\u95f4\u8303\u56f4",
      stepPrefix: "\u6b65\u9aa4",
      loadEventsFailed: "\u4e8b\u4ef6\u5217\u8868\u52a0\u8f7d\u5931\u8d25",
      loadFieldsFailed: "\u5b57\u6bb5\u5217\u8868\u52a0\u8f7d\u5931\u8d25",
      userId: "\u7528\u6237ID / user_id",
      delete: "\u5220\u9664",
      event: "\u4e8b\u4ef6\u540d",
      filter: "\u7b5b\u9009",
      collapse: "\u6536\u8d77",
      expand: "\u7b5b\u9009",
      stepName: "\u6b65\u9aa4\u540d",
      filterColumn: "\u7b5b\u9009\u5217",
      operator: "\u8fd0\u7b97\u7b26",
      filterValue: "\u7b5b\u9009\u503c",
      selectEvent: "\u8bf7\u9009\u62e9\u4e8b\u4ef6",
      notSet: "\u4e0d\u8bbe\u7f6e",
      placeholder: "\u4f8b\u5982 1234",
      noFunnelData: "\u5f53\u524d\u6761\u4ef6\u4e0b\u6ca1\u6709\u6f0f\u6597\u7ed3\u679c",
      funnelAria: "\u6f0f\u6597\u56fe",
      funnelMeta: "\u6309\u6b65\u9aa4\u7528\u6237\u6570\u7ed8\u5236\u6a2a\u5411\u6f0f\u6597\uff0c\u5e76\u5c55\u793a\u76f8\u90bb\u6b65\u9aa4\u6e17\u900f\u7387",
      noDailyData: "\u5f53\u524d\u6b65\u9aa4\u6ca1\u6709\u6309\u65e5\u671f\u6e17\u900f\u7387\u7ed3\u679c",
      dailyAria: "\u6b65\u9aa4\u6e17\u900f\u7387\u8d8b\u52bf\u56fe",
      dailyMetaPrefix: "\u6309\u65e5\u671f\u5c55\u793a ",
      dailyMetaSuffix: " \u7684\u6e17\u900f\u7387",
      noData: "\u6682\u65e0\u7ed3\u679c",
      thStep: "\u6b65\u9aa4",
      thEvent: "\u4e8b\u4ef6\u540d",
      thUsers: "\u7528\u6237\u6570",
      thRate: "\u8f6c\u5316\u7387",
      thDate: "\u65e5\u671f",
      thBaseUsers: "\u57fa\u51c6\u7528\u6237\u6570",
      thReachedUsers: "\u8fbe\u5230\u7528\u6237\u6570",
      selectEventEveryStep: "\u8bf7\u4e3a\u6bcf\u4e2a\u6b65\u9aa4\u9009\u62e9\u4e8b\u4ef6\u540d",
      calculating: "\u6b63\u5728\u8ba1\u7b97\u6f0f\u6597...",
      apiFailed: "\u6f0f\u6597\u63a5\u53e3\u8bf7\u6c42\u5931\u8d25",
      queryDone: "\u67e5\u8be2\u5b8c\u6210",
      requestFailed: "\u8bf7\u6c42\u5931\u8d25",
      presetFailed: "\u5e94\u7528\u5feb\u6377\u65f6\u95f4\u5931\u8d25",
      waiting: "\u7b49\u5f85\u67e5\u8be2",
      initFailed: "\u521d\u59cb\u5316\u5931\u8d25",
      saveBoardFailed: "\u4fdd\u5b58\u5230\u770b\u677f\u5931\u8d25",
      saveNeedData: "\u8bf7\u5148\u67e5\u8be2\u51fa\u6f0f\u6597\u56fe\u8868\u540e\u518d\u4fdd\u5b58",
      saveBoardPrompt: "\u8bf7\u8f93\u5165\u76ee\u6807\u770b\u677f\u540d\u79f0",
      saveTitlePrompt: "\u8bf7\u8f93\u5165\u56fe\u8868\u540d\u79f0",
      defaultBoard: "\u9ed8\u8ba4\u770b\u677f",
      savedToBoard: "\u5df2\u4fdd\u5b58\u5230\u770b\u677f\uff1a"
    };

    const state = { eventOptions: [], stepSchemaCache: new Map(), steps: [], result: { summary: [], daily: [] }, filterPanelOpen: new Set() };
    const timePresetEl = document.getElementById("timePreset");
    const startTimeEl = document.getElementById("startTime");
    const endTimeEl = document.getElementById("endTime");
    const windowValueEl = document.getElementById("windowValue");
    const windowUnitEl = document.getElementById("windowUnit");
    const displayModeEl = document.getElementById("displayMode");
    const displayStepEl = document.getElementById("displayStep");
    const stepListEl = document.getElementById("stepList");
    const statusEl = document.getElementById("status");
    const saveDashboardButtonEl = document.getElementById("saveDashboardButton");
    const chartWrapEl = document.getElementById("chartWrap");
    const chartMetaEl = document.getElementById("chartMeta");
    const tableWrapEl = document.getElementById("tableWrap");
    const tableMetaEl = document.getElementById("tableMeta");
    const stepCountEl = document.getElementById("stepCount");
    const metricLabelEl = document.getElementById("metricLabel");
    const toolbarRangeEl = document.getElementById("toolbarRange");

    function setStatus(message) { statusEl.textContent = message; }
    function loadDashboardState() {
      try {
        const storageKeys = [DASHBOARD_STORAGE_KEY, DASHBOARD_STORAGE_BACKUP_KEY];
        for (const storageKey of storageKeys) {
          const raw = localStorage.getItem(storageKey);
          if (!raw) continue;
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed.boards) && parsed.boards.length) return parsed;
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
      const defaultBoard = createDashboardBoard(ZH.defaultBoard);
      const dashboardState = { boards: [defaultBoard], activeBoardId: defaultBoard.id };
      saveDashboardState(dashboardState);
      return dashboardState;
    }
    function getDashboardBoardByName(dashboardState, boardName) {
      return dashboardState.boards.find((item) => item.name === boardName) || null;
    }
    function toDateTimeLocalValue(date) {
      const year = date.getFullYear();
      const month = String(date.getMonth() + 1).padStart(2, "0");
      const day = String(date.getDate()).padStart(2, "0");
      const hours = String(date.getHours()).padStart(2, "0");
      const minutes = String(date.getMinutes()).padStart(2, "0");
      return `${year}-${month}-${day}T${hours}:${minutes}`;
    }
    function formatToolbarRange() {
      if (!startTimeEl.value && !endTimeEl.value) { toolbarRangeEl.textContent = ZH.noRange; return; }
      toolbarRangeEl.textContent = `${startTimeEl.value || "-"} ~ ${endTimeEl.value || "-"}`;
    }
    function getPresetRange(preset) {
      const now = new Date();
      const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 0, 0, 0);
      const endOfYesterday = new Date(startOfToday.getTime() - 60 * 1000);
      const startOfYesterday = new Date(endOfYesterday.getFullYear(), endOfYesterday.getMonth(), endOfYesterday.getDate(), 0, 0, 0);
      if (preset === "today") return { start: startOfToday, end: now };
      if (preset === "yesterday") return { start: startOfYesterday, end: endOfYesterday };
      if (preset === "last7") { const start = new Date(startOfToday); start.setDate(start.getDate() - 7); return { start, end: endOfYesterday }; }
      if (preset === "last14") { const start = new Date(startOfToday); start.setDate(start.getDate() - 14); return { start, end: endOfYesterday }; }
      return null;
    }
    async function applyTimePreset(preset) {
      if (preset === "custom") return;
      const range = getPresetRange(preset);
      if (!range) return;
      startTimeEl.value = toDateTimeLocalValue(range.start);
      endTimeEl.value = toDateTimeLocalValue(range.end);
      formatToolbarRange();
      await refreshEventOptions();
    }
    function createStep(index) {
      return { id: `step_${Date.now()}_${index}`, step_name: `${ZH.stepPrefix}${index + 1}`, event: "", filter_column: "", filter_operator: "=", filter_value: "" };
    }
    function buildGlobalParams() {
      const params = new URLSearchParams();
      if (startTimeEl.value) params.set("start_time", startTimeEl.value);
      if (endTimeEl.value) params.set("end_time", endTimeEl.value);
      return params;
    }
    async function loadEventOptions() {
      const response = await fetch(`/api/funnel-event-options?${buildGlobalParams().toString()}`);
      if (!response.ok) throw new Error(ZH.loadEventsFailed);
      state.eventOptions = await response.json();
    }
    async function loadFieldSchemaForEvent(eventName) {
      const cacheKey = JSON.stringify({ event: eventName || "", start: startTimeEl.value || "", end: endTimeEl.value || "" });
      if (state.stepSchemaCache.has(cacheKey)) return state.stepSchemaCache.get(cacheKey);
      const params = buildGlobalParams();
      if (eventName) params.set("event", eventName);
      const response = await fetch(`/api/funnel-field-schema?${params.toString()}`);
      if (!response.ok) throw new Error(ZH.loadFieldsFailed);
      const rows = await response.json();
      const fields = [...new Set(rows.map((item) => item.col_name))];
      state.stepSchemaCache.set(cacheKey, fields);
      return fields;
    }
    function formatFieldLabel(fieldName) {
      if (!fieldName) return "";
      if (fieldName === "user_id") return ZH.userId;
      return fieldName;
    }
    function refreshDisplayStepOptions() {
      displayStepEl.innerHTML = state.steps.map((step, index) => `<option value="${index + 1}">${step.step_name || `${ZH.stepPrefix}${index + 1}`}</option>`).join("");
      if (!displayStepEl.value && state.steps.length) displayStepEl.value = "1";
    }
    async function renderSteps() {
      stepListEl.innerHTML = "";
      refreshDisplayStepOptions();
      for (const [index, step] of state.steps.entries()) {
        const fields = step.event ? await loadFieldSchemaForEvent(step.event) : [];
        const filterOpen = state.filterPanelOpen.has(step.id);
        const card = document.createElement("div");
        card.className = "step-card";
        card.innerHTML = `
          <div class="step-head">
            <div class="step-main">
              <span class="step-index">${index + 1}</span>
              <strong>${step.step_name}</strong>
            </div>
            ${state.steps.length > 2 ? `<button class="button-danger" type="button" data-remove-step="${step.id}" style="width:64px;height:30px;">${ZH.delete}</button>` : ""}
          </div>
          <div class="step-compact">
            <div class="field">
              <label>${ZH.event}</label>
              <select data-role="event"></select>
            </div>
            <div class="field">
              <label>${ZH.filter}</label>
              <button class="button-secondary" type="button" data-toggle-filter="${step.id}">${filterOpen ? ZH.collapse : ZH.expand}</button>
            </div>
            <div class="field">
              <label>${ZH.stepName}</label>
              <input data-role="step-name" value="${step.step_name}">
            </div>
          </div>
          <div class="step-filter-panel ${filterOpen ? "is-open" : ""}">
            <div class="field">
              <label>${ZH.filterColumn}</label>
              <select data-role="filter-column"></select>
            </div>
            <div class="field">
              <label>${ZH.operator}</label>
              <select data-role="filter-operator">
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
              <label>${ZH.filterValue}</label>
              <input data-role="filter-value" placeholder="${ZH.placeholder}">
            </div>
          </div>
        `;
        const stepNameEl = card.querySelector('[data-role="step-name"]');
        const eventEl = card.querySelector('[data-role="event"]');
        const filterColumnEl = card.querySelector('[data-role="filter-column"]');
        const filterOperatorEl = card.querySelector('[data-role="filter-operator"]');
        const filterValueEl = card.querySelector('[data-role="filter-value"]');
        const toggleFilterButton = card.querySelector("[data-toggle-filter]");
        eventEl.innerHTML = [`<option value="">${ZH.selectEvent}</option>`].concat(state.eventOptions.map((name) => `<option value="${name}">${name}</option>`)).join("");
        eventEl.value = step.event;
        filterColumnEl.innerHTML = [`<option value="">${ZH.notSet}</option>`].concat(fields.map((name) => `<option value="${name}">${formatFieldLabel(name)}</option>`)).join("");
        if (step.filter_column && fields.includes(step.filter_column)) filterColumnEl.value = step.filter_column;
        filterOperatorEl.value = step.filter_operator;
        filterValueEl.value = step.filter_value;
        stepNameEl.addEventListener("input", () => { step.step_name = stepNameEl.value || `${ZH.stepPrefix}${index + 1}`; refreshDisplayStepOptions(); });
        eventEl.addEventListener("change", async () => { step.event = eventEl.value; step.filter_column = ""; await renderSteps(); });
        toggleFilterButton.addEventListener("click", async () => {
          if (state.filterPanelOpen.has(step.id)) state.filterPanelOpen.delete(step.id); else state.filterPanelOpen.add(step.id);
          await renderSteps();
        });
        filterColumnEl.addEventListener("change", () => { step.filter_column = filterColumnEl.value; });
        filterOperatorEl.addEventListener("change", () => { step.filter_operator = filterOperatorEl.value; });
        filterValueEl.addEventListener("input", () => { step.filter_value = filterValueEl.value; });
        const removeButton = card.querySelector("[data-remove-step]");
        if (removeButton) removeButton.addEventListener("click", async () => {
          state.steps = state.steps.filter((item) => item.id !== step.id);
          state.filterPanelOpen.delete(step.id);
          await renderSteps();
        });
        stepListEl.appendChild(card);
      }
      stepCountEl.textContent = String(state.steps.length);
    }
    function buildQueryParams() {
      const params = buildGlobalParams();
      params.set("window_value", windowValueEl.value || "7");
      params.set("window_unit", windowUnitEl.value || "day");
      state.steps.forEach((step) => {
        params.append("step_name", step.step_name || "");
        params.append("step_event", step.event || "");
        params.append("step_filter_column", step.filter_column || "");
        params.append("step_filter_operator", step.filter_operator || "=");
        params.append("step_filter_value", step.filter_value || "");
      });
      return params;
    }
    function getDailyRowsForSelectedStep() {
      const stepIndex = Number(displayStepEl.value || 1);
      return (state.result.daily || []).filter((item) => Number(item.step_index) === stepIndex).sort((a, b) => String(a.cohort_date).localeCompare(String(b.cohort_date)));
    }
    function renderFunnelChart() {
      const rows = state.result.summary || [];
      if (!rows.length) { chartWrapEl.innerHTML = `<div class="empty">${ZH.noFunnelData}</div>`; return; }
      const width = 980;
      const rowHeight = 54;
      const gapHeight = 40;
      const topPadding = 20;
      const labelX = 12;
      const barStartX = 120;
      const maxBarWidth = 820;
      const maxUsers = Math.max(...rows.map((row) => Number(row.users) || 0), 1);
      const height = topPadding + rows.length * rowHeight + Math.max(rows.length - 1, 0) * gapHeight + 20;
      const svgParts = rows.map((row, index) => {
        const users = Number(row.users) || 0;
        const y = topPadding + index * (rowHeight + gapHeight);
        const barWidth = Math.max(14, (users / maxUsers) * maxBarWidth);
        const previousUsers = index > 0 ? (Number(rows[index - 1].users) || 0) : null;
        const stepRate = previousUsers ? users / previousUsers : null;
        const valueX = barStartX + Math.min(barWidth - 10, 52);
        const valueColor = barWidth >= 72 ? "#ffffff" : "#24324a";
        const rateCenterX = barStartX + 38;
        const rateTopY = y - Math.floor(gapHeight / 2) - 12;
        return `
          <g>
            <text x="${labelX}" y="${y + 31}" fill="#24324a" font-size="14" font-weight="600">${row.step_name}</text>
            <rect x="${barStartX}" y="${y + 8}" width="${barWidth}" height="32" fill="rgba(219,92,52,${Math.max(0.54, 0.96 - index * 0.08)})"></rect>
            <text x="${valueX}" y="${y + 29}" text-anchor="middle" fill="${valueColor}" font-size="13" font-weight="700">${users.toLocaleString("zh-CN")}</text>
            ${stepRate === null ? "" : `
              <g>
                <path d="M ${rateCenterX - 32} ${rateTopY} L ${rateCenterX + 32} ${rateTopY} L ${rateCenterX + 32} ${rateTopY + 18} L ${rateCenterX} ${rateTopY + 24} L ${rateCenterX - 32} ${rateTopY + 18} Z" fill="#f3f4f6" stroke="#e5e7eb"></path>
                <text x="${rateCenterX}" y="${rateTopY + 16}" text-anchor="middle" fill="#4b5563" font-size="12" font-weight="700">${(stepRate * 100).toFixed(2)}%</text>
              </g>
            `}
          </g>
        `;
      }).join("");
      chartWrapEl.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${ZH.funnelAria}">${svgParts}</svg>`;
      metricLabelEl.textContent = rows.map((row) => row.step_name).join(" -> ");
      chartMetaEl.textContent = ZH.funnelMeta;
    }
    function renderDailyChart() {
      const rows = getDailyRowsForSelectedStep();
      if (!rows.length) { chartWrapEl.innerHTML = `<div class="empty">${ZH.noDailyData}</div>`; return; }
      const width = 980;
      const height = 430;
      const padding = { top: 28, right: 24, bottom: 42, left: 54 };
      const plotWidth = width - padding.left - padding.right;
      const plotHeight = height - padding.top - padding.bottom;
      const xStep = rows.length > 1 ? plotWidth / (rows.length - 1) : 0;
      const points = rows.map((row, index) => {
        const value = Number(row.rate) || 0;
        const x = padding.left + (rows.length > 1 ? index * xStep : plotWidth / 2);
        const y = padding.top + plotHeight - value * plotHeight;
        return { x, y, label: row.cohort_date, value };
      });
      const polylinePoints = points.map((point) => `${point.x},${point.y}`).join(" ");
      chartWrapEl.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${ZH.dailyAria}"><line x1="${padding.left}" y1="${height - padding.bottom}" x2="${width - padding.right}" y2="${height - padding.bottom}" stroke="#d1d5db" stroke-width="1"></line><line x1="${padding.left}" y1="${padding.top}" x2="${padding.left}" y2="${height - padding.bottom}" stroke="#d1d5db" stroke-width="1"></line><polyline points="${polylinePoints}" fill="none" stroke="#165d7a" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"></polyline>${points.map((point, index) => `<g><circle cx="${point.x}" cy="${point.y}" r="4" fill="#165d7a"></circle><text x="${point.x}" y="${point.y - 10}" text-anchor="middle" fill="#165d7a" font-size="11" font-weight="600">${(point.value * 100).toFixed(2)}%</text><text x="${point.x}" y="${height - 16}" text-anchor="${index === 0 ? "start" : index === points.length - 1 ? "end" : "middle"}" fill="#6b7280" font-size="12">${point.label}</text></g>`).join("")}</svg>`;
      const selected = rows[0]?.step_name || `${ZH.stepPrefix}${displayStepEl.value || 1}`;
      metricLabelEl.textContent = selected;
      chartMetaEl.textContent = `${ZH.dailyMetaPrefix}${selected}${ZH.dailyMetaSuffix}`;
    }
    function renderTable() {
      if (displayModeEl.value === "funnel") {
        const rows = state.result.summary || [];
        if (!rows.length) { tableWrapEl.innerHTML = `<div class="empty" style="min-height:180px;">${ZH.noData}</div>`; tableMetaEl.textContent = "0 rows"; return; }
        tableWrapEl.innerHTML = `<div style="overflow-x:auto;"><table class="detail-table"><thead><tr><th>${ZH.thStep}</th><th>${ZH.thEvent}</th><th>${ZH.thUsers}</th><th>${ZH.thRate}</th></tr></thead><tbody>${rows.map((row) => `<tr><td>${row.step_name}</td><td>${row.event}</td><td>${row.users}</td><td>${(Number(row.rate) * 100).toFixed(2)}%</td></tr>`).join("")}</tbody></table></div>`;
        tableMetaEl.textContent = `${rows.length} rows`;
        return;
      }
      const rows = getDailyRowsForSelectedStep();
      if (!rows.length) { tableWrapEl.innerHTML = `<div class="empty" style="min-height:180px;">${ZH.noData}</div>`; tableMetaEl.textContent = "0 rows"; return; }
      tableWrapEl.innerHTML = `<div style="overflow-x:auto;"><table class="detail-table"><thead><tr><th>${ZH.thDate}</th><th>${ZH.thStep}</th><th>${ZH.thBaseUsers}</th><th>${ZH.thReachedUsers}</th><th>${ZH.thRate}</th></tr></thead><tbody>${rows.map((row) => `<tr><td>${row.cohort_date}</td><td>${row.step_name}</td><td>${row.base_users}</td><td>${row.users}</td><td>${(Number(row.rate) * 100).toFixed(2)}%</td></tr>`).join("")}</tbody></table></div>`;
      tableMetaEl.textContent = `${rows.length} rows`;
    }
    function getWidgetPayloadForDashboard() {
      if (displayModeEl.value === "daily") {
        const rows = getDailyRowsForSelectedStep();
        if (!rows.length) return null;
        const selectedStep = rows[0]?.step_name || `${ZH.stepPrefix}${displayStepEl.value || 1}`;
        return {
          chart_type: "line",
          x_labels: rows.map((row) => String(row.cohort_date ?? "")),
          series: [
            {
              key: "rate",
              label: `${selectedStep}${ZH.dailyMetaSuffix}`,
              color: "#165d7a",
              values: rows.map((row) => Number(row.rate) || 0)
            }
          ],
          title: `${selectedStep}\u6e17\u900f\u7387`,
          tags: ["\u6f0f\u6597\u5206\u6790", "\u6309\u65e5\u671f", selectedStep]
        };
      }

      const rows = state.result.summary || [];
      if (!rows.length) return null;
      return {
        chart_type: "funnel",
        x_labels: rows.map((row) => String(row.step_name ?? "")),
        series: [
          {
            key: "users",
            label: "\u7528\u6237\u6570",
            color: "#db5c34",
            values: rows.map((row) => Number(row.users) || 0)
          }
        ],
        title: "\u6f0f\u6597\u6b65\u9aa4\u8f6c\u5316",
        tags: ["\u6f0f\u6597\u5206\u6790", "\u6f0f\u6597\u56fe", `${rows.length}\u6b65`]
      };
    }
    function saveCurrentChartToDashboard() {
      const payload = getWidgetPayloadForDashboard();
      if (!payload) {
        throw new Error(ZH.saveNeedData);
      }

      const dashboardState = ensureDashboardState();
      const activeBoard = dashboardState.boards.find((board) => board.id === dashboardState.activeBoardId) || dashboardState.boards[0];
      const targetBoardName = window.prompt(ZH.saveBoardPrompt, activeBoard ? activeBoard.name : ZH.defaultBoard);
      if (targetBoardName === null) return;

      const normalizedBoardName = targetBoardName.trim() || ZH.defaultBoard;
      let targetBoard = getDashboardBoardByName(dashboardState, normalizedBoardName);
      if (!targetBoard) {
        targetBoard = createDashboardBoard(normalizedBoardName);
        dashboardState.boards.push(targetBoard);
      }

      dashboardState.activeBoardId = targetBoard.id;
      const widgetTitle = window.prompt(ZH.saveTitlePrompt, payload.title);
      if (widgetTitle === null) return;

      targetBoard.widgets = targetBoard.widgets || [];
      targetBoard.widgets.unshift({
        id: `widget_${Date.now().toString(36)}`,
        model: "funnel_analysis",
        model_name: "\u6f0f\u6597\u5206\u6790",
        title: widgetTitle.trim() || payload.title,
        size: "medium",
        show_labels: true,
        chart_type: payload.chart_type,
        x_labels: payload.x_labels,
        series: payload.series,
        edit_payload: {
          model: "funnel_analysis",
          time_preset: timePresetEl.value,
          start_time: startTimeEl.value,
          end_time: endTimeEl.value,
          window_value: windowValueEl.value,
          window_unit: windowUnitEl.value,
          display_mode: displayModeEl.value,
          display_step: displayStepEl.value,
          steps: state.steps.map((step) => ({
            step_name: step.step_name,
            event: step.event,
            filter_column: step.filter_column,
            filter_operator: step.filter_operator,
            filter_value: step.filter_value
          }))
        },
        tags: payload.tags,
        saved_at: new Date().toISOString()
      });

      saveDashboardState(dashboardState);
      setStatus(`${ZH.savedToBoard}${targetBoard.name}`);
    }
    function refreshView() { if (displayModeEl.value === "daily") renderDailyChart(); else renderFunnelChart(); renderTable(); formatToolbarRange(); }
    async function runQuery() {
      if (state.steps.some((step) => !step.event)) throw new Error(ZH.selectEventEveryStep);
      setStatus(ZH.calculating);
      const response = await fetch(`/api/funnel-query?${buildQueryParams().toString()}`);
      if (!response.ok) throw new Error(ZH.apiFailed);
      state.result = await response.json();
      refreshView();
      setStatus(ZH.queryDone);
    }
    async function refreshEventOptions() { state.stepSchemaCache.clear(); await loadEventOptions(); await renderSteps(); formatToolbarRange(); }
    document.getElementById("addStepButton").addEventListener("click", async () => { state.steps.push(createStep(state.steps.length)); await renderSteps(); });
    document.getElementById("queryButton").addEventListener("click", async () => { try { await runQuery(); } catch (error) { setStatus(error.message || ZH.requestFailed); } });
    saveDashboardButtonEl.addEventListener("click", () => { try { saveCurrentChartToDashboard(); } catch (error) { setStatus(error.message || ZH.saveBoardFailed); } });
    document.getElementById("refreshButton").addEventListener("click", refreshView);
    displayModeEl.addEventListener("change", refreshView);
    displayStepEl.addEventListener("change", refreshView);
    startTimeEl.addEventListener("change", async () => { timePresetEl.value = "custom"; await refreshEventOptions(); });
    endTimeEl.addEventListener("change", async () => { timePresetEl.value = "custom"; await refreshEventOptions(); });
    timePresetEl.addEventListener("change", async () => { try { await applyTimePreset(timePresetEl.value); } catch (error) { setStatus(error.message || ZH.presetFailed); } });
    window.addEventListener("load", async () => { try { state.steps = [createStep(0), createStep(1)]; await refreshEventOptions(); setStatus(ZH.waiting); } catch (error) { setStatus(error.message || ZH.initFailed); } });
  
