const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {test} = require('node:test');
const source = fs.readFileSync(require.resolve('../easyread/web/js/reader/citation-import.js'), 'utf8');
const confirm = fs.readFileSync(require.resolve('../easyread/web/js/common/confirm.js'), 'utf8');
const tick = () => new Promise(resolve => setImmediate(resolve));

function setup(importResult, choice = true, {cloud = false, consent = false} = {}) {
  const listeners={}, calls=[], classes=new Set(), prompts=[];
  const saved = new Map();
  const nodes={
    '[data-ci-ref]':{value:'https://arxiv.org/abs/2301.12345',focus(){}},
    '[data-ci-status]':{textContent:'',after(){}},
    '[data-ci-candidates]':{innerHTML:'',hidden:true},
    '[data-ci-add]':{disabled:false}, '[data-ci-file]':{disabled:false,click(){}}, '[data-ci-pdf]':{value:''},
  };
  const dialog={innerHTML:'',className:'', classList:{add:x=>classes.add(x),remove:x=>classes.delete(x),contains:x=>classes.has(x)},
    addEventListener:(type,fn)=>{listeners[type]=fn}, querySelector:sel=>nodes[sel]};
  const document={body:{appendChild(){}},createElement:tag=>tag==='div'?dialog:{dataset:{}}};
  const PR={esc:s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;'),
    t:(s,v)=>v ? s.replace(/\{(\w+)\}/g,(m,k)=>v[k]) : s,
    ls:{get:(key, fallback)=>saved.get(key) ?? fallback, set:(key, value)=>saved.set(key, value)},
    async api(path, opts) {
      calls.push({path, opts});
      if (path.endsWith('/citations')) return {references:[{id:'17',text:'A reference',source_url:'https://arxiv.org/abs/2301.12345',fingerprint:'abc123'}]};
      if (path === '/api/config') return {config:{mineru:{mode:'cloud',enabled:cloud}}};
      if (typeof importResult === 'function') return importResult(path, opts);
      if (importResult instanceof Error) throw importResult;
      return importResult;
    },
    canAsk:()=>true,
    refreshCitations(){this.refreshed=true},toast(message, action){this.message=message;this.action=action},citationNav:{go:path=>{PR.opened=path}}};
  vm.runInNewContext(confirm,{window:{PR},document});
  PR.confirm = async options => { prompts.push(options); return options.alt ? choice : consent; };
  vm.runInNewContext(source,{window:{PR},document,encodeURIComponent});
  return {PR,dialog,nodes,calls,listeners,classes,prompts};
}

test('imports and links the chosen reference through one backend operation', async () => {
  const ui=setup({id:'paperB',new:true});
  await ui.PR.importCitation('paperA','17');
  assert.equal(ui.prompts[0].ok, '仅入库');
  assert.equal(ui.prompts[0].alt, '入库并翻译');
  assert.equal(ui.calls[1].opts.body.translate, false);
  assert.equal(ui.dialog.innerHTML, '');
  assert.equal(ui.calls.length, 2);
  assert.equal(ui.calls[1].opts.body.ref, 'https://arxiv.org/abs/2301.12345');
  assert.equal(ui.calls[1].path,'/api/p/paperA/citation-import');
  assert.equal(ui.calls[1].opts.body.ref_id,'17');
  assert.equal(ui.calls[1].opts.body.fingerprint,'abc123');
  assert.equal(ui.calls[1].opts.body.citation_text,'A reference');
  assert.match(ui.PR.message,/已加入文献库并关联/);
  ui.PR.action.fn();
  assert.equal(ui.PR.opened, '/read/paperB');
  assert.ok(ui.PR.refreshed);
});

test('cancel leaves the library alone and the alternate action requests translation', async () => {
  const cancelled = setup({}, false);
  await cancelled.PR.importCitation('paperA','17');
  assert.equal(cancelled.calls.length, 1);
  const translate = setup({id:'target', new:true, translation:'queued'}, 'alt');
  await translate.PR.importCitation('paperA','17');
  assert.equal(translate.calls.at(-1).opts.body.translate, true);
  assert.match(translate.PR.message, /翻译任务/);
});

test('MinerU Cloud requires consent before import and keeps it for the PDF retry', async () => {
  const denied = setup({}, 'alt', {cloud:true});
  await denied.PR.importCitation('paperA','17');
  assert.equal(denied.prompts[1].title, '雲端解析模式提醒');
  assert.equal(denied.calls.some(call => call.opts?.method === 'POST'), false);

  const ui = setup(path => {
    if (path.endsWith('/citation-import')) throw new Error('no accessible PDF');
    return {id:'target', translation:'complete'};
  }, 'alt', {cloud:true, consent:true});
  await ui.PR.importCitation('paperA','17');
  assert.equal(ui.prompts[1].title, '雲端解析模式提醒');
  assert.ok(ui.classes.has('open'));
  const file = {name:'chosen paper.pdf'};
  ui.listeners.change({target:{matches:selector=>selector === '[data-ci-pdf]', files:[file], value:file.name}});
  await tick();
  const upload = ui.calls.at(-1);
  assert.match(upload.path, /\/citation-import-pdf\?name=chosen%20paper\.pdf&translate=1&ref_id=17&fingerprint=abc123$/);
  assert.equal(upload.opts.body, file);
  assert.equal(ui.prompts.length, 2);
  assert.match(ui.PR.message, /全文已有译文/);
});

test('an import failure leaves the reference available for a PDF retry', async () => {
  const ui=setup(new Error('no accessible PDF'));
  await ui.PR.importCitation('paperA','17');
  assert.ok(ui.classes.has('open'));
  assert.equal(ui.nodes['[data-ci-ref]'].value, ui.calls[1].opts.body.ref);
  assert.match(ui.nodes['[data-ci-status]'].textContent,/no accessible PDF/);
  assert.equal(ui.nodes['[data-ci-file]'].disabled,false);
  assert.equal(ui.nodes['[data-ci-add]'].disabled,false);
});

test('a slow first selection cannot replace the newer reference', async () => {
  const ui = setup({});
  const pending = [];
  const imports = [];
  ui.PR.api = (path, opts) => {
    if (!opts) return new Promise(resolve => pending.push(resolve));
    imports.push(opts.body.citation_text);
    return Promise.resolve({id:'target', new:true});
  };
  const first = ui.PR.importCitation('paperA', '1');
  const second = ui.PR.importCitation('paperA', '2');
  pending[1]({references:[{id:'2', text:'second choice'}]});
  await second;
  pending[0]({references:[{id:'1', text:'stale choice'}]});
  await first;
  assert.deepEqual(imports, ['second choice']);
});

test('catalog candidates are offered when no PDF is found automatically, and picking one imports it', async () => {
  let picked = false;
  const ui = setup((path, opts) => {
    if (opts.body.ref === 'arXiv:2104.00001') { picked = true; return {id:'chosen', new:true}; }
    return {needs_choice:true, message:'Choose one', candidates:[
      {title:'Paper <A>', authors:'Doe', year:'2021', venue:'arXiv', has_pdf:true, pdf_kind:'arxiv', pdf_ref:'arXiv:2104.00001',
       page_url:'https://arxiv.org/abs/2104.00001', source:'arXiv'},
      {title:'Paywalled', has_pdf:false, page_url:'javascript:alert(1)'}]};
  });
  await ui.PR.importCitation('paperA','17');
  const box = ui.nodes['[data-ci-candidates]'];
  assert.ok(ui.classes.has('open'));
  assert.equal(ui.nodes['[data-ci-status]'].textContent, 'Choose one');
  assert.equal(box.hidden, false);
  assert.match(box.innerHTML, /Paper &lt;A>/);
  assert.match(box.innerHTML, /data-ref="arXiv:2104.00001"/);
  assert.doesNotMatch(box.innerHTML, /javascript:/);
  ui.listeners.click({target:{closest:sel => sel === '[data-ci-pick]' ? {dataset:{ref:'arXiv:2104.00001'}} : null}});
  await tick(); await tick();
  assert.ok(picked);
  assert.equal(ui.calls.at(-1).opts.body.ref, 'arXiv:2104.00001');
});
