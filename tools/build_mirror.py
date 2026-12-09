#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成风格体检网页（docs/eval/mirror/，挂在评测线下）。

设计约束（见 STRATEGY.md 抓手一）：
  · 纯静态，不上传正文、不建账号、无 API、零边际成本
  · 规则移植自 tools/diagnose.py；**词表与正则不手抄**——用 ast 从
    ai-flavor-checker.py / diagnose.py 里抽出来，Python 改了这里跟着变
  · 单文件页面（数据与引擎都内联），file:// 打开也能跑

用法：
    python tools/build_mirror.py            # 抽常量 + 建页
    python tools/build_mirror.py --consts   # 只抽常量到 tools/mirror-consts.json
"""
import ast
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "docs" / "eval" / "mirror"
CONSTS_PATH = HERE / "mirror-consts.json"

sys.path.insert(0, str(HERE))


# ---------------------------------------------------------------- AST 抽取
def _module_assigns(path):
    """返回 {名字: 值}；只认模块顶层的简单赋值。

    先试 ast.literal_eval，失败再用已知名字做受限求值——PRACTICE 里引用了
    EX01/EX02/EX03 这类字符串常量，不解析名字就取不到。
    """
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    out = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        tgt = node.targets[0]
        if not isinstance(tgt, ast.Name):
            continue
        try:
            out[tgt.id] = ast.literal_eval(node.value)
            continue
        except ValueError:
            pass
        try:
            expr = ast.Expression(body=node.value)
            ast.fix_missing_locations(expr)
            out[tgt.id] = eval(compile(expr, "<const>", "eval"),
                               {"__builtins__": {}}, dict(out))
        except Exception:
            pass
    return out


def _regexes(path):
    """抽出 re.compile(r"...") 的 pattern 字符串。"""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    out = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        tgt = node.targets[0]
        if not isinstance(tgt, ast.Name):
            continue
        v = node.value
        if (isinstance(v, ast.Call) and isinstance(v.func, ast.Attribute)
                and v.func.attr == "compile" and isinstance(v.func.value, ast.Name)
                and v.func.value.id == "re" and v.args):
            try:
                out[tgt.id] = ast.literal_eval(v.args[0])
            except ValueError:
                pass
    return out


def extract_consts():
    dg = _module_assigns(HERE / "diagnose.py")
    dg_re = _regexes(HERE / "diagnose.py")
    ck = _module_assigns(HERE / "ai-flavor-checker.py")
    ck_re = _regexes(HERE / "ai-flavor-checker.py")

    consts = {
        # diagnose.py
        "EMOTION_WORDS": dg["EMOTION_WORDS"],
        "SELF_MOCK": dg["SELF_MOCK"],
        "SUMMARY_TAIL": dg["SUMMARY_TAIL"],
        "ABSTRACT_WORDS": dg["ABSTRACT_WORDS"],
        "CONCRETE_PLACES": dg["CONCRETE_PLACES"],
        "PRACTICE": {k: list(v) for k, v in dg["PRACTICE"].items()},
        "RE_STRONG_NUM": dg_re["RE_STRONG_NUM"],
        "RE_MEASURE": dg_re["RE_MEASURE"],
        "RE_DIGIT": dg_re["RE_DIGIT"],
        "RE_QUOTE": dg_re["RE_QUOTE"],
        # ai-flavor-checker.py
        "HARD_OFFICIAL": ck["HARD_OFFICIAL"],
        "SOFT_OFFICIAL": ck["SOFT_OFFICIAL"],
        "ABSTRACT": ck["ABSTRACT"],
        "COLLOQUIAL": ck["COLLOQUIAL"],
        "RE_HARD_PATTERN": ck_re["RE_HARD_PATTERN"],
        "RE_FORMULA": ck_re["RE_FORMULA"],
        "RE_DIGITS": ck_re["RE_DIGITS"],
        "RE_YIZHE_DEMON": ck_re["RE_YIZHE_DEMON"],
    }
    # JS 正则不做 lookbehind 兼容处理，这里确认没有用到
    for k, v in consts.items():
        if isinstance(v, str) and "(?<" in v and "(?<=" not in v:
            raise SystemExit(f"[error] {k} 用了 JS 不支持的写法：{v}")
    return consts


# ---------------------------------------------------------------- 站点数据
def families():
    atoms = json.loads((ROOT / "atoms/index.json").read_text(encoding="utf-8"))
    from collections import Counter, defaultdict
    count = Counter(a["family"] for a in atoms)
    engines = defaultdict(set)
    for a in atoms:
        engines[a["family"]].add(a["engine"].replace("-writing", ""))
    shared = [f for f, _ in count.most_common() if f != "独有"]
    return atoms, count, engines, shared


def atom_details():
    """从已生成的原子页里抽“一句话”与“最小练习”。

    原子页是 build_atoms 的产物；没有页面就跳过（体检页会退化成只给链接）。
    """
    out = {}
    d = ROOT / "docs" / "atoms"
    if not d.exists():
        return out
    for p in d.glob("*.html"):
        m = re.match(r"^([a-z]+)\.(\d+)$", p.stem)
        if not m:
            continue
        t = p.read_text(encoding="utf-8")
        t = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", t)
        t = re.sub(r"<[^>]+>", "\n", t)
        t = re.sub(r"[ \t]+", " ", t)
        lines = [x.strip() for x in t.split("\n") if x.strip()]
        flat = "\n".join(lines)
        one = re.search(r"一句话\s*[：:]\s*(.+)", flat)
        prac = re.search(r"最小练习\s*[：:]\s*(.+)", flat)
        out[p.stem] = {
            "id": p.stem,
            "one": (one.group(1).strip() if one else ""),
            "practice": (prac.group(1).strip() if prac else ""),
        }
    return out


def _lcs(a, b):
    """最长公共子串长度——用来判断原子名跟族名有多近。"""
    best = 0
    prev = [0] * (len(b) + 1)
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        for j in range(1, len(b) + 1):
            if a[i - 1] == b[j - 1]:
                cur[j] = prev[j - 1] + 1
                if cur[j] > best:
                    best = cur[j]
        prev = cur
    return best


def family_reps(atoms, details):
    """每个族挑一个代表原子。

    先按“与族名的重合度”挑（族“小处起笔”应落在“小处切入”上，而不是
    名字更短的“开场白”），再按名字长短、id 定序。
    """
    by_fam = {}
    for a in atoms:
        fam = a["family"]
        if fam == "独有":
            continue
        by_fam.setdefault(fam, []).append(a)
    reps = {}
    for fam, lst in by_fam.items():
        lst = sorted(lst, key=lambda a: (-_lcs(fam, a["name"]), len(a["name"]), a["id"]))
        a = lst[0]
        det = details.get(a["id"], {})
        reps[fam] = {
            "id": a["id"],
            "name": a["name"],
            "engine": a["engine"].replace("-writing", ""),
            "one": det.get("one", ""),
            "practice": det.get("practice", ""),
            "n": len(lst),
        }
    return reps


def build_data():
    consts = extract_consts()
    atoms, count, engines, shared = families()
    details = atom_details()
    reps = family_reps(atoms, details)
    profiles = json.loads((HERE / "engine_profiles.json").read_text(encoding="utf-8"))
    return consts, {
        "profiles": profiles["profiles"],
        "familyCount": dict(count),
        "familyEngines": {k: sorted(v) for k, v in engines.items()},
        "sharedFamilies": shared,
        "reps": reps,
    }


# ---------------------------------------------------------------- 页面
CSS = """
.mir{max-width:760px;margin:0 auto;padding:52px 28px 30px}
.mir .sub{font:12px var(--mono);color:var(--ink2);letter-spacing:.18em;margin-bottom:10px}
.mir h1{font:900 clamp(28px,4vw,42px)/1.3 var(--serif);letter-spacing:.05em;margin:0 0 10px}
.mir .lead{font:400 16.5px/1.85 var(--serif);color:var(--ink2);margin:0 0 8px}
.mir hr.rule{border:0;border-top:1px solid var(--zhu);width:64px;margin:22px 0 26px}
.inbox{border:1px solid var(--rule);background:#fff;border-radius:2px;overflow:hidden}
.inbox textarea{width:100%;min-height:190px;border:0;outline:0;resize:vertical;display:block;
 padding:18px 20px;font:400 16px/1.9 var(--serif);color:var(--ink);background:transparent}
.inbox .row{display:flex;align-items:center;gap:14px;padding:10px 16px;border-top:1px solid var(--rule);
 background:#FAF7F0;flex-wrap:wrap}
.inbox .cnt{font:12px var(--mono);color:var(--ink2);letter-spacing:.06em}
.inbox .cnt b{font-weight:600;color:var(--ink)}
.inbox button{margin-left:auto;border:0;background:var(--ink);color:#F7F4EC;cursor:pointer;
 font:600 14px/1 var(--sans);letter-spacing:.14em;padding:11px 26px;border-radius:1px}
.inbox button:disabled{opacity:.35;cursor:not-allowed}
.inbox button:hover:not(:disabled){background:var(--zhu)}
.inbox .hint{display:block;padding:0 16px 10px;font:12px/1.6 var(--sans);color:var(--zhu)}
.inbox .hint:empty{display:none}
.privacy{font:12.5px/1.8 var(--sans);color:var(--ink2);margin:12px 0 0}
.privacy b{font-weight:600;color:var(--ink)}
#out{margin-top:34px}
#out:empty{display:none}
.scale{display:flex;gap:26px;flex-wrap:wrap;border-top:1px solid var(--rule);
 border-bottom:1px solid var(--rule);padding:16px 0;margin:0 0 30px}
.scale div{font:12px var(--mono);color:var(--ink2);letter-spacing:.08em}
.scale b{display:block;font:600 24px/1.3 var(--serif);color:var(--ink);letter-spacing:.02em}
.h2b{font:600 20px/1.6 var(--serif);letter-spacing:.04em;margin:38px 0 6px;padding-left:14px;position:relative}
.h2b::before{content:"";position:absolute;left:0;top:.6em;width:5px;height:5px;background:var(--zhu);border-radius:1px}
.h2b em{font:400 12.5px var(--mono);color:var(--ink2);font-style:normal;letter-spacing:.06em;margin-left:10px}
.fams{margin:16px 0 0}
.fam{display:grid;grid-template-columns:minmax(0,7.4em) minmax(0,1fr) 2.6em;gap:12px;align-items:center;
 padding:7px 0;border-bottom:1px solid var(--rule)}
.fam .nm{font:400 14px/1.4 var(--sans);color:var(--ink)}
.fam.off .nm{color:var(--ink2)}
.fam .bar{height:7px;background:#EAE4D6;border-radius:1px;overflow:hidden}
.fam .bar i{display:block;height:100%;background:var(--ink);width:0}
.fam.s1 .bar i{background:#B9AE96}
.fam.s2 .bar i{background:#6E6455}
.fam.s3 .bar i{background:var(--zhu)}
.fam .sc{font:11px var(--mono);color:var(--ink2);text-align:right}
.gap{border-left:2px solid var(--zhu);padding:2px 0 2px 16px;margin:20px 0}
.gap h3{font:600 16.5px/1.5 var(--serif);margin:0 0 4px;letter-spacing:.03em}
.gap h3 span{font:400 12px var(--mono);color:var(--ink2);letter-spacing:.06em;margin-left:8px}
.gap p{margin:6px 0;font:400 14.5px/1.8 var(--sans);color:var(--ink2)}
.gap p b{color:var(--ink);font-weight:600}
.gap .ex{font:400 14.5px/1.8 var(--serif);color:var(--ink)}
.gap a{font:400 13px var(--mono);letter-spacing:.06em;color:var(--ink);border-bottom:1px solid var(--zhu)}
.rank{margin:14px 0 0}
.rank div{display:flex;gap:12px;align-items:baseline;padding:6px 0;border-bottom:1px solid var(--rule);
 font:400 14px/1.5 var(--sans)}
.rank .no{font:11px var(--mono);color:var(--ink2);width:1.6em}
.rank .lb{flex:1}
.rank .sc{font:11.5px var(--mono);color:var(--ink2)}
.note{background:#EFE9DC;border-left:2px solid var(--zhu);padding:4px 18px 8px;margin:26px 0 10px}
.note p{margin:10px 0;font:400 13.5px/1.85 var(--sans);color:var(--ink2)}
.note b{color:var(--ink);font-weight:600}
.engine{margin:14px 0 0;font:400 13.5px/1.7 var(--sans);color:var(--ink2)}
.engine select{font:400 13.5px var(--sans);padding:5px 8px;border:1px solid var(--rule);background:#fff;
 max-width:14em;text-overflow:ellipsis}
@media(max-width:640px){
 .mir{padding:36px 20px 24px}
 .fam{grid-template-columns:minmax(0,6.2em) minmax(0,1fr) 2.2em;gap:8px}
 .inbox button{margin-left:0;width:100%}
 .scale{gap:16px}
}
"""

JS = r"""
(function(){
  var $=function(s,r){return (r||document).querySelector(s)};
  var ta=$('#ta'), btn=$('#go'), out=$('#out'), cnt=$('#cnt'), sel=$('#eng');
  var D=window.MIRROR_DATA, Core=window.MirrorCore;

  // 引擎下拉：默认 generic
  Object.keys(D.profiles).forEach(function(k){
    if(k==='generic') return;
    var o=document.createElement('option');
    o.value=k; o.textContent=D.profiles[k].label+'（'+k+'）';
    sel.appendChild(o);
  });

  function esc(s){return String(s).replace(/[&<>"]/g,function(c){
    return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
  function nchars(s){return s.replace(/\s+/g,'').length}

  function upd(){
    var n=nchars(ta.value);
    cnt.innerHTML='<b>'+n+'</b> 字';
    btn.disabled = n<60;
    hint.textContent = (n>=60 && n<300) ? '不到三百字，族判断会粗一些' : '';
  }
  var hint=document.getElementById('hint');
  ta.addEventListener('input',upd); upd();

  ta.addEventListener('keydown',function(e){
    if((e.metaKey||e.ctrlKey)&&e.key==='Enter'&&!btn.disabled){e.preventDefault();run()}
  });
  btn.addEventListener('click',run);
  sel.addEventListener('change',function(){ if(out.innerHTML) run(); });

  function run(){
    var text=ta.value;
    var extra = sel.value && sel.value!=='generic' ? [sel.value] : [];
    var data={profiles:D.profiles, familyCount:D.familyCount, familyEngines:D.familyEngines,
              sharedFamilies:D.sharedFamilies, extraEngines:extra};
    var r;
    try { r=Core.diagnose(text,data); } catch(err){ out.innerHTML='<p class="lead">出错了：'+esc(err.message)+'</p>'; return; }
    if(!r){ out.innerHTML='<p class="lead">去掉格式标记后没有正文，再贴一段试试。</p>'; return; }
    out.innerHTML=render(r,text);
    out.scrollIntoView({behavior:'smooth',block:'start'});
  }

  function render(r,text){
    var h=[];
    if(r.chars<300){
      h.push('<p class="privacy" style="color:var(--zhu)">这段 '+r.chars+' 字，不到三百。'
        +'篇幅越短，能落下的动作越少，下面的族判断会更粗——别把它当成定论。</p>');
    }
    h.push('<div class="scale">'
      +'<div>字数<b>'+r.chars+'</b></div>'
      +'<div>句数<b>'+r.sentences+'</b></div>'
      +'<div>平均句长<b>'+r.avg_len+'</b></div>'
      +'<div>检出动作<b>'+Object.keys(r.found).length+' / '+r.family_total+'</b></div>'
      +'</div>');

    // AI 腔分
    var g=r.scores.generic;
    var ek=extraKey(r);
    h.push('<h2 class="h2b">表层机器腔特征分<em>词表与句式密度统计，越低越少；不判定是否由 AI 生成</em></h2>');
    h.push('<div class="engine">通用口径 <b style="font:600 20px var(--serif)">'+g.total+'</b> / 100 · '
      +esc(g.grade.replace(/（.*?）/,''))+' · 门槛 &lt;'+g.pass_below
      +(ek? '　｜　'+esc(r.scores[ek].label)+' <b style="font:600 20px var(--serif)">'+r.scores[ek].total+'</b> / 100 · '+esc(r.scores[ek].grade.replace(/（.*?）/,''))+' · 门槛 &lt;'+r.scores[ek].pass_below:'')
      +'</div>');

    // 指纹
    h.push('<h2 class="h2b">文风指纹<em>'+r.family_total+' 个可判定的共用族，条越长证据越硬</em></h2><div class="fams">');
    var fams=r.detectable.map(function(f){
      var s=r.found[f]?r.found[f].score:0;
      return {f:f,s:s};
    }).sort(function(a,b){return b.s-a.s || (a.f<b.f?-1:1)});
    fams.forEach(function(x){
      var w=Math.round(x.s/3*100);
      h.push('<div class="fam s'+x.s+(x.s?'':' off')+'"><span class="nm">'+esc(x.f)+'</span>'
        +'<span class="bar"><i style="width:'+w+'%"></i></span>'
        +'<span class="sc">'+(x.s?'强中弱'.charAt(3-x.s):'—')+'</span></div>');
    });
    (r.undetectable||[]).forEach(function(f){
      h.push('<div class="fam off"><span class="nm">'+esc(f)+'</span>'
        +'<span class="bar"><i style="width:0"></i></span>'
        +'<span class="sc" title="没有可靠的表层特征">不估</span></div>');
    });
    h.push('</div>');
    if((r.undetectable||[]).length){
      h.push('<p class="privacy">“不估”的族没有可靠的表层特征，工具不替你猜——'
        +'它不在“命中”里，也不在“最缺”里。</p>');
    }

    // 行级证据：哪一行、命中哪一族、依据是什么
    var ev=Core.lineEvidence(text,r,5);
    h.push('<h2 class="h2b">行级证据<em>哪一句像、命中哪一族、依据是什么</em></h2>');
    if(!ev.length){
      h.push('<p class="lead">没有能定位到具体行的证据。</p>');
    } else {
      h.push('<div class="evs">');
      // 同一行命中多族时合并显示：句子只贴一次，下面列各族依据。
      var groups={},order=[];
      ev.forEach(function(e){
        var key=e.whole?('W:'+e.family):('L:'+e.line_no);
        if(!groups[key]){groups[key]={whole:e.whole,line_no:e.line_no,line:e.line,snippet:e.snippet,hits:[]};order.push(key);}
        groups[key].hits.push(e);
      });
      order.forEach(function(k){
        var g=groups[k];
        h.push('<div class="ev"><p><b>'+(g.whole?'全文统计':'第 '+g.line_no+' 行')+'</b>'
          +' · 命中 '+g.hits.length+' 族</p>'
          +'<p class="ex">'+esc(g.whole?g.hits[0].snippet:g.line)+'</p>');
        g.hits.forEach(function(e){
          h.push('<p class="privacy"><b>'+esc(e.family)+'</b>（证据强度'
            +('强中弱'.charAt(3-e.strength))+'）：'+esc(e.basis)+'</p>');
        });
        h.push('</div>');
      });
      h.push('</div>');
    }

    // 最缺三个
    h.push('<h2 class="h2b">你最缺的三个动作<em>按“族内原子数 × 缺的程度”排</em></h2>');
    var miss=r.missing.slice(0,3);
    if(!miss.length){
      h.push('<p class="lead">可判定的族都有证据了。下一步不是再找族，而是看密度与顺序。</p>');
    } else {
      miss.forEach(function(m,i){
        var fam=m[3], n=m[1], s=m[2];
        var rep=D.reps[fam]||{};
        h.push('<div class="gap"><h3>'+(i+1)+'. '+esc(fam)+'<span>'+n+' 个原子 · '
          +((D.familyEngines[fam]||[]).length)+' 家引擎用到 · '+(s?'仅弱证据':'未检出')+'</span></h3>');
        if(rep.one) h.push('<p><b>这一族要什么：</b>'+esc(rep.one)+'</p>');
        if(rep.practice) h.push('<p class="ex">练：'+esc(rep.practice)+'</p>');
        if(rep.id) h.push('<p><a href="../../atoms/'+esc(rep.id)+'.html">看 '+esc(rep.name||rep.id)
          +' 的原文示范与自查 →</a></p>');
        h.push('</div>');
      });
    }

    // 离谁最近
    var rank=Core.engineAffinity(text,D);
    if(rank.length){
      var anyTied=rank.slice(0,3).some(function(e){return e.tied});
      h.push('<h2 class="h2b">你离谁最近<em>17 家口径各量一遍，余量越低越合胃口</em></h2><div class="rank">');
      rank.slice(0,3).forEach(function(e,i){
        h.push('<div><span class="no">'+(anyTied?'=':(i+1))+'</span><span class="lb">'+esc(e.label)
          +'<span style="color:var(--ink2);font:11.5px var(--mono);margin-left:8px">'+esc(e.key)+'</span></span>'
          +'<span class="sc">余量 '+e.margin.toFixed(1)+'</span></div>');
      });
      h.push('</div>');
      if(anyTied){
        h.push('<p class="privacy" style="color:var(--zhu)">这三家余量相同，分不出高下——'
          +'余量只由六类罚分和三类加分算出，区分度有限。</p>');
      }
      h.push('<p class="privacy">余量＝按这家的权重算出的罚分减加分。它量的是<b>装置</b>'
        +'（口语、具体数字、对话引号、句长、排比）对不对胃口，<b>不是</b>“你像谁”'
        +'——风格相似度得靠人读。</p>');
    }

    h.push('<div class="note"><p><b>这不是评分。</b>它只数表层证据——首句长短、数字、引号、'
      +'转折词、排比同构、末句形态。判不出反讽、留白、言外之意，也判不出好坏，'
      +'只判“有没有这个动作”。每一条都能在 <a href="https://github.com/Greatbeing/writing-engines/blob/master/tools/diagnose.py">diagnose.py</a> '
      +'里逐行核对，也欢迎逐条反驳。</p></div>');
    return h.join('');
  }
  function extraKey(r){
    var ks=Object.keys(r.scores).filter(function(k){return k!=='generic'});
    return ks[0];
  }
})();
"""


def render_page():
    sys.path.insert(0, str(HERE))
    import build_articles as ba
    from build_articles import page

    consts, data = build_data()
    payload = {"data": data, "consts": consts}
    js_data = "window.MIRROR_DATA=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n"
    js_const = "window.MIRROR_CONST=" + json.dumps(consts, ensure_ascii=False, separators=(",", ":")) + ";\n"
    core = (HERE / "mirror-core.js").read_text(encoding="utf-8")

    body = f"""<main class="mir"><div class="sub">采风 · 风格体检</div>
<h1>照见你的文风</h1>
<p class="lead">贴一段你写的散文或随笔，三百字以上。它会数出你已经在做的动作、最缺的三个，以及你踩了多少机器的腔调。</p>
<hr class="rule">
<div class="inbox">
<textarea id="ta" placeholder="把一段你写的文字贴在这里……"></textarea>
<div class="row"><span class="cnt" id="cnt"><b>0</b> 字</span>
<span class="engine" style="margin:0">再按一份引擎口径：<select id="eng"><option value="generic">只按通用口径</option></select></span>
<button id="go" disabled>开始照见</button></div>
<span class="hint" id="hint"></span>
</div>
<p class="privacy">全部在你自己的浏览器里算：<b>不上传正文、不联网、不建账号</b>，关掉页面就什么都不剩。</p>
<div id="out"></div>
<style>{CSS}</style></main>
<script>{js_data}{js_const}{core}
{JS}</script>"""

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "index.html").write_text(
        page("风格体检 · 照见你的文风", body, "../../",
             desc="贴一段三百字以上的中文散文或随笔，30 秒看到你的文风指纹：已经在做哪些动作、最缺的三个、词表型机器腔特征分、最顺哪几家口径。全程在浏览器里算，不上传正文。"),
        encoding="utf-8")
    print(f"built docs/eval/mirror/index.html（{len(consts)} 组常量，{len(data['profiles'])} 份口径，"
          f"{len(data['reps'])} 个族有代表原子）")


def write_redirect():
    """旧地址 docs/mirror/ → docs/eval/mirror/ 的跳转页。

    体检从独立导航位挪到评测线下后，老书签和已收录的搜索结果不该 404。
    noindex + meta refresh，与 build_articles 的文章跳转页同一做法。
    """
    old = ROOT / "docs" / "mirror"
    old.mkdir(parents=True, exist_ok=True)
    stub = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<title>跳转 · 采风</title>'
        '<meta http-equiv="refresh" content="0; url=../eval/mirror/">'
        '<meta name="robots" content="noindex">'
        '<style>body{background:#F5F1E8;color:#1A1A1A;'
        'font:16px/1.9 -apple-system,"PingFang SC",sans-serif;'
        'display:grid;place-items:center;height:100vh;margin:0}'
        'a{color:#B23A2B}</style></head><body>'
        '<p>风格体检已挪到评测线下：<a href="../eval/mirror/">继续 →</a></p>'
        '<script>location.replace("../eval/mirror/")</script></body></html>'
    )
    (old / "index.html").write_text(stub, encoding="utf-8")
    print("built docs/mirror/index.html（跳转 → eval/mirror/）")


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    if "--consts" in argv:
        c = extract_consts()
        CONSTS_PATH.write_text(json.dumps(c, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {CONSTS_PATH.relative_to(ROOT)}")
        return 0
    render_page()
    write_redirect()
    return 0


if __name__ == "__main__":
    sys.exit(main())
