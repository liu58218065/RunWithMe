(function () {
  "use strict";

  const fileListEl = document.getElementById("fileList");
  const fileErrorEl = document.getElementById("fileError");
  const logRootEl = document.getElementById("logRoot");
  const logPre = document.getElementById("logPre");
  const viewerTitle = document.getElementById("viewerTitle");
  const viewerMeta = document.getElementById("viewerMeta");
  const contentErrorEl = document.getElementById("contentError");
  const modeSelect = document.getElementById("modeSelect");
  const tailGroup = document.getElementById("tailGroup");
  const sliceGroup = document.getElementById("sliceGroup");
  const tailInput = document.getElementById("tailInput");
  const offsetInput = document.getElementById("offsetInput");
  const limitInput = document.getElementById("limitInput");
  const highlightInput = document.getElementById("highlightInput");
  const reloadBtn = document.getElementById("reloadBtn");

  /** @type {string | null} */
  let selectedName = null;

  /** @type {{ lines: string[], meta: string, title: string } | null} */
  let lastView = null;

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  function highlightLine(line, needle) {
    if (!needle) return escapeHtml(line);
    const escLine = escapeHtml(line);
    const escNeedle = escapeHtml(needle);
    if (!escNeedle) return escLine;
    const parts = escLine.split(escNeedle);
    if (parts.length === 1) return escLine;
    return parts.join("<mark>" + escNeedle + "</mark>");
  }

  function renderFromCache() {
    if (!lastView) {
      logPre.innerHTML = "";
      return;
    }
    viewerTitle.textContent = lastView.title;
    viewerMeta.textContent = lastView.meta;
    const needle = highlightInput.value.trim();
    const lines = lastView.lines;
    if (!lines.length) {
      logPre.innerHTML = '<span class="muted">（无内容）</span>';
      return;
    }
    logPre.innerHTML = lines.map((line) => highlightLine(line, needle)).join("\n");
  }

  function setContentError(msg) {
    if (msg) {
      contentErrorEl.textContent = msg;
      contentErrorEl.hidden = false;
    } else {
      contentErrorEl.textContent = "";
      contentErrorEl.hidden = true;
    }
  }

  function formatBytes(n) {
    if (n < 1024) return n + " B";
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + " KB";
    return (n / (1024 * 1024)).toFixed(1) + " MB";
  }

  function updateModeUi() {
    const mode = modeSelect.value;
    tailGroup.hidden = mode !== "tail";
    sliceGroup.hidden = mode !== "slice";
  }

  async function loadFileList() {
    fileErrorEl.hidden = true;
    try {
      const res = await fetch("/api/files");
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || res.statusText);
      logRootEl.textContent = "后端目录 LOG_ROOT: " + data.log_root;
      fileListEl.innerHTML = "";
      /** @type {HTMLButtonElement | null} */
      let firstBtn = null;
      for (const f of data.files) {
        const li = document.createElement("li");
        const btn = document.createElement("button");
        btn.type = "button";
        btn.dataset.name = f.name;
        btn.innerHTML =
          '<span class="file-name">' +
          escapeHtml(f.name) +
          '</span><span class="file-meta">' +
          escapeHtml(formatBytes(f.size)) +
          "</span>";
        btn.addEventListener("click", () => selectFile(f.name, btn));
        li.appendChild(btn);
        fileListEl.appendChild(li);
        if (!firstBtn) firstBtn = btn;
      }
      if (firstBtn && firstBtn.dataset.name) {
        selectFile(firstBtn.dataset.name, firstBtn);
      }
    } catch (e) {
      fileErrorEl.textContent = "无法加载文件列表: " + (e && e.message ? e.message : String(e));
      fileErrorEl.hidden = false;
    }
  }

  function setActiveButton(activeBtn) {
    fileListEl.querySelectorAll("button").forEach((b) => b.classList.remove("active"));
    if (activeBtn) activeBtn.classList.add("active");
  }

  function buildMeta(data) {
    const enc = data.encoding || "";
    const size = typeof data.size === "number" ? formatBytes(data.size) : "";
    let meta = [enc && "编码: " + enc, size && "大小: " + size].filter(Boolean).join(" · ");
    if (data.mode === "tail") {
      meta += (meta ? " · " : "") + "末尾 " + (data.tail || "") + " 行";
    } else if (data.total_lines != null) {
      const lines = data.lines || [];
      const off = data.offset != null ? data.offset : 0;
      meta +=
        (meta ? " · " : "") +
        "行 " +
        (off + 1) +
        "–" +
        (off + lines.length) +
        " / 共 " +
        data.total_lines;
    }
    return meta;
  }

  async function loadContent() {
    if (!selectedName) return;
    setContentError("");
    logPre.textContent = "加载中…";
    lastView = null;
    const mode = modeSelect.value;
    const params = new URLSearchParams();
    if (mode === "tail") {
      const n = parseInt(tailInput.value, 10);
      params.set("tail", String(Number.isFinite(n) && n > 0 ? n : 500));
    } else {
      params.set("offset", String(Math.max(0, parseInt(offsetInput.value, 10) || 0)));
      params.set("limit", String(Math.max(1, parseInt(limitInput.value, 10) || 200)));
    }
    const q = params.toString();
    const url = "/api/files/" + encodeURIComponent(selectedName) + (q ? "?" + q : "");
    try {
      const res = await fetch(url);
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || res.statusText);
      const lines = data.lines || [];
      const meta = buildMeta(data);
      lastView = { lines: lines, meta: meta, title: data.name || selectedName };
      renderFromCache();
    } catch (e) {
      logPre.textContent = "";
      lastView = null;
      setContentError("无法加载内容: " + (e && e.message ? e.message : String(e)));
    }
  }

  function selectFile(name, btn) {
    selectedName = name;
    setActiveButton(btn);
    loadContent();
  }

  modeSelect.addEventListener("change", () => {
    updateModeUi();
    if (selectedName) loadContent();
  });
  reloadBtn.addEventListener("click", loadContent);
  highlightInput.addEventListener("input", () => {
    if (lastView) renderFromCache();
  });

  tailInput.addEventListener("change", () => {
    if (selectedName && modeSelect.value === "tail") loadContent();
  });
  offsetInput.addEventListener("change", () => {
    if (selectedName && modeSelect.value === "slice") loadContent();
  });
  limitInput.addEventListener("change", () => {
    if (selectedName && modeSelect.value === "slice") loadContent();
  });

  updateModeUi();
  loadFileList();
})();
