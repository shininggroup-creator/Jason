'use strict';
// Offline regression: read the shipped program only. No launch, network or local exports.
function check(ok, message) {
  if (!ok) throw new Error(message);
}
async function testStandalone(page, hashScript, run) {
  const js = page.split('<script>')[1].split('</script>')[0];
  check(page.includes("script-src 'sha256-" + hashScript(js) + "'"), 'standalone CSP');
  check(page.includes("connect-src 'none'") && !/fetch\(|XMLHttpRequest|innerHTML|document\.write|sendBeacon|localStorage|indexedDB/.test(js), 'standalone isolation');
  const mock = "class Field{\n constructor(){this.textContent='';this.children=[];this.listeners={}}\n addEventListener(k,f){this.listeners[k]=f}\n setAttribute(k,v){this[k]=v}\n append(c){this.children.push(c)}\n replaceChildren(){this.children=[]}\n read(){return [this.textContent,...this.children.map(e=>e.read())].join(' ')}\n}\nconst fields={},document=new Field(),window=new Field(),location={protocol:'file:',host:''};\ndocument.getElementById=id=>fields[id]??=new Field();\ndocument.createElement=()=>new Field();";
  const cases = "\nconst a=trialAssert;\nawait fields.sample.listeners.click();a(result.read().includes('表头支持 5 项')&&result.read().includes('会话编号列名不同'));\na(statusLine.textContent.includes('虚构示例'));\nconst button=(field,label)=>field.children.find(el=>el.textContent===label);\na(!fields.counts.read());\nawait button(fields.actions,'只查证据表数量').listeners.click();\na(fields.counts.read().includes('仅统计证据表')&&!fields.counts.read().includes('行数不同'));\nawait button(fields.actions,'核对私聊与人物档案').listeners.click();\na(fields.counts.read().includes('两表需要同名且唯一的会话编号')&&!fields.counts.read().includes('私聊匹配'));\nconst compare=button(fields.actions,'核对证据表与月度表');\nawait compare.listeners.click();\nconst msg=fields.counts.read();\na(msg.includes('虚构示例')&&msg.includes('可核私聊 2 行')&&msg.includes('示例起始行 5')&&msg.includes('证据少 1 行')&&!/示例丁|X1/.test(msg));\nconst late=compare.listeners.click();\nbutton(fields.actions,'停止并清空').listeners.click();\nawait late;await compare.listeners.click();\na(!fields.counts.read()&&!result.read()&&!fields.actions.read());\nconst txt=s=>Object.assign(new Blob([s]),{name:localSheetNames['证据']});\npicker.files=[txt('日期,方向,原文,未知字段,密码\\n保密内容')];await picker.listeners.change();\na(result.read().includes('日期')||result.read().includes('时间 第 1 列'));\na(!/未知字段|保密内容|密码/.test(result.read()));const seen=result.read();\ndocument.hidden=true;document.listeners.visibilitychange();a(result.read()==='');\ndocument.hidden=false;\nlet read=0;const wrong={name:'private.txt',size:100,slice(){read++;throw Error('bad name')}};\nawait inspect([wrong]);a(read===0&&!result.read());\nconst people=Object.assign(new Blob(['conv_id,person_id,称呼\\nX1,P1,NO_NAME\\nX1,P2,NO_NAME']),{name:localSheetNames['人物']});\nawait inspect([txt('conv_id,person_id,chat_type\\nX1,P1,private\\nX1,P2,private\\nX1,P3,private'),people]);\na(!button(fields.actions,'只查证据表数量'));\nconst profiles=button(fields.actions,'核对私聊与人物档案');\nawait profiles.listeners.click();a(fields.counts.read().includes('对应唯一档案 2 份')&&!fields.counts.read().includes('NO_NAME'));\nconst run=profiles.listeners.click();document.hidden=true;document.listeners.visibilitychange();await run;\na(!fields.counts.read()&&!result.read());document.hidden=false;\nconst t=txt('time,direction,content'),long={name:t.name,size:90000000,slice(b,e){a(b===0&&e===65536);read++;return txt('time,direction,content\\nsome text')}};\nawait inspect([long]);a(read===1&&result.read().includes('表头支持 1 项'));\na(!button(fields.actions,'核对证据表与月度表'));\nawait inspect([txt('日期,原文\\nshort')]);await button(fields.actions,'只查证据表数量').listeners.click();\na(fields.counts.read().includes('第 2 行列数不符'));\nconst pending=inspect([t]);fields.clear.listeners.click();await pending;a(result.read()==='');\nconst pending2=inspect([t]);window.listeners.pagehide();await pending2;a(!result.read());\nlocation.protocol='https:';await inspect([long]);a(picker.disabled&&read===1&&!result.read());\nlocation.protocol='file:';location.host='example.invalid';await inspect([long]);a(picker.disabled&&read===1&&!result.read());\nconsole.log('PASS standalone, mismatch and row demo, timeout isolation, 64 KiB, privacy and local-only');\n";
  await run('(async()=>{\n' + mock + '\n' + js + '\n' + cases + '\n})()');
}
async function testWeb(html, source, api) {
  const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
  check(html.includes("script-src 'sha256-" + api.csp(script) + "'"), 'CSP');
  check(html.includes("connect-src 'none'") && !/\bfetch\(|XMLHttpRequest|localStorage|indexedDB/.test(script), 'network or storage');
  const links = new Map(), fields = {}, events = {};
  let serial = 0;
  for (const id of ['base', 'save', 'status', 'open']) fields[id] = {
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
  check(hidden() && !fields.base.disabled && !fields.open.hidden && fields.open.href === './Secretary.html', 'initial view');
  for (const text of [source, source.replace(/\n/g, '\r\n')]) {
    await select(program(text));
    check(links.size === 1 && !fields.save.hidden, 'web output');
    const blob = links.get(fields.save.href);
    check(api.hash(new Uint8Array(await blob.arrayBuffer())) === api.target, 'web digest');
  }
  let reads = 0;
  await select({name: 'notes.csv', size: program(source).size, arrayBuffer: () => {reads++;}});
  check(!reads && hidden(), 'wrong file');
  await select(program(source.slice(0, -1) + '!'));
  check(hidden(), 'wrong version');
  let resolve;
  const pending = select({name: 'Secretary.html', size: program(source).size,
    arrayBuffer: () => new Promise(done => {resolve = done;})});
  events.pagehide();
  resolve(await program(source).arrayBuffer());
  await pending;
  check(hidden(), 'page hidden');
  location.protocol = 'https:';
  events.pagehide();
  await select({name:'Secretary.html', size:program(source).size, arrayBuffer: () => {reads++;}});
  check(!reads && fields.base.disabled && hidden() && fields.open.hidden && !fields.open.href, 'remote origin');
  location.protocol = 'file:';
  location.host = 'network-drive.invalid';
  events.pagehide();
  check(fields.open.hidden && fields.base.disabled && hidden(), 'remote file origin');
}

function testArchive(builder, fs, path, root, digest, encode) {
  const base = builder.build(root, fs, path, digest, encode, true);
  check(base.count === 327 && base.zip === '59f7413fe6cccb1ee37ca4e26b082006640b8a6784721f8189f5f21fcececc10', 'archive');
  const read = fs.readFileSync.bind(fs);
  const windows = Object.create(fs);
  windows.readFileSync = file => encode(read(file).toString('utf8').replace(/\r?\n/g, '\r\n'));
  const other = builder.build(root, windows, path, digest, encode, true);
  check(base.zip === other.zip && base.html === other.html, 'line endings');
  for (const name of ['Start.cmd', 'test_group.py', 'Secretary.html', 'Check-Tables.html']) {
    const changed = Object.create(fs);
    changed.readFileSync = file => file === path.join(root, name)
      ? encode(read(file).toString('utf8') + '\nsynthetic change\n') : read(file);
    let rejected = false;
    try {builder.build(root, changed, path, digest, encode, true);}
    catch (error) {rejected = /archive hash|source hash/.test(error.message);}
    check(rejected, 'tampered ' + name);
  }
  return base;
}

// Execute the same decoded-receipt cases as the Python runner, then vary
// the contact filter and all nonempty three-item receipt combinations.
async function testReceipts(builder, read, digest, run) {
  const changed = builder.readProgram(read, digest);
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
  const changed = builder.readProgram(read, digest);
  const page = changed.get('Secretary.html');
  const audit = changed.get('WX1-Check.html');
  const current = page.match(/const deviceVersion='(V\d+\.\d+)'/)[1];
  for (const prefix of ['微信秘书　/　', 'WX1 ']) {
    const older = audit.replace(prefix + current, prefix + 'V0.001');
    require('node:assert/strict').throws(() => builder.checkAuditVersion(page, older), /WX1 version mismatch/);
  }
  const panel = changed.get('test_sheet_panel.py');
  check(digest(panel) === '91013772873163ba8d23a38fee39769e3a55fb96e129432f9d9ef2db96316f22', 'adapter source');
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
  for (const name of ['test_sheet_month.py', 'test_sheet_cash.py', 'test_sheet_recap.py', 'test_sheet_circle.py']) {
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
  const direct = read('Secretary.html');
  check(hash(direct) === info.html && direct.includes("const deviceVersion='V0.354'"), 'direct page');
  check(read('serve.py').includes('DOWNLOAD = "Secretary-v0.354.html"'), 'local server version');
  check(read('Start.cmd').includes('start "" "%ROOT%Secretary.html"'), 'no-python fallback');
  check(read('tools/build-page.py').includes(info.html), 'python verifier');
  const [base, matrix] = await testReceipts(require('./build-trial.cjs'), read, hash,
    script => vm.runInNewContext(script, {}));
  console.log('PASS', base, 'merge cases and', matrix, 'contact filter cases');
  await testMonthly(require('./build-trial.cjs'), read, hash,
    script => vm.runInNewContext(script, {
      trialAssert: require('node:assert/strict'), Blob, Event, EventTarget,
      TextEncoder, TextDecoder, crypto: crypto.webcrypto, setTimeout, clearTimeout
    }));
  console.log('PASS contact intervals, profile matching, monthly cash contrasts, schema compatibility, contact years, gaps, dated reports and monthly calendar, source isolation, cross-month cash review and undo');
  await testStandalone(read('Check-Tables.html'),
    s => crypto.createHash('sha256').update(s).digest('base64'),
    script => vm.runInNewContext(script, {
      trialAssert: require('node:assert/strict'), Blob, TextEncoder, TextDecoder, console
    }));
  await testWeb(read('Try-Latest.html'), read('Secretary.html'), {
    csp: s => crypto.createHash('sha256').update(s).digest('base64'),
    crypto: crypto.webcrypto, Blob, Encoder: TextEncoder, Decoder: TextDecoder,
    run: (script, sandbox) => vm.runInNewContext(script, sandbox),
    hash, target: info.html
  });
  console.log('PASS V0.354 archive, Windows newlines, changed inputs, browser output and cancellation');
}
if (require.main === module) main().catch(error => {
  console.error(error.message);
  console.error('V0.354 checks failed. Restore an independent, complete trial checkout.');
  process.exitCode = 1;
});
