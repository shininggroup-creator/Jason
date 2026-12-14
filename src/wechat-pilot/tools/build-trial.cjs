'use strict';
// Rebuild the trial from the shipped source tree. No shell, network, or data folders.
const expected = {
  "Secretary.html": [
    "f547b103a169abd4622d048f61e4a07350cd81eabf7b563af202881935a5371e",
    "65c65bc97096bb1d1dd17c105e1a60d170636f20c0a0c8f23f12db5aa9d84dfa"
  ],
  "test_sheet_rooms.py": [
    "730b725405b43deada6bfd5f857a4502b205486b8546c4962ea5d58022bacac5",
    "57fec6a7e2194c9e92b4fbbcc435cb8df2d0d297c87be54ec4388348e6e18e74"
  ],
  "serve.py": [
    "52ece08333ea9826f8fab4cfdd44bc39835a00f079ef1f2d8aa70c05467c165a",
    "80ce1ef24535d5674f40db8c3c84f0966b5ffbad19190c3b96a1402bc4750517"
  ],
  "WX1-Check.html": [
    "dc7ccc3cdfcdadd8825f43571b4d181915aeb81cbc5ad1bfc72564212d122376",
    "c4df4f984d6128b3bc0f99df411ddaa99425c937697d5a49f569f063379da3b6"
  ],
  "tools/Inspect-Local.ps1": [
    "c5d18d816df542dc9751fd52dcfd5d90bbc4b9d1022584058cc2ef54e661defd",
    "f679fa49e85124ad85bcca37c625da31f243297ed5b787fbe4c0d4192c4da148"
  ],
  "README.md": [
    "a3c6671998611dd40ba578e40b0ee4aee2466f92282af6c9179cfb1ab68894df",
    "a8d6e470b76bf0d6b5d8395b34c4d0940e96eacf015702e2da44948c6b278b8e"
  ],
  "docs/Coverage.md": [
    "61b35998df01cddd27fdc1b1162cc1947b0d0de58aca239fafbd0cf0ec404d38",
    "ee5312aee4034b23788c26c3e50e60d1466edbd572f477507e762fa17993709b"
  ],
  "test_pocket_trial.py": [
    "1043f7c07d0d802863b9caae6ef087e9bd1ef4b45f2f1b21dd05ac3f6a40ed1e",
    "135567d5d39d066862b0856fccca863c25a5b4ed68bae2c09eddb854b4130ffa"
  ],
  "test_pocket_next.py": [
    "dac28dc30a023d901be1ef4d3d3ff9c5946dcddd5c4b60e1ff3b00fd80426357",
    "2a4c2ed3d0cd0dda749509ea3126a6b57032d11eb5991a4b39d00ad3d8a7c598"
  ],
  "test_sheet_month.py": [
    "177156c88a4c37d975efb5ba09a87a85ce12a131444ec3493a27ffef259c68ac",
    "944ecc191d37f62cf0bda2031b9c3ac08f43d410f48d90f9ebded73d91849c37"
  ],
  "test_sheet_cash.py": [
    "cbfac05ba0ca75286797efb4aa14efbabea6819422c8163f715a68303a2c39ff",
    "acea323a7db22395bea8cb9819c0df7dfcef7939dae4f5471fe539ee03dce5d5"
  ],
  "test_sheet_recap.py": [
    "e0a677160027effa79ca1dcdf975ada9cb6c8e5d8c3e300b25f97d49f307ff06",
    "a21ca7f41c4c9e4e299052768a287384b13238b4c350837630f6779855602904"
  ]
};

function ensure(ok, what) {
  if (!ok) throw new Error(what);
}
function normalized(text) {
  return text.replace(/\r\n/g, '\n');
}
function applyUpdates(patch, read, digest) {
  const lines = normalized(patch).split('\n');
  ensure(lines.pop() === '', 'patch tail');
  const changed = new Map();
  let pos = 0;
  const dir = 'src/wechat-pilot/';
  for (const [name, [base, wanted]] of Object.entries(expected)) {
    const file = dir + name;
    ensure(lines[pos++] === 'diff --git a/' + file + ' b/' + file &&
      lines[pos++] === '--- a/' + file && lines[pos++] === '+++ b/' + file, name);
    const before = normalized(read(name));
    ensure(digest(before) === base, name + ' baseline');
    const rows = before.split('\n'), result = [];
    let index = 0;
    while (lines[pos] && lines[pos].startsWith('@@ ')) {
      const match = /^@@ -(\d+),(\d+) \+(\d+),(\d+) @@$/.exec(lines[pos++]);
      ensure(match, 'patch header');
      const start = Number(match[1]) - 1;
      ensure(start >= index && start < rows.length, 'old location');
      result.push(...rows.slice(index, start));
      index = start;
      const written = result.length;
      ensure(written === Number(match[3]) - 1, 'new location');
      while (pos < lines.length && (!lines[pos] || /^[ +\-]/.test(lines[pos]))) {
        const line = lines[pos++] || ' ', value = line.slice(1);
        if (line[0] !== '+') ensure(rows[index++] === value, 'context');
        if (line[0] !== '-') result.push(value);
      }
      ensure(index - start === Number(match[2]) && result.length - written === Number(match[4]), 'length');
    }
    result.push(...rows.slice(index));
    const updated = result.join('\n');
    ensure(digest(updated) === wanted, name + ' result');
    changed.set(name, updated);
  }
  ensure(pos === lines.length, 'extra patch');
  return changed;
}

function bundleNames(source) {
  // Read only a literal list in the already verified launcher. Never evaluate Python.
  const m = /^FILES = \(([^)]+)\)/m.exec(source);
  ensure(m, 'manifest');
  const names = JSON.parse('[' + m[1] + ']');
  ensure(names.length === 324 && new Set(names).size === names.length, 'manifest size');
  for (const name of names) {
    ensure(/^(?:(?:tools|docs)\/)?[A-Za-z0-9_.-]+\.(?:cmd|ps1|html|md|py)$/i.test(name), 'name');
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
  const changes = applyUpdates(read('updates/V0.318.patch'), read, digest);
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
  ensure(digest(page) === expected['Secretary.html'][1], 'page hash');
  const zip = assembleZip(entries);
  const packageHash = digest(zip);
  ensure(packageHash === '1f96c41565aac431d5c1c2df9c9bb8805bf81a1916f70b78c942dc1c07f23b33', 'archive hash');
  const out = path.join(root, 'Trial-318');
  const outputs = [
    ['Secretary-v0.318.html', page],
    ['Secretary-v0.318.zip', zip]
  ];
  if (!checkOnly) {
    if (!fs.existsSync(out)) fs.mkdirSync(out);
    ensure(fs.lstatSync(resolve('Trial-318')).isDirectory(), 'output directory');
    const missing = [];
    for (const [name, content] of outputs) {
      const p = path.join(out, name);
      if (fs.existsSync(p)) {
        const existing = fs.lstatSync(resolve('Trial-318/' + name));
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

module.exports = {build, applyUpdates, bundleNames, crc32};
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
    console.log('V0.318 |', info.count, 'files');
    console.log('HTML SHA-256', info.html);
    console.log('ZIP  SHA-256', info.zip);
    if (!argv.length) console.log('Ready: Trial-318/Secretary-v0.318.html');
  } catch (err) {
    if (err.message === 'archive hash') console.error('Program files differ from the verified trial. No new files were written.');
    if (err.message === 'conflicting trial output') console.error('A different trial already exists. Keep it and use another directory.');
    console.error('Trial build stopped. Use a fresh, complete checkout and a writable folder. No existing output is overwritten.');
    process.exitCode = 1;
  }
}
