const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { test } = require("node:test");

test("media menus copy and save the displayed crop and full structured table", async () => {
  const writes = [], files = [];
  const PR = {
    tableParts: b => ({ head: b.head || [], rows: b.rows || [] }),
    t: s => s, toast() {},
    saveBlob: async (name, blob) => files.push({ name, blob }),
  };
  const first = { getClientRects: () => [{}] };
  const image = { getClientRects: () => [{}], decode: async () => {}, naturalWidth: 300, naturalHeight: 200 };
  const host = { querySelectorAll: () => [first, image] };
  const png = new Blob(["png"], { type: "image/png" });
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../easyread/web/js/reader/media-export.js"), "utf8"), {
    window: { PR }, Blob,
    ClipboardItem: class { constructor(data) { this.data = data; } },
    navigator: { clipboard: {
      async write([item]) { writes.push(await item.data["image/png"]); },
      async writeText(text) { writes.push(text); },
    } },
    document: { createElement() {
      return {
        getContext: () => ({ drawImage(crop) { assert.equal(crop, image); } }),
        toBlob(fn, type) {
          assert.equal(this.width, 300); assert.equal(this.height, 200); assert.equal(type, "image/png");
          fn(png);
        },
      };
    } },
  });
  const figure = PR.mediaExportItems({ type: "figure", num: "3" }, host, image);
  const table = PR.mediaExportItems({ type: "table", num: "2.1", head: [["Method", "Score"]],
    rows: [["Best\ncase", "-1.2e-3"], ["=1+2", "-1+2"], ["@SUM(1)", "+cmd"]] }, host);
  for (const item of [...figure, ...table]) await item.fn();
  assert.equal(writes[0], png);
  assert.equal(files[0].name, "figure-3.png");
  assert.equal(files[0].blob, png);
  assert.equal(writes[1], "Method\tScore\r\nBest case\t-1.2e-3\r\n'=1+2\t'-1+2\r\n'@SUM(1)\t'+cmd");
  assert.equal(files[1].name, "table-2.1.csv");
  assert.deepEqual(Buffer.from(await files[1].blob.arrayBuffer()).subarray(0, 3), Buffer.from([0xef, 0xbb, 0xbf]));
  assert.equal(await files[1].blob.text(), "Method,Score\r\nBest case,-1.2e-3\r\n'=1+2,'-1+2\r\n'@SUM(1),'+cmd");
  assert.equal(PR.mediaExportItems({ type: "table" }, host).length, 0);
  assert.equal(PR.mediaExportItems({ type: "figure" }, { querySelectorAll: () => [] }).length, 0);
});
