'use strict';
// Rebuild the trial from the shipped source tree. No shell, network, or data folders.
const expected = {
  "Secretary.html": [
    "f547b103a169abd4622d048f61e4a07350cd81eabf7b563af202881935a5371e",
    "4b534d502db98f28276da1ee92131db2a9cddd8170fc6cdb5a71b16b7979876b"
  ],
  "test_sheet_rooms.py": [
    "730b725405b43deada6bfd5f857a4502b205486b8546c4962ea5d58022bacac5",
    "57fec6a7e2194c9e92b4fbbcc435cb8df2d0d297c87be54ec4388348e6e18e74"
  ],
  "serve.py": [
    "52ece08333ea9826f8fab4cfdd44bc39835a00f079ef1f2d8aa70c05467c165a",
    "fea4368a5a3bd0f144617ca685d81089eba64c5b8154e76820f92ea897d9f207"
  ],
  "WX1-Check.html": [
    "dc7ccc3cdfcdadd8825f43571b4d181915aeb81cbc5ad1bfc72564212d122376",
    "e5120b3d3194ff651c16375a42e49209d22a0f0360137b90b596a6aab6d9bcf4"
  ],
  "tools/Inspect-Local.ps1": [
    "c5d18d816df542dc9751fd52dcfd5d90bbc4b9d1022584058cc2ef54e661defd",
    "16e75060d7d32201da9e7addb3b921fb0a780edfdbc5c85ff3b6c23bed4deafc"
  ],
  "README.md": [
    "a3c6671998611dd40ba578e40b0ee4aee2466f92282af6c9179cfb1ab68894df",
    "8c17e39e1fea8dfcf3cff9f5d0004cf7556d5d578326858a0be1221f7664f605"
  ],
  "docs/Coverage.md": [
    "61b35998df01cddd27fdc1b1162cc1947b0d0de58aca239fafbd0cf0ec404d38",
    "fb635de4bbdd97e486de61cedc6e80c0b5f02e351b52835e21db2794779682b5"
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
    "60d2370eb453df262d4bb6ad4fcbce70fbc1932dd0b9222c16923fc84d1db2e3"
  ],
  "test_sheet_cash.py": [
    "cbfac05ba0ca75286797efb4aa14efbabea6819422c8163f715a68303a2c39ff",
    "4b738a3e13442ba8a9f65eb8d16d8182a1ed17b3db5b97414c456138565aa7c1"
  ],
  "test_sheet_recap.py": [
    "e0a677160027effa79ca1dcdf975ada9cb6c8e5d8c3e300b25f97d49f307ff06",
    "a21ca7f41c4c9e4e299052768a287384b13238b4c350837630f6779855602904"
  ],
  "test_sheet_panel.py": [
    "1b45504f49e4981676a906c424da07ee0b41ffd8a91aedcd7be877a4ad938f76",
    "20e2a47fef2d469da8414fd83cbe4311b025e9ea7177aa99b2aff8d8177344b1"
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
  const changes = applyUpdates(read('updates/V0.321.patch'), read, digest);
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
  ensure(packageHash === '8b42a0bd56d58196486dd6a83832505476b655345621b9ca9d88c8098732db25', 'archive hash');
  const out = path.join(root, 'Trial-321');
  const outputs = [
    ['Secretary-v0.321.html', page],
    ['Secretary-v0.321.zip', zip]
  ];
  if (!checkOnly) {
    if (!fs.existsSync(out)) fs.mkdirSync(out);
    ensure(fs.lstatSync(resolve('Trial-321')).isDirectory(), 'output directory');
    const missing = [];
    for (const [name, content] of outputs) {
      const p = path.join(out, name);
      if (fs.existsSync(p)) {
        const existing = fs.lstatSync(resolve('Trial-321/' + name));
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
    console.log('V0.321 |', info.count, 'files');
    console.log('HTML SHA-256', info.html);
    console.log('ZIP  SHA-256', info.zip);
    if (!argv.length) console.log('Ready: Trial-321/Secretary-v0.321.html');
  } catch (err) {
    if (err.message === 'archive hash') console.error('Program files differ from the verified trial. No new files were written.');
    if (err.message === 'conflicting trial output') console.error('A different trial already exists. Keep it and use another directory.');
    console.error('Trial build stopped. Use a fresh, complete checkout and a writable folder. No existing output is overwritten.');
    process.exitCode = 1;
  }
}
