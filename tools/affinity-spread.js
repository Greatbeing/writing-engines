'use strict';
// 量一量“胃口吻合度”到底有没有区分度：130 篇稿子里，前三名的吻合度
// 有多少次是互不相同的？如果经常并列，说明这个指标没解决原来那个问题。
const fs = require('fs');
const path = require('path');

globalThis.MIRROR_CONST = JSON.parse(fs.readFileSync(path.join(__dirname, 'mirror-consts.json'), 'utf8'));
const Core = require(path.join(__dirname, 'mirror-core.js'));
const data = JSON.parse(fs.readFileSync(path.join(__dirname, 'mirror-data.json'), 'utf8'));

const files = process.argv.slice(2);
let tie3 = 0, tie1 = 0, allSame = 0;
const spread = [];

for (const f of files) {
  const text = fs.readFileSync(f, 'utf8');
  const r = Core.engineAffinity(text, data);
  if (!r.length) continue;
  const vals = r.slice(0, 3).map(e => e.margin.toFixed(2));
  if (vals[0] === vals[1] && vals[1] === vals[2]) allSame++;
  else if (vals[0] === vals[1] || vals[1] === vals[2]) tie3++;
  else tie1++;
  const all = r.map(e => e.margin);
  spread.push(Math.max(...all) - Math.min(...all));
}

const n = files.length;
console.log(`样本 ${n} 篇`);
console.log(`前三分全并列：${allSame}（${(allSame / n * 100).toFixed(0)}%）`);
console.log(`前三分有并列：${tie3}（${(tie3 / n * 100).toFixed(0)}%）`);
console.log(`前三分互不相同：${tie1}（${(tie1 / n * 100).toFixed(0)}%）`);
spread.sort((a, b) => a - b);
console.log(`全 17 家的极差：中位 ${spread[Math.floor(n / 2)].toFixed(1)}，`
  + `最小 ${spread[0].toFixed(1)}，最大 ${spread[n - 1].toFixed(1)}`);
