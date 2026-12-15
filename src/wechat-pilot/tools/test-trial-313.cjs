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
  check(base.count === 324 && base.zip === 'c8d63974418ec6afca12d3e6a4f15da23d5e8e2d5f7b2d0e0b3e4e39fd0b6623', 'archive');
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

async function main() {
  const fs = require('node:fs'), path = require('node:path');
  const crypto = require('node:crypto'), vm = require('node:vm');
  const root = path.resolve(__dirname, '..');
  const hash = data => crypto.createHash('sha256').update(data).digest('hex');
  const info = testArchive(require('./trial-313.cjs'), fs, path, root, hash,
    text => Buffer.from(text, 'utf8'));
  const read = name => fs.readFileSync(path.join(root, name), 'utf8').replace(/\r\n/g, '\n');
  await testWeb(read('Try-313.html'), read('Secretary.html'), {
    csp: s => crypto.createHash('sha256').update(s).digest('base64'),
    crypto: crypto.webcrypto, Blob, Encoder: TextEncoder, Decoder: TextDecoder,
    run: (script, sandbox) => vm.runInNewContext(script, sandbox),
    hash, target: info.html
  });
  console.log('PASS V0.313 archive, Windows newlines, changed inputs, browser output and cancellation');
}
if (require.main === module) main().catch(() => {
  console.error('V0.313 checks failed. Restore an independent, complete trial checkout.');
  process.exitCode = 1;
});
