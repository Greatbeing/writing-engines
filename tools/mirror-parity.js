/* 风格体检：JS 侧跑一遍 diagnose，输出 JSON 供 Python 比对。
 * 用法：node tools/mirror-parity.js <consts.json> <data.json> <file...>
 */
'use strict';
const fs = require('fs');
const path = require('path');

const constsPath = process.argv[2];
const dataPath = process.argv[3];
const files = process.argv.slice(4);

globalThis.MIRROR_CONST = JSON.parse(fs.readFileSync(constsPath, 'utf8'));
const Core = require(path.join(__dirname, 'mirror-core.js'));
const data = JSON.parse(fs.readFileSync(dataPath, 'utf8'));

const out = {};
for (const f of files) {
  const text = fs.readFileSync(f, 'utf8');
  const r = Core.diagnose(text, data);
  out[f] = r ? {
    chars: r.chars,
    sentences: r.sentences,
    avg_len: r.avg_len,
    family_total: r.family_total,
    found: r.found,
    missing: r.missing,
    generic: r.scores.generic,
  } : null;
}
process.stdout.write(JSON.stringify(out));
