/* 頂欄語言按鈕：顯示目前的介面語言，點開選單直接選要切換的語言（PaperLamp local patch）。
   “跟随系统”在设置 → 阅读 → 界面语言里选。离线单文件版没有服务存设置，不显示。 */
(function (PR) {
  "use strict";
  const btn = PR.$("#langBtn");
  if (!btn) return;
  if (location.protocol === "file:") { btn.hidden = true; return; }
  // Language names stay in their own language so each one is recognisable from any interface.
  const LANGS = [["zh-TW", "繁中", "繁體中文"], ["zh", "简中", "简体中文"], ["en", "EN", "English"], ["vi", "VI", "Tiếng Việt"]];  // i18n-ok
  const current = LANGS.find(([id]) => id === PR.lang) || LANGS[0];
  btn.textContent = current[1];
  btn.title = PR.t("界面语言") + ": " + current[2];
  const pick = async (lang) => {
    if (lang === PR.lang) return;
    btn.disabled = true;
    try {
      await PR.api("/api/prefs", { method: "POST", body: { ui: { lang } } });
      try { if (PR.lib && PR.lib.lastData) sessionStorage.setItem("easyread-lib-snap", JSON.stringify({ t: Date.now(), d: PR.lib.lastData })); } catch (e) { /* 存不下就普通刷新 */ }
      const topWin = (window.parent && window.parent !== window && window.parent.easyreadTabs) ? window.parent : window;
      topWin.location.replace(topWin.location.href.split("#")[0]);  // 不用 reload：普通跳转才有淡入淡出（library.css 的 @view-transition）
    } catch (e) {
      btn.disabled = false;
      PR.toast(PR.t("保存失败：{msg}", { msg: PR.esc(e.message) }));
    }
  };
  PR.pickLanguage = pick;
  btn.onclick = () => PR.menu(btn, LANGS.map(([id, , name]) => ({ label: name, icon: id === PR.lang ? "check" : "", fn: () => pick(id) })));
})(window.PR);
