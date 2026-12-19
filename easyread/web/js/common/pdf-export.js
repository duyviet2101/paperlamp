/* 导出 LaTeX 排版的 PDF：选内容（双语 / 只要译文 / 只要原文）、双语时哪种在前、格式（PDF 或 LaTeX 源文件 .zip）。
   后端 /api/p/<id>/latex 用随应用附带的 Tectonic 排版（easyread/latex_export.py）。
   PR.exportPdf(id, at) —— at：弹框贴着哪个元素，不给就放在屏幕中间。 */
(function (PR) {
  "use strict";
  const KEY = "paperlamp-pdf-export";

  function choice(name, value, label, current) {
    return '<label class="pe-opt"><input type="radio" name="' + name + '" value="' + value + '"' + (current === value ? " checked" : "") + "> " + PR.esc(label) + "</label>";
  }

  function ask(at) {
    const saved = Object.assign({ mode: "both", order: "translation", fmt: "pdf", layout: "reading", refs: true }, PR.ls.get(KEY, {}) || {});
    return new Promise((done) => {
      const box = PR.el("div", { class: "popover confirm pdf-export", role: "dialog" },
        '<div class="cf-title">' + PR.t("导出 PDF（LaTeX 排版）") + "</div>" +
        '<div class="pe-group"><div class="pe-label">' + PR.t("内容") + "</div>" +
        choice("mode", "both", PR.t("双语"), saved.mode) + choice("mode", "translation", PR.t("只要译文"), saved.mode) + choice("mode", "original", PR.t("只要原文"), saved.mode) + "</div>" +
        '<div class="pe-group pe-order"><div class="pe-label">' + PR.t("双语顺序") + "</div>" +
        choice("order", "translation", PR.t("译文在前"), saved.order) + choice("order", "original", PR.t("原文在前"), saved.order) + "</div>" +
        '<div class="pe-group"><div class="pe-label">' + PR.t("版式") + "</div>" +
        choice("layout", "reading", PR.t("易读（大字、行距宽）"), saved.layout) + choice("layout", "notes", PR.t("右侧留宽边，方便批注"), saved.layout) +
        choice("layout", "compact", PR.t("紧凑（页数少，适合打印）"), saved.layout) + "</div>" +
        '<div class="pe-group"><label class="pe-opt"><input type="checkbox" name="refs"' + (saved.refs === false ? " checked" : "") + "> " +
        PR.esc(PR.t("不要参考文献")) + "</label></div>" +
        '<div class="pe-group"><div class="pe-label">' + PR.t("格式") + "</div>" +
        choice("fmt", "pdf", "PDF", saved.fmt) + choice("fmt", "tex", PR.t("LaTeX 源文件（.zip，可在 Overleaf 打开）"), saved.fmt) + "</div>" +
        '<div class="cf-acts"><button class="btn sm" data-cf="no">' + PR.t("取消") + '</button><button class="btn sm accent" data-cf="ok">' + PR.t("导出") + "</button></div>");
      document.body.appendChild(box);
      const value = (name) => (box.querySelector('input[name="' + name + '"]:checked') || {}).value;
      const syncOrder = () => { box.querySelector(".pe-order").hidden = value("mode") !== "both"; };
      syncOrder();
      box.addEventListener("change", syncOrder);
      const r = at && at.getBoundingClientRect ? at.getBoundingClientRect() : null;
      box.style.left = Math.max(8, Math.min(innerWidth - box.offsetWidth - 8, r ? r.left : (innerWidth - box.offsetWidth) / 2)) + "px";
      box.style.top = Math.max(8, r && r.bottom + 6 + box.offsetHeight < innerHeight ? r.bottom + 6 : (innerHeight - box.offsetHeight) / 2) + "px";
      requestAnimationFrame(() => box.classList.add("open"));
      const finish = (ok) => {
        document.removeEventListener("keydown", onKey, true);
        document.removeEventListener("mousedown", onDown, true);
        const result = ok ? { mode: value("mode"), order: value("order"), fmt: value("fmt"), layout: value("layout"), refs: !box.querySelector('input[name="refs"]').checked } : null;
        if (result) PR.ls.set(KEY, result);
        box.classList.remove("open");
        setTimeout(() => box.remove(), 150);
        done(result);
      };
      const onKey = (e) => {
        if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); finish(false); }
        else if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); e.stopPropagation(); finish(true); }
      };
      const onDown = (e) => { if (!box.contains(e.target)) finish(false); };
      box.addEventListener("click", (e) => { const b = e.target.closest("[data-cf]"); if (b) finish(b.dataset.cf === "ok"); });
      document.addEventListener("keydown", onKey, true);
      setTimeout(() => document.addEventListener("mousedown", onDown, true), 0);
      box.querySelector('[data-cf="ok"]').focus();
    });
  }

  function fileName(res, fallback) {
    const m = (res.headers.get("Content-Disposition") || "").match(/filename\*=UTF-8''([^;]+)/i);
    try { return m ? decodeURIComponent(m[1]) : fallback; } catch (_) { return fallback; }
  }

  async function save(name, blob, fmt) {
    const ext = fmt === "pdf" ? "pdf" : "zip";
    if (window.easyreadDesktop && typeof window.easyreadDesktop.saveFile === "function") {
      const contentBase64 = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
        reader.onerror = () => reject(reader.error);
        reader.readAsDataURL(blob);
      });
      const result = await window.easyreadDesktop.saveFile({ filename: name, contentBase64, filters: [{ name: ext.toUpperCase(), extensions: [ext] }] });
      return !result || !result.canceled;
    }
    const url = URL.createObjectURL(blob);
    const a = PR.el("a", { href: url, download: name });
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    return true;
  }

  let busy = false;
  PR.exportPdf = async function (id, at) {
    if (busy) return PR.toast(PR.t("上一份 PDF 还在排版，请稍候"));
    const o = await ask(at);
    if (!o) return;
    busy = true;
    PR.toast(o.fmt === "pdf" ? PR.t("正在用 LaTeX 排版，长论文可能要一两分钟…") : PR.t("正在打包…"), null, 120000);
    try {
      const res = await fetch("/api/p/" + encodeURIComponent(id) + "/latex?mode=" + o.mode + "&order=" + o.order + "&fmt=" + o.fmt + "&layout=" + encodeURIComponent(o.layout || "reading") + "&refs=" + (o.refs === false ? "0" : "1"));
      if (!res.ok) {
        let msg = res.statusText;
        try { msg = (await res.json()).error || msg; } catch (_) { /* keep the status text */ }
        throw new Error(msg);
      }
      const saved = await save(fileName(res, "paper." + (o.fmt === "pdf" ? "pdf" : "zip")), await res.blob(), o.fmt);
      PR.toast(saved ? PR.t("已导出") : PR.t("已取消"));
    } catch (e) {
      PR.toast(PR.t("导出失败：") + PR.esc(e.message || String(e)), null, 10000);
    } finally {
      busy = false;
    }
  };
})(window.PR = window.PR || {});
