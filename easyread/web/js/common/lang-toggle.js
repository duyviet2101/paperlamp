/* 頂欄語言捷徑：繁體中文 → English → Tiếng Việt。
   “跟随系统”在设置 → 阅读 → 界面语言里选。离线单文件版没有服务存设置，不显示。 */
(function (PR) {
  "use strict";
  const btn = PR.$("#langBtn");
  if (!btn) return;
  if (location.protocol === "file:") { btn.hidden = true; return; }
  const next = PR.lang === "en" ? "vi" : PR.lang === "vi" ? "zh-TW" : "en";
  btn.textContent = { en: "EN", vi: "VI", "zh-TW": "繁中" }[next];  // i18n-ok
  btn.title = {
    en: PR.t("切换到英文界面"),
    vi: PR.t("切换到越南语界面"),
    "zh-TW": PR.t("切换到繁体中文界面"),
  }[next];
  btn.onclick = async () => {
    btn.disabled = true;
    try {
      await PR.api("/api/prefs", { method: "POST", body: { ui: { lang: next } } });
      try { if (PR.lib && PR.lib.lastData) sessionStorage.setItem("easyread-lib-snap", JSON.stringify({ t: Date.now(), d: PR.lib.lastData })); } catch (e) { /* 存不下就普通刷新 */ }
      const topWin = (window.parent && window.parent !== window && window.parent.easyreadTabs) ? window.parent : window;
      topWin.location.replace(topWin.location.href.split("#")[0]);  // 不用 reload：普通跳转才有淡入淡出（library.css 的 @view-transition）
    } catch (e) {
      btn.disabled = false;
      PR.toast(PR.t("保存失败：{msg}", { msg: PR.esc(e.message) }));
    }
  };
})(window.PR);
