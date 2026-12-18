/* Export the current crop or the structured table shown in the reader. */
(function (PR) {
  "use strict";

  async function png(image) {
    try { await image.decode(); }
    catch { throw new Error(PR.t("图片未能加载，请查看原页")); }
    const canvas = document.createElement("canvas");
    canvas.width = image.naturalWidth;
    canvas.height = image.naturalHeight;
    canvas.getContext("2d").drawImage(image, 0, 0);
    return new Promise((resolve, reject) => canvas.toBlob(blob => {
      if (blob) resolve(blob);
      else reject(new Error(PR.t("图片未能加载，请查看原页")));
    }, "image/png"));
  }

  function tableText(rows) {
    function cell(value) {
      const text = String(value ?? "").replace(/\u00a0/g, " ").replace(/[\t\r\n]+/g, " ");
      const number = /^\s*[+-]?(?:\d+(?:[.,]\d+)*|[.,]\d+)(?:e[+-]?\d+)?%?\s*$/i;
      // Keep signed numbers numeric and spreadsheet formulas inert.
      return /^\s*[=+@-]/.test(text) && !number.test(text) ? "'" + text : text;
    }
    return rows.map(row => row.map(cell).join("\t")).join("\r\n");
  }

  // Saved tables are CSV so spreadsheet apps open them directly; copying stays tab-separated for pasting.
  function tableCsv(rows) {
    return tableText(rows).split("\r\n").map(line => line.split("\t")
      .map(v => /[",\r\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v).join(",")).join("\r\n");
  }

  PR.mediaExportItems = function (block, host, target) {
    if (!host || !block) return [];
    const figure = block.type === "figure";
    let image, rows;
    if (figure) {
      const images = [...host.querySelectorAll(".figure-media img, .media-image img")]
        .filter(img => img.getClientRects().length && !img.hidden);
      image = images.includes(target) ? target : images[0];
      if (!image) return [];
    } else if (block.type === "table" && PR.tableParts) {
      const parts = PR.tableParts(block);
      rows = [...parts.head, ...parts.rows];
      if (!rows.some(row => row.some(cell => String(cell ?? "").trim()))) return [];
    } else return [];

    const filename = (block.type + "-" + (block.num || block.id)).replace(/[^\w.-]+/g, "_") + (figure ? ".png" : ".csv");
    return [
      { label: figure ? PR.t("复制图片") : PR.t("复制表格"), icon: "copy", fn: async () => {
        try {
          if (figure) {
            const imageData = png(image);
            // The clipboard can reject before the canvas finishes encoding.
            imageData.catch(() => {});
            await navigator.clipboard.write([new ClipboardItem({ "image/png": imageData })]);
          } else await navigator.clipboard.writeText(tableText(rows));
          PR.toast(PR.t("已复制"));
        } catch { PR.toast(PR.t("复制失败，可用右键菜单保存文件")); }
      } },
      { label: figure ? PR.t("保存图片") : PR.t("保存表格"), icon: "download", fn: async () => {
        try {
          const blob = figure ? await png(image) : new Blob(["\ufeff", tableCsv(rows)], { type: "text/csv;charset=utf-8" });
          await PR.saveBlob(filename, blob);
        } catch (error) { PR.toast(PR.t("匯出失敗：{msg}", { msg: PR.esc(PR.errorText(error)) })); }
      } },
    ];
  };
})(window.PR);
