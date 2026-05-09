
    const DASHBOARD_STORAGE_KEY = "analytics_dashboard_state_v1";
    const DASHBOARD_STORAGE_BACKUP_KEY = "analytics_dashboard_state_backup_v1";
    const DASHBOARD_EDIT_STORAGE_KEY = "analytics_dashboard_edit_payload_v1";
    let draggingWidgetId = null;
    let editingWidgetId = null;

    function createBoard(name) {
      const slug = Date.now().toString(36);
      return {
        id: `board_${slug}`,
        name,
        widgets: [],
        created_at: new Date().toISOString()
      };
    }

    function saveState(state) {
      const serialized = JSON.stringify(state);
      localStorage.setItem(DASHBOARD_STORAGE_KEY, serialized);
      localStorage.setItem(DASHBOARD_STORAGE_BACKUP_KEY, serialized);
    }

    function ensureState() {
      try {
        const storageKeys = [DASHBOARD_STORAGE_KEY, DASHBOARD_STORAGE_BACKUP_KEY];
        for (const storageKey of storageKeys) {
          const raw = localStorage.getItem(storageKey);
          if (!raw) {
            continue;
          }
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed.boards) && parsed.boards.length) {
            if (!parsed.activeBoardId || !parsed.boards.some((board) => board.id === parsed.activeBoardId)) {
              parsed.activeBoardId = parsed.boards[0].id;
            }
            return parsed;
          }
        }
      } catch (error) {
        console.warn("load dashboard state failed", error);
      }

      const defaultBoard = createBoard("榛樿鐪嬫澘");
      const state = {
        boards: [defaultBoard],
        activeBoardId: defaultBoard.id
      };
      saveState(state);
      return state;
    }

    function getActiveBoard(state) {
      return state.boards.find((board) => board.id === state.activeBoardId) || state.boards[0];
    }

    function normalizeWidget(widget) {
      return {
        ...widget,
        size: ["small", "medium", "large"].includes(widget.size) ? widget.size : "medium",
        show_labels: Boolean(widget.show_labels)
      };
    }

    function moveWidget(widgets, fromId, toId) {
      const nextWidgets = widgets.map(normalizeWidget);
      const fromIndex = nextWidgets.findIndex((item) => item.id === fromId);
      const toIndex = nextWidgets.findIndex((item) => item.id === toId);
      if (fromIndex < 0 || toIndex < 0 || fromIndex === toIndex) {
        return nextWidgets;
      }
      const [moved] = nextWidgets.splice(fromIndex, 1);
      nextWidgets.splice(toIndex, 0, moved);
      return nextWidgets;
    }

    function formatSavedAt(value) {
      if (!value) return "";
      const date = new Date(value);
      if (Number.isNaN(date.getTime())) return "";
      return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")} ${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}`;
    }

    function getWidgetSeriesDisplayLabel(widget, item) {
      const rawLabel = String(item?.label || item?.key || "");
      const rawKey = String(item?.key || "");

      if (rawKey === "formula_result") {
        return "鍏紡缁撴灉";
      }

      if (widget.model === "event_analysis") {
        const alias = rawKey || rawLabel.split(":")[0].trim();
        return alias || "搴忓垪";
      }

      return rawLabel || rawKey || "搴忓垪";
    }

    function buildChartSvg(widget) {
      const labels = Array.isArray(widget.x_labels) ? widget.x_labels : [];
      const series = Array.isArray(widget.series) ? widget.series : [];
      if (widget.chart_type === "card") {
        const metric = widget.card_metric;
        if (!metric) {
          return '<div class="empty-state" style="height:100%;padding:0;"><span>鏆傛棤鍗＄墖鏁版嵁</span></div>';
        }
        const diffColor = metric.diff !== null && metric.diff < 0 ? "#b42318" : "#0f766e";
        const diffText = metric.diff === null ? "鏃犲墠涓€鏃ュ彲瀵规瘮鏁版嵁" : `${metric.diff >= 0 ? "+" : ""}${metric.diff}`;
        const diffRateText = metric.diffRate === null || metric.diffRate === undefined ? "" : `${metric.diffRate >= 0 ? "+" : ""}${(Number(metric.diffRate) * 100).toFixed(2)}%`;
        return `
          <div class="metric-card">
            <span class="metric-label">${widget.title || getWidgetSeriesDisplayLabel(widget, { key: metric.key, label: metric.label }) || "鍗＄墖鍥?}</span>
            <div class="metric-value" style="color:${metric.color || "#db5c34"};">${metric.latestValue ?? "--"}</div>
            <span class="metric-date">${metric.latestLabel || ""}</span>
            <div class="metric-compare">
              <span>鍓嶄竴鏃? ${metric.previousValue == null ? "--" : metric.previousValue}</span>
              <span style="color:${diffColor};">${diffText}${diffRateText ? ` (${diffRateText})` : ""}</span>
            </div>
          </div>
        `;
      }
      if (!labels.length || !series.length) {
        return '<div class="empty-state" style="height:100%;padding:0;"><span>鏆傛棤鍙覆鏌撳浘琛?/span></div>';
      }

      if (widget.chart_type === "funnel") {
        const funnelSeries = series[0];
        const funnelValues = Array.isArray(funnelSeries?.values)
          ? funnelSeries.values.map((value) => Number(value) || 0)
          : [];
        if (!labels.length || !funnelValues.length) {
          return '<div class="empty-state" style="height:100%;padding:0;"><span>閺嗗倹妫ら崣顖涜閺屾挸娴樼悰?/span></div>';
        }
        const width = 820;
        const rowHeight = 44;
        const gapHeight = 34;
        const topPadding = 18;
        const labelX = 12;
        const barStartX = 110;
        const maxBarWidth = 680;
        const maxValue = Math.max(...funnelValues, 1);
        const height = topPadding + labels.length * rowHeight + Math.max(labels.length - 1, 0) * gapHeight + 20;
        const parts = labels.map((label, index) => {
          const currentValue = funnelValues[index] || 0;
          const previousValue = index > 0 ? (funnelValues[index - 1] || 0) : null;
          const rate = previousValue ? currentValue / previousValue : null;
          const y = topPadding + index * (rowHeight + gapHeight);
          const barWidth = Math.max(14, (currentValue / maxValue) * maxBarWidth);
          const valueX = barStartX + Math.min(barWidth - 10, 48);
          const rateCenterX = barStartX + 36;
          const rateTopY = y - Math.floor(gapHeight / 2) - 10;
          const barColor = funnelSeries?.color || "#db5c34";
          return `
            <g>
              <text x="${labelX}" y="${y + 28}" fill="#24324a" font-size="14" font-weight="600">${label}</text>
              <rect x="${barStartX}" y="${y + 6}" width="${barWidth}" height="28" fill="${barColor}" opacity="${Math.max(0.56, 0.96 - index * 0.08)}"></rect>
              <text x="${valueX}" y="${y + 25}" text-anchor="middle" fill="${barWidth >= 72 ? "#ffffff" : "#24324a"}" font-size="12" font-weight="700">${currentValue}</text>
              ${rate === null ? "" : `
                <g>
                  <path d="M ${rateCenterX - 30} ${rateTopY} L ${rateCenterX + 30} ${rateTopY} L ${rateCenterX + 30} ${rateTopY + 16} L ${rateCenterX} ${rateTopY + 22} L ${rateCenterX - 30} ${rateTopY + 16} Z" fill="#f3f4f6" stroke="#e5e7eb"></path>
                  <text x="${rateCenterX}" y="${rateTopY + 14}" text-anchor="middle" fill="#4b5563" font-size="11" font-weight="700">${(rate * 100).toFixed(2)}%</text>
                </g>
              `}
            </g>
          `;
        }).join("");
        return `
          <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${widget.title || "濠曞繑鏋熼崶?}">
            ${parts}
          </svg>
        `;
      }

      const width = 820;
      const height = 280;
      const padding = { top: 24, right: 24, bottom: 40, left: 50 };
      const plotWidth = width - padding.left - padding.right;
      const plotHeight = height - padding.top - padding.bottom;
      const chartType = widget.chart_type === "bar" ? "bar" : "line";
      const xStep = labels.length > 1 ? plotWidth / (labels.length - 1) : 0;

      const values = series
        .flatMap((item) => Array.isArray(item.values) ? item.values : [])
        .filter((value) => value !== null && value !== undefined && Number.isFinite(Number(value)))
        .map((value) => Number(value));

      if (!values.length) {
        return '<div class="empty-state" style="height:100%;padding:0;"><span>鏆傛棤鍙覆鏌撳浘琛?/span></div>';
      }

      const maxValue = Math.max(...values);
      const minValue = Math.min(...values);
      const yRange = maxValue - minValue || 1;

      const seriesSvg = series.map((item) => {
        const points = labels.map((label, index) => {
          const rawValue = Array.isArray(item.values) ? item.values[index] : null;
          if (rawValue === null || rawValue === undefined || !Number.isFinite(Number(rawValue))) {
            return null;
          }
          const x = padding.left + (labels.length > 1 ? index * xStep : plotWidth / 2);
          const y = padding.top + plotHeight - ((Number(rawValue) - minValue) / yRange) * plotHeight;
          return { x, y, value: Number(rawValue), label };
        }).filter(Boolean);

        if (!points.length) {
          return "";
        }

        const polyline = `<polyline points="${points.map((point) => `${point.x},${point.y}`).join(" ")}" fill="none" stroke="${item.color || "#db5c34"}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"></polyline>`;
        const circles = points.map((point) => `
          <g>
            ${chartType === "line" ? `<circle cx="${point.x}" cy="${point.y}" r="4" fill="${item.color || "#db5c34"}"></circle>` : ""}
            ${widget.show_labels ? `<text x="${point.x}" y="${point.y - 10}" text-anchor="middle" fill="${item.color || "#db5c34"}" font-size="11" font-weight="600">${point.value}</text>` : ""}
            <title>${getWidgetSeriesDisplayLabel(widget, item)}: ${point.label} / ${point.value}</title>
          </g>
        `).join("");
        const bars = points.map((point) => {
          const barWidth = Math.max(10, Math.min(28, plotWidth / Math.max(labels.length, 12)));
          const barHeight = height - padding.bottom - point.y;
          return `
            <g>
              <rect x="${point.x - barWidth / 2}" y="${point.y}" width="${barWidth}" height="${barHeight}" rx="4" fill="${item.color || "#db5c34"}" opacity="0.84"></rect>
              ${widget.show_labels ? `<text x="${point.x}" y="${point.y - 10}" text-anchor="middle" fill="${item.color || "#db5c34"}" font-size="11" font-weight="600">${point.value}</text>` : ""}
            </g>
          `;
        }).join("");

        return chartType === "bar" ? `${bars}${circles}` : `${polyline}${circles}`;
      }).join("");

      const xLabels = labels.map((label, index) => {
        const x = padding.left + (labels.length > 1 ? index * xStep : plotWidth / 2);
        const anchor = index === 0 ? "start" : index === labels.length - 1 ? "end" : "middle";
        return `<text x="${x}" y="${height - 14}" text-anchor="${anchor}" fill="#677184" font-size="12">${label}</text>`;
      }).join("");

      return `
        <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${widget.title || "鍥捐〃"}">
          <line x1="${padding.left}" y1="${height - padding.bottom}" x2="${width - padding.right}" y2="${height - padding.bottom}" stroke="#bcae96" stroke-width="1"></line>
          <line x1="${padding.left}" y1="${padding.top}" x2="${padding.left}" y2="${height - padding.bottom}" stroke="#bcae96" stroke-width="1"></line>
          ${seriesSvg}
          ${xLabels}
        </svg>
      `;
    }

    function getWidgetAnalysisPath(widget) {
      if (widget.model === "event_analysis") {
        return "/event-analysis";
      }
      if (widget.model === "retention_analysis") {
        return "/retention-analysis";
      }
      if (widget.model === "funnel_analysis") {
        return "/funnel-analysis";
      }
      return null;
    }

    function jumpToAnalysis(widgetId) {
      const state = ensureState();
      const board = getActiveBoard(state);
      const widget = (board.widgets || []).find((item) => item.id === widgetId);
      if (!widget) {
        return;
      }
      const targetPath = getWidgetAnalysisPath(widget);
      if (!targetPath) {
        return;
      }
      if (widget.edit_payload) {
        sessionStorage.setItem(DASHBOARD_EDIT_STORAGE_KEY, JSON.stringify(widget.edit_payload));
      }
      window.location.href = targetPath;
    }

    function renderBoardList(state) {
      const keyword = document.getElementById("searchInput").value.trim().toLowerCase();
      const boardListEl = document.getElementById("boardList");
      const boards = state.boards.filter((board) => !keyword || board.name.toLowerCase().includes(keyword));

      boardListEl.innerHTML = boards.map((board) => `
        <button class="board-item ${board.id === state.activeBoardId ? "active" : ""}" type="button" data-board-id="${board.id}">
          <strong>${board.name}</strong>
          <span>${(board.widgets || []).length} 寮犲浘琛?/span>
        </button>
      `).join("");

      boardListEl.querySelectorAll("[data-board-id]").forEach((button) => {
        button.addEventListener("click", () => {
          const nextState = ensureState();
          nextState.activeBoardId = button.dataset.boardId;
          saveState(nextState);
          render();
        });
      });
    }

    function renderWidgets(board) {
      const container = document.getElementById("widgetContainer");
      const boardTitleInput = document.getElementById("boardTitleInput");
      const widgets = (board.widgets || []).map(normalizeWidget);
      board.widgets = widgets;
      boardTitleInput.value = board.name;
      document.getElementById("boardMeta").textContent = `${widgets.length} 寮犲浘琛╜;

      if (!widgets.length) {
        container.innerHTML = `
          <section class="empty-state">
            <strong>褰撳墠鐪嬫澘杩樻病鏈夊浘琛?/strong>
            <span>杩涘叆浜嬩欢鍒嗘瀽銆佺暀瀛樺垎鏋愭垨婕忔枟鍒嗘瀽锛屾煡璇㈠悗鐐瑰嚮鈥滀繚瀛樺埌鐪嬫澘鈥濓紝鍥捐〃灏变細鍑虹幇鍦ㄨ繖閲屻€?/span>
          </section>
        `;
        return;
      }

      container.innerHTML = `
        <section class="widget-grid">
          ${widgets.map((widget) => `
            <article class="widget size-${widget.size} ${widget.chart_type === "card" ? "card-widget" : ""}" draggable="true" data-widget-id="${widget.id}">
              <div class="widget-head">
                <div class="widget-title">
                  <h3>${widget.title || "鏈懡鍚嶅浘琛?}</h3>
                  <span>${widget.model_name || widget.model || ""} 路 ${formatSavedAt(widget.saved_at)}</span>
                </div>
                <div class="widget-actions">
                  ${widget.chart_type === "card" ? "" : `
                  <div class="size-group">
                    <button class="size-button ${widget.size === "small" ? "active" : ""}" type="button" data-size-widget="${widget.id}" data-size-value="small">灏?/button>
                    <button class="size-button ${widget.size === "medium" ? "active" : ""}" type="button" data-size-widget="${widget.id}" data-size-value="medium">涓?/button>
                    <button class="size-button ${widget.size === "large" ? "active" : ""}" type="button" data-size-widget="${widget.id}" data-size-value="large">澶?/button>
                  </div>
                  `}
                  <button class="jump-button" type="button" title="鍥炲埌鍒嗘瀽椤电紪杈? data-open-analysis="${widget.id}">鈰嫯</button>
                  ${widget.chart_type === "card" ? "" : `
                  <button class="ghost-button edit-button" type="button" data-edit-widget="${widget.id}">淇敼</button>
                  <button class="danger-button" type="button" data-delete-widget="${widget.id}">鍒犻櫎</button>
                  `}
                </div>
              </div>
              ${editingWidgetId === widget.id && widget.chart_type !== "card" ? `
                <div class="widget-editor">
                  <label>
                    鍥捐〃鍚嶇О
                    <input type="text" value="${widget.title || ""}" data-edit-field="title" data-edit-id="${widget.id}">
                  </label>
                  <label>
                    鍥捐〃绫诲瀷
                    <select data-edit-field="chart_type" data-edit-id="${widget.id}">
                      <option value="line" ${widget.chart_type === "line" ? "selected" : ""}>鎶樼嚎鍥?/option>
                      <option value="bar" ${widget.chart_type === "bar" ? "selected" : ""}>鏌辩姸鍥?/option>
                      <option value="funnel" ${widget.chart_type === "funnel" ? "selected" : ""}>婕忔枟鍥?/option>
                      <option value="card" ${widget.chart_type === "card" ? "selected" : ""}>鍗＄墖鍥?/option>
                    </select>
                  </label>
                  <label>
                    鏁版嵁鏍囩
                    <select data-edit-field="show_labels" data-edit-id="${widget.id}">
                      <option value="false" ${widget.show_labels ? "" : "selected"}>闅愯棌</option>
                      <option value="true" ${widget.show_labels ? "selected" : ""}>鏄剧ず</option>
                    </select>
                  </label>
                  <button class="primary-inline" type="button" data-save-widget="${widget.id}">淇濆瓨</button>
                  <button class="ghost-button" type="button" data-cancel-widget="${widget.id}">鍙栨秷</button>
                </div>
              ` : ""}
              <div class="chart-box">${buildChartSvg(widget)}</div>
              ${widget.chart_type === "card" ? "" : `
              <div class="legend">
                ${(widget.series || []).map((item) => `
                  <span class="legend-item">
                    <span class="legend-dot" style="background:${item.color || "#db5c34"}"></span>
                    ${getWidgetSeriesDisplayLabel(widget, item)}
                  </span>
                `).join("")}
              </div>
              `}
            </article>
          `).join("")}
        </section>
      `;

      container.querySelectorAll("[data-delete-widget]").forEach((button) => {
        button.addEventListener("click", () => {
          const state = ensureState();
          const activeBoard = getActiveBoard(state);
          activeBoard.widgets = (activeBoard.widgets || []).filter((item) => item.id !== button.dataset.deleteWidget);
          if (editingWidgetId === button.dataset.deleteWidget) {
            editingWidgetId = null;
          }
          saveState(state);
          render();
        });
      });

      container.querySelectorAll("[data-edit-widget]").forEach((button) => {
        button.addEventListener("click", () => {
          editingWidgetId = editingWidgetId === button.dataset.editWidget ? null : button.dataset.editWidget;
          render();
        });
      });

      container.querySelectorAll("[data-open-analysis]").forEach((button) => {
        button.addEventListener("click", (event) => {
          event.stopPropagation();
          jumpToAnalysis(button.dataset.openAnalysis);
        });
      });

      container.querySelectorAll("[data-size-widget]").forEach((button) => {
        button.addEventListener("click", () => {
          const state = ensureState();
          const activeBoard = getActiveBoard(state);
          const widget = (activeBoard.widgets || []).find((item) => item.id === button.dataset.sizeWidget);
          if (!widget) {
            return;
          }
          widget.size = button.dataset.sizeValue;
          saveState(state);
          render();
        });
      });

      container.querySelectorAll("[data-cancel-widget]").forEach((button) => {
        button.addEventListener("click", () => {
          editingWidgetId = null;
          render();
        });
      });

      container.querySelectorAll("[data-save-widget]").forEach((button) => {
        button.addEventListener("click", () => {
          const state = ensureState();
          const activeBoard = getActiveBoard(state);
          const widget = (activeBoard.widgets || []).find((item) => item.id === button.dataset.saveWidget);
          if (!widget) {
            return;
          }

          const titleInput = container.querySelector(`[data-edit-field="title"][data-edit-id="${button.dataset.saveWidget}"]`);
          const chartTypeSelect = container.querySelector(`[data-edit-field="chart_type"][data-edit-id="${button.dataset.saveWidget}"]`);
          const showLabelsSelect = container.querySelector(`[data-edit-field="show_labels"][data-edit-id="${button.dataset.saveWidget}"]`);

          widget.title = titleInput ? (titleInput.value.trim() || "鏈懡鍚嶅浘琛?) : widget.title;
          widget.chart_type = chartTypeSelect ? chartTypeSelect.value : widget.chart_type;
          widget.show_labels = showLabelsSelect ? showLabelsSelect.value === "true" : Boolean(widget.show_labels);

          saveState(state);
          editingWidgetId = null;
          render();
        });
      });

      container.querySelectorAll("[data-widget-id]").forEach((card) => {
        card.addEventListener("dragstart", () => {
          draggingWidgetId = card.dataset.widgetId;
          card.classList.add("is-dragging");
        });

        card.addEventListener("dragend", () => {
          draggingWidgetId = null;
          card.classList.remove("is-dragging");
          container.querySelectorAll(".drag-over").forEach((item) => item.classList.remove("drag-over"));
        });

        card.addEventListener("dragover", (event) => {
          event.preventDefault();
          if (!draggingWidgetId || draggingWidgetId === card.dataset.widgetId) {
            return;
          }
          card.classList.add("drag-over");
        });

        card.addEventListener("dragleave", () => {
          card.classList.remove("drag-over");
        });

        card.addEventListener("drop", (event) => {
          event.preventDefault();
          card.classList.remove("drag-over");
          if (!draggingWidgetId || draggingWidgetId === card.dataset.widgetId) {
            return;
          }
          const state = ensureState();
          const activeBoard = getActiveBoard(state);
          activeBoard.widgets = moveWidget(activeBoard.widgets || [], draggingWidgetId, card.dataset.widgetId);
          saveState(state);
          render();
        });
      });
    }

    function render() {
      const state = ensureState();
      renderBoardList(state);
      renderWidgets(getActiveBoard(state));
    }

    function persistBoardTitle() {
      const state = ensureState();
      const board = getActiveBoard(state);
      const input = document.getElementById("boardTitleInput");
      const nextName = input.value.trim() || "鏈懡鍚嶇湅鏉?;
      board.name = nextName;
      input.value = nextName;
      saveState(state);
      renderBoardList(state);
    }

    document.getElementById("addBoardButton").addEventListener("click", () => {
      const name = window.prompt("璇疯緭鍏ユ柊鐪嬫澘鍚嶇О", `鐪嬫澘 ${ensureState().boards.length + 1}`);
      if (!name) return;
      const state = ensureState();
      const board = createBoard(name.trim());
      state.boards.push(board);
      state.activeBoardId = board.id;
      saveState(state);
      render();
      document.getElementById("boardTitleInput").focus();
      document.getElementById("boardTitleInput").select();
    });

    document.getElementById("boardTitleInput").addEventListener("blur", persistBoardTitle);
    document.getElementById("boardTitleInput").addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        event.currentTarget.blur();
      }
    });

    document.getElementById("deleteBoardButton").addEventListener("click", () => {
      const state = ensureState();
      if (state.boards.length <= 1) {
        window.alert("鑷冲皯闇€瑕佷繚鐣欎竴涓湅鏉?);
        return;
      }
      const board = getActiveBoard(state);
      const confirmed = window.confirm(`纭鍒犻櫎鐪嬫澘鈥?{board.name}鈥濆悧锛焋);
      if (!confirmed) return;
      state.boards = state.boards.filter((item) => item.id !== board.id);
      state.activeBoardId = state.boards[0].id;
      saveState(state);
      render();
    });

    document.getElementById("searchInput").addEventListener("input", render);

    window.addEventListener("storage", render);
    window.addEventListener("load", render);
  
