/* 采风 · 风格体检核心
 * ==================
 * tools/diagnose.py 的逐条 JS 移植（浏览器端跑，不联网、不上传）。
 *
 * 与 Python 版的对应关系写在每条规则上方。词表与正则**不手抄**：
 * tools/build_mirror.py 用 ast 从 ai-flavor-checker.py / diagnose.py 里抽出来，
 * 构建时注入；这里只留规则逻辑。所以 Python 改了词表，这里跟着变，不会漂。
 *
 * 纯函数，不碰 DOM。tools/test_mirror_parity.py 用同一批稿子比对两边输出。
 */
(function (root) {
  'use strict';

  // ---------------------------------------------------------------- 常量
  // 由 build_mirror.py 注入；缺省时用内联副本，方便 node 直接 require 测试。
  var C = root.MIRROR_CONST || {
    EMOTION_WORDS: [], SELF_MOCK: [], SUMMARY_TAIL: [], ABSTRACT_WORDS: [],
    CONCRETE_PLACES: [], PRACTICE: {},
    RE_STRONG_NUM: null, RE_MEASURE: null, RE_DIGIT: null, RE_QUOTE: null,
    HARD_OFFICIAL: [], SOFT_OFFICIAL: [], ABSTRACT: [], COLLOQUIAL: [],
    RE_HARD_PATTERN: null, RE_FORMULA: null, RE_DIGITS: null, RE_YIZHE_DEMON: null
  };

  var R = {
    strongNum: function () { return new RegExp(C.RE_STRONG_NUM, 'g'); },
    measure: function () { return new RegExp(C.RE_MEASURE, 'g'); },
    digit: function () { return new RegExp(C.RE_DIGIT, 'g'); },
    quote: function () { return new RegExp(C.RE_QUOTE, 'g'); },
    hardPat: function () { return new RegExp(C.RE_HARD_PATTERN, 'g'); },
    formula: function () { return new RegExp(C.RE_FORMULA, 'g'); },
    digits: function () { return new RegExp(C.RE_DIGITS, 'g'); },
    yizhe: function () { return new RegExp(C.RE_YIZHE_DEMON, 'g'); }
  };

  function findAll(re, s) {
    var out = [], m;
    re.lastIndex = 0;
    while ((m = re.exec(s)) !== null) {
      out.push(m);
      if (m[0] === '') { re.lastIndex++; }
    }
    return out;
  }
  function countAll(re, s) { return findAll(re, s).length; }
  function findStr(re, s) { var m = re.exec(s); return m; }

  function esc(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

  // ---------------------------------------------------------------- 文本准备
  // 对应 diagnose.prepare()
  function prepare(text) {
    var body = text.replace(/<!--[\s\S]*?-->/g, '');
    body = body.replace(/```[\s\S]*?```/g, '');
    var lines = [], src = body.split(/\r\n|\r|\n/);
    for (var i = 0; i < src.length; i++) {
      var s = src[i].trim();
      if (!s) { lines.push(''); continue; }
      if (s.charAt(0) === '#' || /^[-*_]{3,}$/.test(s)) continue;
      if ((s.match(/\|/g) || []).length >= 2) continue;
      var wasQuote = s.charAt(0) === '>';
      s = s.replace(/^>\s*/, '');
      if (wasQuote && (/^(试写稿|题目|时长|场景|原子链|说明|注|引擎产出示例)[：:。，、｜|]/.test(s) || s.indexOf('｜') >= 0)) continue;
      if (/^\*+/.test(s) && /(引擎产出示例|试写稿|虚构|待核|原子链)/.test(s)) continue;
      s = s.replace(/^[-*+]\s+/, '');
      s = s.replace(/^\d+[.、]\s*/, '');
      lines.push(s);
    }
    body = lines.join('\n');
    body = body.replace(/!\[[^\]]*\]\([^)]*\)/g, '');
    body = body.replace(/\[([^\]]*)\]\([^)]*\)/g, '$1');
    body = body.replace(/[*_`]{1,3}/g, '');
    var paras = body.split(/\n\s*\n/).map(function (p) { return p.trim(); })
      .filter(function (p) { return p.length > 0; });
    return { body: body, paras: paras };
  }

  // 对应 checker.strip_punct()
  function stripPunct(s) {
    return s.replace(/[。！？!?…；;」』”’"' ]+$/, '').trim();
  }

  // 对应 checker.split_sentences()，不用 lookbehind（老 Safari 不支持）
  function splitSentences(text) {
    var out = [], buf = '';
    for (var i = 0; i < text.length; i++) {
      var ch = text.charAt(i);
      buf += ch;
      if (ch === '。' || ch === '！' || ch === '？' || ch === '!' || ch === '?') {
        out.push(buf); buf = '';
      }
    }
    if (buf) out.push(buf);
    return out.map(function (s) { return s.trim(); })
      .filter(function (s) { return stripPunct(s).length > 0; });
  }

  function splitParas(paras) {
    var out = [];
    for (var i = 0; i < paras.length; i++) {
      out = out.concat(splitSentences(paras[i]));
    }
    return out;
  }

  // 对应 checker.max_parallel_run()
  function commonPrefix(a, b) {
    var n = 0, L = Math.min(a.length, b.length);
    for (var i = 0; i < L; i++) { if (a.charAt(i) !== b.charAt(i)) break; n++; }
    return n;
  }
  function commonSuffix(a, b) {
    var n = 0, L = Math.min(a.length, b.length);
    for (var i = 1; i <= L; i++) {
      if (a.charAt(a.length - i) !== b.charAt(b.length - i)) break;
      n++;
    }
    return n;
  }
  function maxParallelRun(sentences) {
    var best = 1, run = 1;
    var prev = sentences.length ? stripPunct(sentences[0]) : '';
    for (var i = 1; i < sentences.length; i++) {
      var cur = stripPunct(sentences[i]);
      if (!prev || !cur) { run = 1; prev = cur; continue; }
      var mx = Math.max(prev.length, cur.length);
      var closeLen = Math.abs(prev.length - cur.length) <= Math.max(2, 0.25 * mx);
      var shared = commonPrefix(prev, cur) >= 2 || commonSuffix(prev, cur) >= 2;
      if (shared && closeLen) { run++; if (run > best) best = run; }
      else { run = 1; }
      prev = cur;
    }
    return best;
  }

  // 对应 diagnose.snippet()
  function snippet(s, n) {
    n = n || 26;
    s = String(s).replace(/\s+/g, '').trim();
    if (s.length <= n) return s;
    var head = s.slice(0, n), cut = -1;
    '。！？；，、'.split('').forEach(function (p) {
      var k = head.lastIndexOf(p);
      if (k > cut) cut = k;
    });
    if (cut >= Math.floor(n / 2)) return head.slice(0, cut + 1) + '…';
    return head + '…';
  }

  function ratio(n, chars) { return n * 1000.0 / Math.max(chars, 400); }

  function uniq(arr) {
    var seen = {}, out = [];
    arr.forEach(function (x) { if (!seen[x]) { seen[x] = 1; out.push(x); } });
    return out;
  }
  function sortedUniq(arr) { return uniq(arr).sort(); }

  // ---------------------------------------------------------------- 规则
  // 每条返回 [强度 0-3, 证据数组, 依据一句话]

  function detectSmallStart(ctx) {
    var first = ctx.firstSent;
    if (!first) return [0, [], '首句为空'];
    var n = first.replace(/\s+/g, '').length, anchors = [];
    var m = findStr(R.measure(), first);
    if (m) anchors.push('数量词“' + m[0] + '”');
    for (var i = 0; i < C.CONCRETE_PLACES.length; i++) {
      if (first.indexOf(C.CONCRETE_PLACES[i]) >= 0) {
        anchors.push('场景词“' + C.CONCRETE_PLACES[i] + '”'); break;
      }
    }
    var q = findStr(R.quote(), first);
    if (q) anchors.push('引号里的具体物“' + (q[1] || q[2]) + '”');
    var hasAbs = C.ABSTRACT_WORDS.some(function (w) { return first.indexOf(w) >= 0; });
    var hasPlace = C.CONCRETE_PLACES.some(function (w) { return first.indexOf(w) >= 0; });
    if (hasAbs && !hasPlace) return [0, [snippet(first)], '首句是抽象判断，没有可指认的小处'];
    if (!anchors.length) return [0, [snippet(first)], '首句没有可指认的实物、数量或场景'];
    if (n > 40) return [1, [snippet(first)].concat(anchors), '首句有实物，但太长，起笔被铺陈冲淡'];
    var score = n <= 20 ? 3 : 2;
    return [score, [snippet(first)].concat(anchors), '族定义＝从极小、具体的东西切入；首句短且含实物/场景即表层证据'];
  }

  function detectSelfMock(ctx) {
    var hits = [];
    C.SELF_MOCK.forEach(function (w) {
      var re = new RegExp('(?:我|咱)[^。！？]{0,16}' + esc(w) + '|' + esc(w) + '[^。！？]{0,16}(?:我|咱)');
      if (re.test(ctx.flat)) hits.push(w);
    });
    if (!hits.length) return [0, [], '没有第一人称把自己放低的词（贬己词须与“我”同句）'];
    var sents = ctx.sents.filter(function (s) {
      return hits.some(function (w) { return s.indexOf(w) >= 0; }) &&
        (s.indexOf('我') >= 0 || s.indexOf('咱') >= 0);
    });
    var score = Math.min(3, hits.length);
    return [score, sents.slice(0, 2).map(function (s) { return snippet(s); }),
      '族定义＝写笨写怂、承认自己在被批评的人群里；表层证据＝第一人称＋贬己词同句'];
  }

  function detectOpenEnd(ctx) {
    var last = ctx.lastSent;
    if (!last) return [0, [], '末句为空'];
    var n = last.replace(/\s+/g, '').length;
    var bad = C.SUMMARY_TAIL.filter(function (w) { return last.indexOf(w) >= 0; });
    if (bad.length || n > 30) {
      return [0, [snippet(last)], bad.length ? '末句含总结/升华词' : '末句过长，像在交代结论'];
    }
    var hasQ = /[？?]$/.test(last.replace(/\s+$/, ''));
    var hasAction = /(走|坐|站|看|放|收|关|开|递|拿|点|笑|睡|吃|喝|数|抬|低|转|推|拉|按|停|回|去|来|说|问|答|响|亮|落|飘|到|进|出|起|上|下)/.test(last);
    if (!(hasQ || hasAction)) return [1, [snippet(last)], '末句短，但没有动作、画面或问句'];
    return [n <= 25 ? 3 : 2, [snippet(last)], '族定义＝结尾不升华、停在动作/画面/问句上；末句短且无总结词即表层证据'];
  }

  function detectAphorism(ctx) {
    var cands = [];
    ctx.sents.forEach(function (s) {
      var t = s.trim();
      if (t.replace(/\s+/g, '').length > 34) return;
      if (/(不是|并非|而是|就是|才是|无非|不过是|说到底)/.test(t)) cands.push(t);
    });
    if (!cands.length) return [0, [], '没有 ≤20 字、可独立成立的判断句'];
    return [cands.length >= 2 ? 3 : 2,
      cands.slice(0, 3).map(function (c) { return snippet(c); }),
      '族定义＝压成可单独转发的断语；表层证据＝短判断句（不是/就是/才是/说到底）'];
  }

  function detectParallel(ctx) {
    var run = maxParallelRun(ctx.sents);
    var hasThree = /(一是.{0,30}二是.{0,30}三是|第一[，,].{0,40}第二[，,].{0,40}第三|从.{1,10}到.{1,10}[，,].{0,8}从.{1,10}到)/.test(ctx.flat);
    if (run >= 3) return [3, ['最长同构连续句 ' + run + ' 句'], '族定义＝同构三项连用；表层证据＝连续同构句（checker 的 parallel_run）'];
    if (hasThree) return [2, ['出现“一是/第一/从…到…”三项枚举'], '三项枚举是同构排比的弱证据，结构未必完全镜像'];
    return [0, [], '既无连续同构句，也无三项枚举'];
  }

  function detectClassify(ctx) {
    var re = /(第一[，,、]|第二[，,、]|第三[，,、]|其一[，,、]|其二[，,、]|一是|二是|三种|两类|分成.{0,6}种|按.{0,8}分)/g;
    var markers = findAll(re, ctx.flat).map(function (m) { return m[0]; });
    if (!markers.length) return [0, [], '没有互斥枚举的标记'];
    var distinct = uniq(markers.map(function (m) { return m.replace(/[，,、]/g, ''); })).length;
    var score = (distinct >= 3 || /(三种|两类|分成.{0,6}种)/.test(ctx.flat)) ? 3 : 2;
    return [score, ['枚举标记：' + sortedUniq(markers).slice(0, 4).join('、')],
      '族定义＝按一个标准拆成互斥条目；表层证据＝第一/第二/一是/二是/三种'];
  }

  function detectTurn(ctx) {
    var re = /(原来|没想到|谁知|偏偏|结果|反而|竟然|不料|岂料)[^。！？]{0,30}(不|没|却|倒|反而|竟然|原来|只)/g;
    var pairs = findAll(re, ctx.flat);
    if (!pairs.length) return [0, [], '没有“原来/没想到/反而”这类显式翻面词'];
    var ev = pairs.slice(0, 3).map(function (m) { return m[1] + '…' + m[2]; });
    return [pairs.length >= 2 ? 3 : 2, ev,
      '族定义＝预期翻面；表层证据＝原来/没想到/反而 + 30 字内的否定或转折'];
  }

  function detectReframe(ctx) {
    var pats = [
      '按[^。！？]{0,10}算', '要是按', '放到[^。！？]{0,12}(?:看|里|中)',
      '从[^。！？]{1,10}(?:角度|层面|尺度|看)', '换个(?:说法|问法|算法)',
      '与其[^。！？]{0,20}不如', '一辈子', '十年', '历史上',
      '(?:这么|那么)[大小]', '很小很小', '整座', '整个城市', '几百户'
    ];
    var hits = [];
    pats.forEach(function (p) { hits = hits.concat(findAll(new RegExp(p, 'g'), ctx.flat).map(function (m) { return m[0]; })); });
    if (!hits.length) return [0, [], '没有换尺度/换层级的标记'];
    return [uniq(hits).length >= 2 ? 3 : 2,
      ['尺度词：' + sortedUniq(hits).slice(0, 4).join('、')],
      '族定义＝换一个尺度或层级重看；表层证据＝按…算/放到…里/与其…不如/这么大…那么小'];
  }

  function detectPastNow(ctx) {
    var past = findAll(/(古人|古书|旧书|从前|以前|当年|那时|清朝|小时候|过去|多年前|老辈)/g, ctx.flat).map(function (m) { return m[0]; });
    var now = findAll(/(如今|现在|今天|这几年|眼下|当下|现在的人)/g, ctx.flat).map(function (m) { return m[0]; });
    if (!past.length || !now.length) return [0, [], '过去词与现在词没有同时出现'];
    return [(past.length + now.length) >= 3 ? 3 : 2,
      ['过去：' + sortedUniq(past).slice(0, 3).join('、'), '现在：' + sortedUniq(now).slice(0, 3).join('、')],
      '族定义＝拿旧事照今天；表层证据＝过去词与现在词同篇共现'];
  }

  function detectConcede(ctx) {
    var quote = findAll(/(有人说|有人会问|你可能|你也许|诚然|固然|退一步|这话.{0,8}(?:不错|有道理|真的|对)|一半道理|不是没有道理)/g, ctx.flat).map(function (m) { return m[0]; });
    var rebut = findAll(/(但|可|不过|然而)/g, ctx.flat);
    if (!quote.length) return [0, [], '没有替对方说话的引述或让步'];
    return [(quote.length && rebut.length) ? 3 : 2,
      ['让步：' + sortedUniq(quote).slice(0, 3).join('、')],
      '族定义＝先替对方说全再回答；表层证据＝有人说/这话有道理 + 转折'];
  }

  function detectData(ctx) {
    var generic = findAll(R.measure(), ctx.flat).map(function (m) { return m[0]; });
    var strong = findAll(R.strongNum(), ctx.flat).map(function (m) { return m[0]; });
    var arabic = findAll(R.digit(), ctx.flat).map(function (m) { return m[0]; });
    var n = generic.length;
    if (n === 0 && !arabic.length) return [0, [], '没有数字或数量词'];
    var d = ratio(n, ctx.chars);
    var argue = findAll(/(涨|降|够买|一算|算下来|平均|百分之|倍|账|值多少|还剩|占一截|占一大截|够不够|每分钟|每小时|一年)/g, ctx.flat).map(function (m) { return m[0]; });
    var hard = strong.length + arabic.length;
    var score;
    if (argue.length && hard >= 2) score = 3;
    else if (argue.length || hard >= 4) score = 2;
    else score = 1;
    var ev = ['数字/数量 ' + n + ' 处（约 ' + pyF1(d) + '/千字），可当论据的 ' + hard + ' 处',
      argue.length ? ('比较/账目信号：' + sortedUniq(argue).slice(0, 4).join('、')) : '没有比较/账目信号'];
    return [score, ev, '族定义＝用具体数字替代形容词；表层证据＝货币/度量/时间类数字 + 比较或账目信号'];
  }

  function detectDeadpan(ctx) {
    var chain = findAll(/(假如|如果[^。！？]{0,18}那么|按照这个道理|再往下推|推到最后|不妨设想|试想)/g, ctx.flat).map(function (m) { return m[0]; });
    if (chain.length) {
      return [chain.length >= 3 ? 3 : 2, ['推演词：' + sortedUniq(chain).slice(0, 4).join('、')],
        '族定义＝用认真语气把事推到荒唐处；表层证据＝假如/按照这个道理/推到最后'];
    }
    var irony = findAll(/(这真是一种|好一个|真是一种了不起)/g, ctx.flat).map(function (m) { return m[0]; });
    if (irony.length) {
      return [2, ['正话反说标记：' + sortedUniq(irony).slice(0, 3).join('、')],
        '正话反说变体：用夸奖的语气写批评；表层证据＝“这真是一种…”后接正面大词'];
    }
    return [0, [], '既无“假如…那么”推演链，也无正话反说的标记'];
  }

  function detectMetaphor(ctx) {
    var hits = findAll(/(好像|好比|似的|如同|仿佛|犹如|像)/g, ctx.flat);
    if (!hits.length) return [0, [], '没有喻词'];
    var n = hits.length, score = 1;
    if (n >= 5) score = 3; else if (n >= 3) score = 2;
    return [score, ['喻词 ' + n + ' 处'], '族定义＝用另一领域的具体物照亮；表层证据＝像/好像/好比/似的'];
  }

  function detectCold(ctx) {
    var emo = C.EMOTION_WORDS.filter(function (w) { return ctx.flat.indexOf(w) >= 0; });
    var nums = countAll(R.digit(), ctx.flat) + countAll(R.measure(), ctx.flat);
    var avg = ctx.avgLen;
    if (emo.length || avg > 30) {
      return [emo.length <= 2 ? 1 : 0,
        ['情绪/评价词：' + (emo.slice(0, 4).join('、') || '无') + '；均句长 ' + pyF1(avg)],
        '族定义＝只写名词动词数字，不加形容词与评价；情绪词多或句子过长即反证'];
    }
    if (nums >= 2 && avg <= 24) {
      return [3, ['情绪词 0；数字/数量 ' + nums + ' 处；均句长 ' + pyF1(avg)],
        '族定义＝白描；表层证据＝零情绪词、有具体数字、均句长 ≤24'];
    }
    if (avg <= 28) {
      return [2, ['情绪词 0；均句长 ' + pyF1(avg)], '白描的弱证据：没有评价词，但句子偏长或具体物证不足'];
    }
    return [0, ['情绪词 0，但均句长 ' + pyF1(avg)], '没有评价词，但句子太长，不像白描的短句节奏'];
  }

  function detectNaming(ctx) {
    var named = findAll(/(?:叫|管.{0,6}叫|所谓|人称)“([^”]{2,10})”/g, ctx.flat).map(function (m) { return m[1]; });
    if (!named.length) {
      var quoted = findAll(R.quote(), ctx.flat).map(function (m) { return m[1] || m[2]; });
      var rep = quoted.filter(function (q) { return countSub(ctx.flat, '“' + q + '”') >= 2; });
      if (rep.length) {
        return [2, ['反复使用的引号词“' + rep[0] + '”'],
          '反复出现的引号词是“命名”的弱证据：名字被当成术语用了'];
      }
      return [0, [], '没有起名动作，也没有被反复使用的引号术语'];
    }
    return [3, named.slice(0, 3).map(function (n) { return '命名“' + n + '”'; }),
      '族定义＝给一种人/心态起名；表层证据＝叫“X”/所谓“X”'];
  }

  function countSub(hay, needle) {
    if (!needle) return 0;
    var n = 0, i = 0;
    while ((i = hay.indexOf(needle, i)) !== -1) { n++; i += needle.length; }
    return n;
  }

  function detectPortrait(ctx) {
    var generic = findAll(/(这种人|有一种人|这类人|他们|她们|有的人)/g, ctx.flat);
    var habit = findAll(/(总是|从不|每次都|每天|天天|每逢|向来|老是|一.{1,6}就)/g, ctx.flat);
    var detail = findAll(/(岁|半只|穿着|戴着|个子|脸色|嗓子|头发|袖|鞋|手|脚|眼)/g, ctx.flat);
    if (generic.length && habit.length >= 2) {
      return [3, ['类指 ' + generic.length + ' 处，习惯副词 ' + habit.length + ' 处'],
        '族定义＝几笔立住“这样的人”；表层证据＝类指 + 习惯副词'];
    }
    if (generic.length && habit.length) {
      return [2, ['类指，习惯副词 ' + habit.length + ' 处'], '有类指但习惯动作少，画像还没立住'];
    }
    if (/[他她]/.test(ctx.flat) && detail.length >= 2 && habit.length) {
      return [2, ['人物细节 ' + detail.length + ' 处，习惯副词 ' + habit.length + ' 处'],
        '单个人物画像：他/她 + 外貌细节 + 习惯动作（“六十来岁，左耳缺了半只”）'];
    }
    if (generic.length) return [1, ['只有类指'], '只有类指，没有可指认的动作习惯'];
    return [0, [], '没有“这种人/他们”式的类指，也没有他/她的外貌与习惯细节'];
  }

  function detectCall(ctx) {
    var tail = ctx.sents.length >= 2 ? ctx.sents.slice(-2).join('') : ctx.lastSent;
    var we = /(我们|大家|你我|每个人|愿意|没空|读者)/.test(tail);
    var modal = /(应该|要|不妨|请|让|试一试|一起|别|不要|可以|能|会)/.test(tail);
    if (we && modal) return [3, [snippet(tail)], '族定义＝结尾回到“我们”与可做的行动；表层证据＝末两句同时有“我们/大家”和建议词'];
    if (we || modal) return [1, [snippet(tail)], '结尾有“我们”或建议词之一，但没同时指向行动'];
    return [0, [], '结尾没有回到“我们”与行动'];
  }

  function detectRing(ctx) {
    if (ctx.chars < 120 || ctx.paras.length < 2) return [0, [], '篇幅太短或段落太少，谈不上回环'];
    var w = Math.max(60, Math.floor(ctx.chars * 0.2));
    var head = ctx.flat.slice(0, w);
    var tail = ctx.flat.slice(-w);
    var terms = findAll(R.quote(), ctx.flat).map(function (m) { return m[1] || m[2]; });
    var shared = uniq(terms).filter(function (t) {
      return t.length >= 2 && head.indexOf(t) >= 0 && tail.indexOf(t) >= 0;
    });
    if (shared.length) {
      return [3, ['首尾同现的术语“' + shared[0] + '”'],
        '族定义＝前文元素后文再响；表层证据＝同一引号术语在首尾两段都出现'];
    }
    var plain = ctx.flat.replace(/[，。！？、；：“”「」（）\s]/g, '');
    // 用 Map 而不是对象：对象会把“2025”这种纯数字键提到最前，破坏出现顺序
    var grams = new Map();
    for (var i = 0; i + 4 <= plain.length; i++) {
      var g = plain.substr(i, 4);
      grams.set(g, (grams.get(g) || 0) + 1);
    }
    var phrases = [];
    grams.forEach(function (n, g) {
      if (n >= 2 && head.indexOf(g) >= 0 && tail.indexOf(g) >= 0) phrases.push(g);
    });
    if (phrases.length) {
      return [2, ['首尾同现的短语“' + phrases[0] + '”'], '同一四字短语在首尾两段都出现，是回环的弱证据'];
    }
    return [0, [], '首尾没有共享的术语或短语'];
  }

  // 与 diagnose.RULES 同序
  var RULES = [
    ['小处起笔', detectSmallStart],
    ['自嘲', detectSelfMock],
    ['不收的收尾', detectOpenEnd],
    ['金句断语', detectAphorism],
    ['排比/三段', detectParallel],
    ['分类拆解', detectClassify],
    ['反转揭底', detectTurn],
    ['换层级', detectReframe],
    ['古今对照', detectPastNow],
    ['预设驳论', detectConcede],
    ['数据压舱', detectData],
    ['正经夸张', detectDeadpan],
    ['比喻', detectMetaphor],
    ['冷笔白描', detectCold],
    ['命名', detectNaming],
    ['典型画像', detectPortrait],
    ['号召落点', detectCall],
    ['回环呼应', detectRing]
  ];

  // ---------------------------------------------------------------- 上下文
  // 对应 diagnose.build_context()
  function buildContext(text) {
    var pr = prepare(text);
    var body = pr.body, paras = pr.paras;
    var sents = splitParas(paras);
    var flat = body.replace(/\s+/g, '');
    var chars = flat.length;
    var firstSent = '', lastSent = '';
    if (paras.length) {
      var fp = splitSentences(paras[0]);
      firstSent = fp.length ? fp[0] : (sents.length ? sents[0] : '');
      var lp = splitSentences(paras[paras.length - 1]);
      lastSent = lp.length ? lp[lp.length - 1] : (sents.length ? sents[sents.length - 1] : '');
    } else {
      firstSent = sents.length ? sents[0] : '';
      lastSent = sents.length ? sents[sents.length - 1] : '';
    }
    return {
      body: body, paras: paras, sents: sents, flat: flat, chars: chars,
      avgLen: chars / Math.max(1, sents.length),
      firstSent: firstSent, lastSent: lastSent
    };
  }

  // ---------------------------------------------------------------- checker 口径
  // 对应 ai-flavor-checker.measure()
  function clean(text) {
    var t = text.replace(/```[\s\S]*?```/g, '');
    t = t.replace(/!\[[^\]]*\]\([^)]*\)/g, '');
    t = t.replace(/\[([^\]]*)\]\([^)]*\)/g, '$1');
    t = t.replace(/^[#>\-*\s]+/gm, '');
    return t;
  }
  function countList(text, words) {
    var found = {};
    words.forEach(function (w) {
      var n = countSub(text, w);
      if (n) found[w] = n;
    });
    return found;
  }
  function sumVals(d) {
    var n = 0; Object.keys(d).forEach(function (k) { n += d[k]; }); return n;
  }
  function measure(text) {
    var body = clean(text);
    var flat = body.replace(/\s+/g, '');
    var chars = flat.length;
    var sents = splitSentences(body);
    var nSent = sents.length || 1;

    var hard = countList(flat, C.HARD_OFFICIAL);
    var hardN = sumVals(hard) + countAll(R.hardPat(), flat);
    var soft = countList(flat, C.SOFT_OFFICIAL);
    if (soft['这一'] !== undefined) {
      soft['这一'] = Math.max(0, soft['这一'] - countAll(R.yizhe(), flat));
    }
    var absN = sumVals(countList(flat, C.ABSTRACT));
    var colN = sumVals(countList(flat, C.COLLOQUIAL));
    var digitN = countAll(R.digits(), flat);
    var quoteN = countSub(flat, '「') + countSub(flat, '“');
    var formulaN = countAll(R.formula(), flat);
    var longN = sents.filter(function (s) { return stripPunct(s).length > 60; }).length;
    var parRun = maxParallelRun(sents);

    return {
      chars: chars, sentences: nSent, hard_n: hardN, soft_n: sumVals(soft),
      abs_n: absN, col_n: colN, digit_n: digitN, quote_n: quoteN,
      formula_n: formulaN, long_ratio: nSent ? longN / nSent : 0.0,
      parallel_run: parRun,
      hits: { hard: hard, soft: soft, abs: countList(flat, C.ABSTRACT), col: countList(flat, C.COLLOQUIAL) }
    };
  }

  var CAPS = { hard: 25, soft: 20, abstract: 15, long: 15, parallel: 10, formula: 10 };
  var REWARD_CAPS = { colloquial: 15, concrete: 10, dialogue: 10 };

  function rawScores(m) {
    var d = function (n) { return ratio(n, m.chars); };
    var par = m.parallel_run, parScore = 0.0;
    if (par >= 3) parScore = Math.min(CAPS.parallel, 6 + (par - 3) * 2);
    return {
      hard: Math.min(CAPS.hard, d(m.hard_n) * 8),
      soft: Math.min(CAPS.soft, d(m.soft_n) * 3),
      abstract: Math.min(CAPS.abstract, d(m.abs_n) * 2.5),
      long: Math.min(CAPS.long, m.long_ratio * 50),
      parallel: parScore,
      formula: Math.min(CAPS.formula, d(m.formula_n) * 3),
      colloquial: Math.min(REWARD_CAPS.colloquial, d(m.col_n) * 2),
      concrete: Math.min(REWARD_CAPS.concrete, d(m.digit_n) * 1.5),
      dialogue: Math.min(REWARD_CAPS.dialogue, d(m.quote_n) * 1.2)
    };
  }

  // Python 的 round(x, 1) 是“.5 取偶”，JS 的 Math.round 是四舍五入：
  // 22.25 在 Python 里是 22.2、在 JS 里是 22.3。这里照 Python 来，否则
  // 网页和命令行会报出不同的均句长。所有 0–100 的正数，不用管负数。
  function round1(x) {
    // 与 Python 的 round(x, 1) / f"{x:.1f}" 完全一致：对 double 的精确二进制值
    // 四舍五入到 1 位小数，恰好中点时舍到偶数（banker's rounding）。
    //
    // 不能用 x * 10：浮点乘法会把“略大于/略小于中点”的信息舍掉。
    // 例如 12.65 的真实值是 12.6500000000000003…（略大于中点，Python 进位到 12.7），
    // 但 12.65 * 10 === 126.5 精确成立，会被误判成“恰好中点”而舍到 12.6。
    // 0.15、9.95 同理（真实值略小于中点，Python 舍去，*10 后却误判为中点进位）。
    //
    // toFixed(20) 返回 double 的精确十进制展开，据此判断“是否恰好中点、在哪一侧”。
    var s = x.toFixed(20);
    var neg = s.charAt(0) === '-';
    if (neg) s = s.slice(1);
    var dot = s.indexOf('.');
    var intPart = s.slice(0, dot);
    var frac = s.slice(dot + 1);            // toFixed(20) 恒为 20 位
    var keep = frac.charCodeAt(0) - 48;     // 保留位（第 1 位小数）
    var drop = frac.charCodeAt(1) - 48;     // 第 1 个被舍位
    var tie = drop === 5;
    for (var i = 2; tie && i < frac.length; i++) {
      if (frac.charCodeAt(i) !== 48) tie = false;   // 后面还有非零 → 不是恰好中点
    }
    var up;
    if (drop > 5) up = true;
    else if (drop < 5) up = false;
    else up = tie ? (keep % 2 === 1) : true;        // 中点→舍偶；略大于中点→进位
    var keepStr;
    if (up) {
      var k = keep + 1;
      if (k === 10) { keepStr = '0'; intPart = String(parseInt(intPart, 10) + 1); }
      else keepStr = String(k);
    } else {
      keepStr = String(keep);
    }
    var val = parseFloat(intPart + '.' + keepStr);
    return neg ? -val : val;
  }
  // 对应 Python 的 f"{x:.1f}"
  function pyF1(x) { return round1(x).toFixed(1); }

  function scoreProfile(raw, profile) {
    var pen = 0, rew = 0;
    Object.keys(CAPS).forEach(function (k) {
      var w = (profile.penalty && profile.penalty[k] !== undefined) ? profile.penalty[k] : 1.0;
      pen += raw[k] * w;
    });
    Object.keys(REWARD_CAPS).forEach(function (k) {
      var w = (profile.reward && profile.reward[k] !== undefined) ? profile.reward[k] : 1.0;
      rew += raw[k] * w;
    });
    var total = Math.max(0.0, Math.min(100.0, pen - rew));
    return { total: round1(total), passed: total < profile.pass_below };
  }

  function grade(total, profile) {
    if (total < profile.pass_below) return '低于门槛（' + profile.label + '）';
    if (total < profile.pass_below + 15) return '略高于门槛';
    if (total < profile.pass_below + 35) return '明显高于门槛';
    return '远高于门槛';
  }

  // ---------------------------------------------------------------- 对外
  // 对应 diagnose.diagnose()，data = {familyCount, familyEngines, sharedFamilies, profiles}
  function diagnose(text, data) {
    var ctx = buildContext(text);
    if (ctx.chars === 0) return null;

    var m = measure(text);
    var raw = rawScores(m);
    var scores = {};
    ['generic'].concat(data.extraEngines || []).forEach(function (key) {
      var p = data.profiles[key];
      if (!p) return;
      var r = scoreProfile(raw, p);
      scores[key] = {
        total: r.total, passed: r.passed, grade: grade(r.total, p),
        pass_below: p.pass_below, label: p.label
      };
    });

    var found = {}, all = {};
    RULES.forEach(function (pair) {
      var res = pair[1](ctx);
      all[pair[0]] = { score: res[0], evidence: res[1], basis: res[2] };
      if (res[0] > 0) {
        found[pair[0]] = { score: res[0], evidence: res[1], basis: res[2] };
      }
    });

    // 只算有规则的族。“按语”没有可判定的表层特征，若一并参与排序，
    // 它会因为永远“未检出”而常年霸占第一名——不能把没找过的东西算成缺。
    var missing = [];
    data.sharedFamilies.forEach(function (fam) {
      if (!RULES.some(function (r) { return r[0] === fam; })) return;
      var s = found[fam] ? found[fam].score : 0;
      var gap = data.familyCount[fam] * (3 - s);
      if (gap > 0) missing.push([gap, data.familyCount[fam], s, fam]);
    });
    missing.sort(function (a, b) {
      if (b[0] !== a[0]) return b[0] - a[0];
      if (b[1] !== a[1]) return b[1] - a[1];
      return a[3] < b[3] ? -1 : (a[3] > b[3] ? 1 : 0);
    });

    var detectable = data.sharedFamilies.filter(function (fam) {
      return RULES.some(function (r) { return r[0] === fam; });
    });

    return {
      chars: ctx.chars, sentences: ctx.sents.length,
      avg_len: round1(ctx.avgLen),
      scores: scores, found: found, missing: missing,
      family_total: detectable.length,
      detectable: detectable,
      undetectable: data.sharedFamilies.filter(function (fam) {
        return detectable.indexOf(fam) < 0;
      }),
      all: all, _measured: m, _raw: raw
    };
  }

  // 17 家口径各量一遍，给出“这家有多合你的胃口”。
  //
  // 试过两个更简单的口径，都不行（tools/affinity-spread.js 量过 71 篇）：
  //   · 只按罚分排：干净稿子在多家都是 0 分，并列没信息
  //   · 拿到的加分 ÷ 这家能给满的加分：只有 3 个维度、权重只分五档，
  //     92% 的稿子前三名有并列
  // 现在用“加权后的净余量”= 罚分 − 加分（各家自己的权重），
  // 6 个罚分维度全是连续量，区分度够。越低＝越合这家胃口。
  // 它量的是装置对不对胃口，不是“你像谁”——相似度得靠人读。
  // 不参与风格参照的引擎
  var EXCLUDE_ENGINES = ['gongwen-writing'];

  function engineAffinity(text, data) {
    var m = measure(text);
    if (!m.chars) return [];
    var raw = rawScores(m);
    var out = [];
    Object.keys(data.profiles).forEach(function (key) {
      if (key === 'generic') return;
      var p = data.profiles[key];
      var pen = 0, rew = 0;
      Object.keys(CAPS).forEach(function (k) {
        pen += raw[k] * ((p.penalty && p.penalty[k] !== undefined) ? p.penalty[k] : 1.0);
      });
      Object.keys(REWARD_CAPS).forEach(function (k) {
        rew += raw[k] * ((p.reward && p.reward[k] !== undefined) ? p.reward[k] : 1.0);
      });
      out.push({
        key: key, label: p.label,
        margin: pen - rew, total: scoreProfile(raw, p).total,
        pass_below: p.pass_below
      });
    });
    // 公文体不参与“你离谁最近”：它的格式特征（版头、版记、文种）不适合网页展示，
    // 拿它当风格参照会误导。只作技术资产保留在仓库里。
    out = out.filter(function (e) { return EXCLUDE_ENGINES.indexOf(e.key) < 0; });
    out.sort(function (a, b) { return a.margin - b.margin; });
    // 同分标记：并列的三家其实没有高下，页面要如实说，不能排出一个假名次
    var top = out.slice(0, 3);
    var tied = top.length > 1 && Math.abs(top[0].margin - top[top.length - 1].margin) < 0.05;
    out.forEach(function (e, i) {
      e.rank = i;
      e.tied = tied && i < 3;
    });
    return out;
  }

  // 行级证据：把 diagnose() 给出的证据片段定位回原文行。
  // 市场要的不是百分比，是“哪一段、为什么”——这里给出可核对的行号与原文。
  function lineEvidence(text, result, limit) {
    if (!result || !result.found) return [];
    var norm = String(text == null ? '' : text).replace(/\r\n?/g, '\n');
    var starts = [0], i;
    for (i = 0; i < norm.length; i++) if (norm.charAt(i) === '\n') starts.push(i + 1);
    var lines = norm.split('\n');
    function lineOf(off) {
      var lo = 0, hi = starts.length - 1;
      while (lo < hi) { var mid = (lo + hi + 1) >> 1; if (starts[mid] <= off) lo = mid; else hi = mid - 1; }
      return lo;
    }
    var seen = {}, out = [];
    Object.keys(result.found).forEach(function (fam) {
      var f = result.found[fam];
      (f.evidence || []).forEach(function (ev) {
        var core = String(ev == null ? '' : ev).replace(/^[\u2026\.\uff0e]+|[\u2026\.\uff0e]+$/g, '').trim();
        if (core.length < 2) return;
        var off = norm.indexOf(core), probe = core;
        if (off < 0) {
          // 证据可能被 snippet() 截断（中间带省略号）：退到省略号之前的前缀去定位
          var cut = core.split(/\u2026/)[0].trim();
          if (cut.length >= 4) { probe = cut; off = norm.indexOf(cut); }
        }
        if (off < 0 && core.length > 8) { probe = core.slice(0, 8); off = norm.indexOf(probe); }
        if (off < 0) {
          // 定位不到的多半是全文统计（“情绪词 0；均句长 19.0”），不是某一句。
          // 不伪造行号，标成全文级证据。
          var k2 = fam + '#whole';
          if (!seen[k2]) {
            seen[k2] = 1;
            out.push({
              family: fam, strength: f.score, basis: f.basis || '',
              line_no: 0, line: '', snippet: core, whole: true
            });
          }
          return;
        }
        var li = lineOf(off);
        var key = fam + '#' + li;
        if (seen[key]) return;
        seen[key] = 1;
        out.push({
          family: fam, strength: f.score, basis: f.basis || '',
          line_no: li + 1, line: lines[li].replace(/^\s+|\s+$/g, ''), snippet: probe
        });
      });
    });
    out.sort(function (a, b) {
      if (b.strength !== a.strength) return b.strength - a.strength;
      return a.line_no - b.line_no;
    });
    return limit ? out.slice(0, limit) : out;
  }

  var api = {
    prepare: prepare, splitSentences: splitSentences, stripPunct: stripPunct,
    maxParallelRun: maxParallelRun, snippet: snippet, buildContext: buildContext,
    measure: measure, rawScores: rawScores, scoreProfile: scoreProfile,
    grade: grade, diagnose: diagnose, engineAffinity: engineAffinity,
    EXCLUDE_ENGINES: EXCLUDE_ENGINES,
    lineEvidence: lineEvidence,
    RULES: RULES.map(function (r) { return r[0]; }), CAPS: CAPS, REWARD_CAPS: REWARD_CAPS
  };

  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.MirrorCore = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
