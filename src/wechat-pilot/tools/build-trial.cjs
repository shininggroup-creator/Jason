'use strict';
// Rebuild the trial from the shipped source tree. No shell, network, or data folders.
const expected = {
  "Secretary.html": "fb60f8f031a4be893cc962ea6004453aa8bdeb046ad07157018447739140cb82",
  "test_sheet_rooms.py": "57fec6a7e2194c9e92b4fbbcc435cb8df2d0d297c87be54ec4388348e6e18e74",
  "serve.py": "d3380d752697edefd8f24a50d5c13313cc0187ef97da5098068fdd0ad7e8fca7",
  "WX1-Check.html": "4082b4ccfad3edbedb5fbe491c35f082126c380b6dc5380d4705d1dd9d2eb846",
  "tools/Inspect-Local.ps1": "73dde13b633998ba7d71b9fa12adb6f92c9af72a669d6676803c845500c4cbbf",
  "README.md": "70c18dc706e86b99fab1fdebcf11d36de391a1255e28e5b86e5e4630daa3b336",
  "docs/Coverage.md": "98d69dc3bac6e54a5606609e78dc94296abfba0351dd7b0724b594dc4b9795b3",
  "test_pocket_trial.py": "135567d5d39d066862b0856fccca863c25a5b4ed68bae2c09eddb854b4130ffa",
  "test_pocket_next.py": "2a4c2ed3d0cd0dda749509ea3126a6b57032d11eb5991a4b39d00ad3d8a7c598",
  "test_sheet_month.py": "457ec3801a18c42ff6151ded415e3ec0548238cab03b1f8301beeb8eb48714dc",
  "test_sheet_cash.py": "4b738a3e13442ba8a9f65eb8d16d8182a1ed17b3db5b97414c456138565aa7c1",
  "test_sheet_recap.py": "a21ca7f41c4c9e4e299052768a287384b13238b4c350837630f6779855602904",
  "test_sheet_panel.py": "8f4d86261e127b48ffeb677edca4c1e47382edb7749c88ae8aa817a61d601b5d",
  "tools/local_tables.py": "c1c9e297423c2fe07ca96d57d0fa300994c86f5ac0b299f59a4a17f25146875f",
  "test_sheet_identity.py": "baa3b2bbb7ca8c2f7dfd8490221d984533bba374e2cfdfe041073994e0f461cb",
  "test_sheet_circle.py": "353980b0e5b3c940ce82c386da8a5760480a5d07a7f4b5f9043e85c66b4f041b",
  "Start.cmd": "8ba4047890732bee21a09c9b0f51223fb56a93bb32f2e41e80da4d9fcf40303d",
  "Verify-Local.cmd": "d4b57055fb7da001e4a3658492285e5352e27f3ca222cdd371ce08697978e6d8",
  "tools/verify-tables.cjs": "829d5f1e5753b032f4ccb1e8787421030daa6adf324166ebd7fa0aec3b7786a4"
};

function ensure(ok, what) {
  if (!ok) throw new Error(what);
}
function normalized(text) {
  return text.replace(/\r\n/g, '\n');
}
function readProgram(read, digest) {
  const files = new Map();
  for (const [name, wanted] of Object.entries(expected)) {
    const source = normalized(read(name));
    ensure(digest(source) === wanted, name + ' source hash');
    files.set(name, source);
  }
  return files;
}

function bundleNames(source) {
  // Read only a literal list in the already verified launcher. Never evaluate Python.
  const m = /^FILES = \(([^)]+)\)/m.exec(source);
  ensure(m, 'manifest');
  const names = JSON.parse('[' + m[1] + ']');
  ensure(names.length === 326 && new Set(names).size === names.length, 'manifest size');
  for (const name of names) {
    ensure(name === 'tools/verify-tables.cjs' || /^(?:(?:tools|docs)\/)?[A-Za-z0-9_.-]+\.(?:cmd|ps1|html|md|py)$/i.test(name), 'name');
  }
  ensure(Object.keys(expected).every(name => names.includes(name)) && names.includes('Start.cmd'), 'missing file');
  return names;
}

const crcTable = Uint32Array.from({length: 256}, (_, b) => {
  let c = b;
  for (let i = 0; i < 8; i++) c = c & 1 ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
  return c;
});
function crc32(data) {
  let c = 0xffffffff;
  for (const b of data) c = crcTable[(c ^ b) & 255] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}
function assembleZip(entries) {
  // Standard ZIP store method, ASCII relative paths. Use a fixed DOS date (1980-01-01).
  const parts = [], index = [];
  let offset = 0, size = 0;
  for (const [name, data] of entries) {
    const local = new Uint8Array(30 + name.length);
    const l = new DataView(local.buffer);
    l.setUint32(0, 0x04034b50, true);
    l.setUint16(4, 20, true);
    l.setUint16(12, 33, true);
    l.setUint32(14, crc32(data), true);
    l.setUint32(18, data.length, true);
    l.setUint32(22, data.length, true);
    l.setUint16(26, name.length, true);
    local.set(Uint8Array.from(name, c => c.charCodeAt(0)), 30);
    const center = new Uint8Array(46 + name.length);
    const d = new DataView(center.buffer);
    d.setUint32(0, 0x02014b50, true);
    d.setUint16(4, 20, true);
    center.set(local.subarray(4, 30), 6);
    d.setUint32(42, offset, true);
    center.set(local.subarray(30), 46);
    index.push(center);
    parts.push(local, data);
    offset += local.length + data.length;
    size += center.length;
    ensure(offset + size < 128 * 1024 * 1024, 'package too large');
  }
  const end = new Uint8Array(22), e = new DataView(end.buffer);
  e.setUint32(0, 0x06054b50, true);
  e.setUint16(8, index.length, true);
  e.setUint16(10, index.length, true);
  e.setUint32(12, size, true);
  e.setUint32(16, offset, true);
  const archive = new Uint8Array(offset + size + end.length);
  let at = 0;
  for (const part of [...parts, ...index, end]) {
    archive.set(part, at);
    at += part.length;
  }
  return archive;
}

function build(root, fs, path, digest, encode, checkOnly) {
  function resolve(name) {
    let at = root;
    for (const segment of name.split('/')) {
      if (!segment || segment === '.' || segment === '..' || /[\\:]/.test(segment)) throw Error('path');
      at = path.join(at, segment);
      ensure(!fs.lstatSync(at).isSymbolicLink(), 'unexpected link');
    }
    return at;
  }
  function bytes(name) {
    const p = resolve(name);
    const info = fs.lstatSync(p);
    ensure(info.isFile() && info.size < 8 * 1024 * 1024, name);
    return fs.readFileSync(p);
  }
  const read = name => bytes(name).toString('utf8');
  const changes = readProgram(read, digest);
  const entries = new Map();
  let size = 0;
  for (const name of bundleNames(changes.get('serve.py'))) {
    // Match the repository bytes even on an automatic CRLF checkout.
    const data = encode(changes.has(name) ? changes.get(name) : normalized(read(name)));
    size += data.length;
    ensure(size < 120 * 1024 * 1024, 'inputs too large');
    entries.set(name, data);
  }
  const page = entries.get('Secretary.html');
  ensure(digest(page) === expected['Secretary.html'], 'page hash');
  const zip = assembleZip(entries);
  const packageHash = digest(zip);
  ensure(packageHash === 'c32040d93b34e72df1f3fa90841a1c9e605218467b05fc4972702b46a95de587', 'archive hash');
  const out = path.join(root, 'Trial-330');
  const outputs = [
    ['Secretary-v0.330.html', page],
    ['Secretary-v0.330.zip', zip]
  ];
  if (!checkOnly) {
    if (!fs.existsSync(out)) fs.mkdirSync(out);
    ensure(fs.lstatSync(resolve('Trial-330')).isDirectory(), 'output directory');
    const missing = [];
    for (const [name, content] of outputs) {
      const p = path.join(out, name);
      if (fs.existsSync(p)) {
        const existing = fs.lstatSync(resolve('Trial-330/' + name));
        ensure(existing.isFile() && existing.size === content.length &&
          digest(fs.readFileSync(p)) === digest(content), 'conflicting trial output');
      } else missing.push([p, content]);
    }
    for (const [p, content] of missing) {
      fs.writeFileSync(p, content, {flag: 'wx'});
      ensure(digest(fs.readFileSync(p)) === digest(content), 'output verification');
    }
  }
  return {count: entries.size, html: digest(page), zip: packageHash};
}

module.exports = {build, readProgram, bundleNames, crc32};
if (require.main === module) {
  try {
    const fs = require('node:fs');
    const path = require('node:path');
    const crypto = require('node:crypto');
    const argv = process.argv.slice(2);
    ensure(!argv.length || (argv.length === 1 && argv[0] === '--check'), 'arguments');
    const digest = data => crypto.createHash('sha256').update(data).digest('hex');
    const info = build(path.resolve(__dirname, '..'), fs, path, digest,
      s => Buffer.from(s, 'utf8'), argv[0] === '--check');
    console.log('V0.330 |', info.count, 'files');
    console.log('HTML SHA-256', info.html);
    console.log('ZIP  SHA-256', info.zip);
    if (!argv.length) console.log('Ready: Trial-330/Secretary-v0.330.html');
  } catch (err) {
    if (err.message === 'archive hash') console.error('Program files differ from the verified trial. No new files were written.');
    if (err.message === 'conflicting trial output') console.error('A different trial already exists. Keep it and use another directory.');
    console.error('Trial build stopped. Use a fresh, complete checkout and a writable folder. No existing output is overwritten.');
    process.exitCode = 1;
  }
}
