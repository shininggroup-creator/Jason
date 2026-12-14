'use strict';
// Offline regression: read the shipped program only. No launch, network or local exports.
function check(ok, message) {
  if (!ok) throw new Error(message);
}
async function testWeb(html, source, api) {
  const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
  check(html.includes("script-src 'sha256-" + api.csp(script) + "'"), 'CSP');
  check(html.includes("connect-src 'none'") && !/\bfetch\(|XMLHttpRequest|localStorage|indexedDB/.test(script), 'network or storage');
  const links = new Map(), fields = {}, events = {};
  let serial = 0;
  for (const id of ['base', 'save', 'status']) fields[id] = {
    addEventListener: (event, fn) => {events[event] = fn;},
    removeAttribute(name) {delete this[name];},
    focus() {}
  };
  const location = {protocol: 'file:'};
  const context = {
    window: {addEventListener: (event, fn) => {events[event] = fn;}},
    document: {getElementById: id => fields[id]},
    URL: {
      createObjectURL(blob) {
        const key = 'blob:test' + (++serial);
        links.set(key, blob); return key;
      },
      revokeObjectURL(key) {links.delete(key);}
    },
    location, crypto: api.crypto, Blob: api.Blob,
    TextEncoder: api.Encoder, TextDecoder: api.Decoder
  };
  api.run(script, context);
  const select = file => {
    fields.base.files = [file];
    return events.change();
  };
  const program = text => Object.assign(new api.Blob([text]), {name: 'Secretary.html'});
  const hidden = () => fields.save.hidden && !fields.save.href && !links.size;
  check(hidden() && !fields.base.disabled, 'initial view');
  for (const text of [source, source.replace(/\n/g, '\r\n')]) {
    await select(program(text));
    check(links.size === 1 && !fields.save.hidden, 'web output');
    const blob = links.get(fields.save.href);
    check(api.hash(new Uint8Array(await blob.arrayBuffer())) === api.target, 'web digest');
  }
  let reads = 0;
  await select({name: 'notes.csv', size: 1192343, arrayBuffer: () => {reads++;}});
  check(!reads && hidden(), 'wrong file');
  await select(program(source.slice(0, -1) + '!'));
  check(hidden(), 'wrong version');
  let resolve;
  const pending = select({name: 'Secretary.html', size: 1192343,
    arrayBuffer: () => new Promise(done => {resolve = done;})});
  events.pagehide();
  resolve(await program(source).arrayBuffer());
  await pending;
  check(hidden(), 'page hidden');
  location.protocol = 'https:';
  events.pagehide();
  await select({name:'Secretary.html', size:1192343, arrayBuffer: () => {reads++;}});
  check(!reads && fields.base.disabled && hidden(), 'remote origin');
}

function testArchive(builder, fs, path, root, digest, encode) {
  const base = builder.build(root, fs, path, digest, encode, true);
  check(base.count === 324 && base.zip === 'fadb1739cb6ca02597e03ed50b84d56f09e866bae9f108efbae0f4c94949542e', 'archive');
  const read = fs.readFileSync.bind(fs);
  const windows = Object.create(fs);
  windows.readFileSync = file => encode(read(file).toString('utf8').replace(/\r?\n/g, '\r\n'));
  const other = builder.build(root, windows, path, digest, encode, true);
  check(base.zip === other.zip && base.html === other.html, 'line endings');
  for (const name of ['Start.cmd', 'test_group.py', 'Secretary.html']) {
    const changed = Object.create(fs);
    changed.readFileSync = file => file === path.join(root, name)
      ? encode(read(file).toString('utf8') + '\nsynthetic change\n') : read(file);
    let rejected = false;
    try {builder.build(root, changed, path, digest, encode, true);}
    catch (error) {rejected = /archive hash|baseline/.test(error.message);}
    check(rejected, 'tampered ' + name);
  }
  return base;
}

// Execute the same decoded-receipt cases as the Python runner, then vary
// the contact filter and all nonempty three-item receipt combinations.
async function testReceipts(builder, read, digest, run) {
  const changed = builder.applyUpdates(read('updates/V0.319.patch'), read, digest);
  const page = changed.get('Secretary.html'), tests = changed.get('test_pocket_trial.py');
  function between(source, a, b, keep = false) {
    const start = source.indexOf(a), end = source.indexOf(b, start + a.length);
    check(start >= 0 && end > start, 'missing test boundary');
    return source.slice(start + (keep ? 0 : a.length), end);
  }
  const validators = page.split('\n').filter(line => /^const (sensitiveExcerpt|billDate|privateDraft)=/.test(line));
  check(validators.length === 3, 'review validators');
  const core = [
    between(tests, 'adapter=r"""', '"""'),
    ...validators,
    between(page, 'function paymentParts(', 'function linkPaymentContext(', true),
    between(page, 'function comparePocketRows(', 'function scheduledOn(', true)
  ].join('\n');
  const runReview = body => run('(async()=>{\n' + core + '\n' + body + '\n})()');
  const base = await runReview(between(tests, 'review=r"""', 'testSelection().then(') + '\nreturn testSelection();');
  check(base === 117, 'progress/merge combinations');
  const matrix = await runReview(`
    let attempts=0;
     for(const labels of [['甲店','乙店',null],['甲店','甲店','乙店'],[null,'甲店',null]]){
      const rows=labels.map((name,i)=>row(name,'产品'+i));
      for(let base=0;base<8;base++)for(let other=1;other<8;other++)for(const selected of new Set(labels)){
       const bits=n=>n.toString(2).padStart(3,'0');
       await begin(rows);
       for(const [i,ch] of [...bits(base)].entries())if(ch==='1')toggle(i);
       const currentIndex=String([...new Set(labels)].indexOf(selected));
       scope().value=currentIndex;scope().onchange();
       receipt(bits(other));
       if(find('只选无提示项')){click('全部暂缓');click('只选无提示项')}
       const expected=labels.map((name,i)=>Number(bits(base)[i]==='1'||(selected===name&&bits(other)[i]==='1'))).join('');
       if(find(merge).disabled)click(keep);else click(merge);
       check(expected===states()&&scope().value===currentIndex,'scoped result '+[labels,base,other,selected]);
       if(expected!==bits(base)){click(undo);check(states()===bits(base)&&scope().value===currentIndex,'history')}
       attempts++;
      }
     }
     return attempts;
  `);
  check(matrix === 392, 'contact/receipt combinations');
  return [base, matrix];
}

// Reuse the decoded monthly test in the deterministic trial package.
async function testMonthly(builder, read, digest, run) {
  const changed = builder.applyUpdates(read('updates/V0.319.patch'), read, digest);
  const page = changed.get('Secretary.html');
  const panel = changed.get('test_sheet_panel.py');
  check(digest(panel) === 'dc6801b11beebb9f1b9485bdfbef033001e15b7cc2e8221731837c0289a8d02d', 'adapter source');
  function extract(text, before, after) {
    const i = text.indexOf(before), j = text.indexOf(after, i + before.length);
    check(i !== -1 && j !== -1, 'monthly test boundaries');
    return text.slice(i + before.length, j);
  }
  const preflight = [
    extract(page, '// LOCAL_CSV_CORE\n', '// END_LOCAL_CSV_PANEL'),
    extract(panel, 'adapter=r"""', 'async function setup()'),
    extract(panel, 'schema=r"""', '"""').replace("require('node:assert/strict')", 'trialAssert'),
    'runSchema()'
  ].join('\n');
  check(!preflight.includes('require('), 'unexpected module');
  await run(preflight);
  for (const name of ['test_sheet_month.py', 'test_sheet_cash.py', 'test_sheet_recap.py']) {
    const test = changed.get(name);
    const program = [
      extract(page, '// LOCAL_CSV_CORE\n', '// END_LOCAL_CSV_PANEL'),
      extract(test, 'checks=r"""', '"""').replace("require('node:assert/strict')", 'trialAssert'),
      "function dispatchDay(q){ const dayReview=csvDayCommand(q);" +
        extract(page, " const dayReview=csvDayCommand(q);", " const peopleMonth=csvPeopleCommand(q);") + "}",
      extract(panel, 'adapter=r"""', 'async function setup()'),
      extract(test, "adapter=env['adapter'].split('async function setup()')[0]+r\"\"\"", 'run().then('),
      'run()'
    ].join('\n');
    check(!program.includes('require('), 'unexpected module');
    await run(program);
  }
}

async function main() {
  const fs = require('node:fs'), path = require('node:path');
  const crypto = require('node:crypto'), vm = require('node:vm');
  const root = path.resolve(__dirname, '..');
  const hash = data => crypto.createHash('sha256').update(data).digest('hex');
  const info = testArchive(require('./build-trial.cjs'), fs, path, root, hash,
    text => Buffer.from(text, 'utf8'));
  const read = name => fs.readFileSync(path.join(root, name), 'utf8').replace(/\r\n/g, '\n');
  const [base, matrix] = await testReceipts(require('./build-trial.cjs'), read, hash,
    script => vm.runInNewContext(script, {}));
  console.log('PASS', base, 'merge cases and', matrix, 'contact filter cases');
  await testMonthly(require('./build-trial.cjs'), read, hash,
    script => vm.runInNewContext(script, {
      trialAssert: require('node:assert/strict'), Blob, Event, EventTarget,
      TextEncoder, TextDecoder, crypto: crypto.webcrypto, setTimeout, clearTimeout
    }));
  console.log('PASS schema compatibility, contact years, gaps, dated reports and monthly calendar, source isolation, cross-month cash review and undo');
  await testWeb(read('Try-Latest.html'), read('Secretary.html'), {
    csp: s => crypto.createHash('sha256').update(s).digest('base64'),
    crypto: crypto.webcrypto, Blob, Encoder: TextEncoder, Decoder: TextDecoder,
    run: (script, sandbox) => vm.runInNewContext(script, sandbox),
    hash, target: info.html
  });
  console.log('PASS V0.319 archive, Windows newlines, changed inputs, browser output and cancellation');
}
if (require.main === module) main().catch(error => {
  console.error(error.message);
  console.error('V0.319 checks failed. Restore an independent, complete trial checkout.');
  process.exitCode = 1;
});
