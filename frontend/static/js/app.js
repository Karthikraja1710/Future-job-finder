/* Shared Frontend Utilities — Fetch API, Theme, Plotly Styling, XSS-safe rendering */

const AppUI = {
  escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  },

  async apiGet(url) {
    const res = await fetch(url, { credentials: "same-origin" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const msg = data?.error?.message || data?.detail || `Request failed (${res.status})`;
      throw new Error(msg);
    }
    return data;
  },

  async apiPost(url, body, token = null) {
    const headers = { "Content-Type": "application/json" };
    if (token) headers["Authorization"] = `Bearer ${token}`;
    const res = await fetch(url, {
      method: "POST",
      headers,
      credentials: "same-origin",
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const msg = data?.error?.message || data?.detail || `Request failed (${res.status})`;
      throw new Error(msg);
    }
    return data;
  },

  isDark() {
    return document.documentElement.classList.contains("dark");
  },

  plotlyLayout(overrides = {}) {
    const dark = this.isDark();
    const gridColor = dark ? "rgba(148,163,184,0.14)" : "rgba(15,23,42,0.08)";
    const textColor = dark ? "#cbd5e1" : "#334155";
    return {
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      font: { family: "Inter, sans-serif", color: textColor, size: 12 },
      margin: { l: 52, r: 22, t: 36, b: 44 },
      xaxis: { gridcolor: gridColor, zerolinecolor: gridColor, ...(overrides.xaxis || {}) },
      yaxis: { gridcolor: gridColor, zerolinecolor: gridColor, ...(overrides.yaxis || {}) },
      legend: { orientation: "h", y: -0.22, ...(overrides.legend || {}) },
      hovermode: overrides.hovermode || "x unified",
      ...Object.fromEntries(
        Object.entries(overrides).filter(([k]) => !["xaxis", "yaxis", "legend"].includes(k))
      ),
    };
  },

  formatNumber(val, decimals = 0) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
    return Number(val).toLocaleString(undefined, {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
  },

  formatPct(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
    const num = Number(val);
    return `${num >= 0 ? "+" : ""}${num.toFixed(1)}%`;
  },

  badgeClass(label) {
    const v = String(label || "").toLowerCase();
    if (["emerging", "growing", "completed", "selected"].includes(v)) return "badge-growing";
    if (["slowing", "stable", "pending", "moderate"].includes(v)) return "badge-warning";
    if (["declining", "failed", "high"].includes(v)) return "badge-danger";
    return "badge-info";
  },

  renderSimpleMarkdown(md) {
    const safe = this.escapeHtml(md || "");
    const lines = safe.split("\n");
    let html = "";
    let inList = false;
    for (const rawLine of lines) {
      const line = rawLine.trim();
      const fmt = line
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/\*([^*]+)\*/g, "<em>$1</em>")
        .replace(/`([^`]+)`/g, "<code>$1</code>");
      if (line.startsWith("- ")) {
        if (!inList) { html += "<ul>"; inList = true; }
        html += `<li>${fmt.slice(2)}</li>`;
      } else {
        if (inList) { html += "</ul>"; inList = false; }
        if (line.startsWith("&gt; ")) {
          html += `<blockquote>${fmt.slice(5)}</blockquote>`;
        } else if (line.length > 0) {
          html += `<p>${fmt}</p>`;
        }
      }
    }
    if (inList) html += "</ul>";
    return html;
  },

  initTheme() {
    const saved = localStorage.getItem("ei_theme");
    if (saved === "dark" || (!saved && window.matchMedia("(prefers-color-scheme: dark)").matches)) {
      document.documentElement.classList.add("dark");
    }
    const btn = document.getElementById("theme-toggle-btn");
    if (btn) {
      btn.addEventListener("click", () => {
        document.documentElement.classList.toggle("dark");
        localStorage.setItem("ei_theme", this.isDark() ? "dark" : "light");
        window.dispatchEvent(new CustomEvent("ei-theme-changed"));
      });
    }
  },

  initSidebar() {
    const toggle = document.getElementById("sidebar-toggle-btn");
    const sidebar = document.getElementById("app-sidebar");
    if (toggle && sidebar) {
      toggle.addEventListener("click", () => {
        sidebar.classList.toggle("hidden");
      });
    }
  },

  async loadGlobalBanner() {
    const banner = document.getElementById("global-data-badge");
    if (!banner) return;
    try {
      const status = await this.apiGet("/api/v1/system/status");
      if (status.has_synthetic_data && status.has_real_data) {
        banner.className = "badge badge-warning";
        banner.textContent = "Mixed: Real (World Bank) + Labeled Synthetic Demo";
      } else if (status.has_synthetic_data) {
        banner.className = "badge badge-synthetic";
        banner.textContent = "Synthetic Demo Mode";
      } else if (status.has_real_data) {
        banner.className = "badge badge-real";
        banner.textContent = "Real Verified Data";
      } else {
        banner.className = "badge badge-info";
        banner.textContent = "No Data Imported";
      }
    } catch {
      banner.className = "badge badge-info";
      banner.textContent = "API Status Unknown";
    }
  },
};

document.addEventListener("DOMContentLoaded", () => {
  AppUI.initTheme();
  AppUI.initSidebar();
  AppUI.loadGlobalBanner();
  if (window.lucide) window.lucide.createIcons();
});
