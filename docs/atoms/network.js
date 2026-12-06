/* 原子库 · 墨脉
 *
 * 结构即论点：
 *   外环 17 个引擎 + 按语·评点，各自带一圈原子（花瓣）；
 *   内环 19 个族，按成员方位排好序，丝线从外环的原子拉向内环的族；
 *   63 个“独有”原子没有丝线——那是各家私有的手法，一眼能看出来。
 *
 * 所以这张图讲的是：外环是各家，内环是公共手法，中间的丝线是同一套动作在不同文风里的走线。
 * 动效走“墨在纸上洇开”：引擎先落墨，原子自各家渗出，族从中心飞出成环，最后丝线缝合。
 */
(function () {
  'use strict';

  var G = window.ATOMS_GRAPH;
  var cv = document.getElementById('net');
  if (!G || !cv) return;

  var ctx = cv.getContext('2d');
  var panel = document.getElementById('netpanel');
  var legend = document.getElementById('nlegend');
  var live = document.getElementById('netlive');
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  var W = 0, H = 0, DPR = 1, CX = 0, CY = 0, RE = 260, RF = 140, ORB = 0.78;
  var theme = {}, night = false;
  var N = [], L = [], byId = {}, engineNodes = [], familyNodes = [], atomNodes = [];
  var hover = null, sel = null, sprites = {};
  var started = 0, paused = false, t0 = 0;
  var famLabels = [];
  var DROPS = [];              // 朱红走线上流动的墨滴
  var ENG_PATHS = {};          // 每个引擎的不规则墨滴轮廓（一次性生成）
  var vignette = null;         // 纸面中心压暗的渐变（每帧复用，别重复创建）
  /* 帧耗时监测：连续超预算就把流动墨滴、签名呼吸环等装饰性绘制降级。
     测的是 draw 的耗时而不是帧间隔，刷新率低的屏幕不会被误判。 */
  var perf = { cost: 0, n: 0, slow: 0, low: false };

  /* ---------------- 颜色 ---------------- */
  function hex2rgb(h) {
    h = String(h || '#888').replace('#', '');
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    return [parseInt(h.slice(0, 2), 16) || 0, parseInt(h.slice(2, 4), 16) || 0, parseInt(h.slice(4, 6), 16) || 0];
  }
  function rgb2hex(r, g, b) {
    return '#' + [r, g, b].map(function (v) {
      v = Math.max(0, Math.min(255, Math.round(v)));
      return (v < 16 ? '0' : '') + v.toString(16);
    }).join('');
  }
  function mix(a, b, t) {
    var A = hex2rgb(a), B = hex2rgb(b);
    return rgb2hex(A[0] + (B[0] - A[0]) * t, A[1] + (B[1] - A[1]) * t, A[2] + (B[2] - A[2]) * t);
  }
  function rgb2hsl(r, g, b) {
    var mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2, h = 0, s = 0, d = mx - mn;
    if (d) {
      s = l > 0.5 ? d / (2 - mx - mn) : d / (mx + mn);
      if (mx === r) h = ((g - b) / d + (g < b ? 6 : 0)) / 6;
      else if (mx === g) h = ((b - r) / d + 2) / 6;
      else h = ((r - g) / d + 4) / 6;
    }
    return [h, s, l];
  }
  function hsl2rgb(h, s, l) {
    if (!s) return [l, l, l];
    var q = l < 0.5 ? l * (1 + s) : l + s - l * s, pp = 2 * l - q;
    function f(t) {
      if (t < 0) t += 1; if (t > 1) t -= 1;
      if (t < 1 / 6) return pp + (q - pp) * 6 * t;
      if (t < 1 / 2) return q;
      if (t < 2 / 3) return pp + (q - pp) * (2 / 3 - t) * 6;
      return pp;
    }
    return [f(h + 1 / 3), f(h), f(h - 1 / 3)];
  }
  /* 夜读是暗底，同样的透明度会比浅底更看不见，补偿一档 */
  function dm(v) { return night ? v * 2.1 : v; }

  function engineColor(e) {
    /* 夜读：色相保留、饱和度压到很低、亮度抬到能读——
       纸墨美学里颜色只是第二线索，暗底上不该喧宾夺主 */
    if (!night) return e.color;
    var c = hex2rgb(e.color);
    var hsl = rgb2hsl(c[0] / 255, c[1] / 255, c[2] / 255);
    hsl[1] = Math.min(hsl[1] * 0.32, 0.20);
    hsl[2] = Math.max(hsl[2], 0.52);
    var o = hsl2rgb(hsl[0], hsl[1], hsl[2]);
    return rgb2hex(o[0] * 255, o[1] * 255, o[2] * 255);
  }

  function readTheme() {
    var cs = getComputedStyle(document.body);
    theme.paper = (cs.getPropertyValue('--paper') || '#F5F1E8').trim();
    theme.ink = (cs.getPropertyValue('--ink') || '#1A1A1A').trim();
    theme.ink2 = (cs.getPropertyValue('--ink2') || '#5A564E').trim();
    theme.rule = (cs.getPropertyValue('--rule') || '#D8D1C2').trim();
    theme.zhu = (cs.getPropertyValue('--zhu') || '#B23A2B').trim();
    night = document.body.classList.contains('night');
  }

  /* 纸面中心压暗一层：位置和主题固定，缓存起来，别每帧重建渐变 */
  function buildVignette() {
    var vg = ctx.createRadialGradient(CX, CY, RF * 0.2, CX, CY, Math.max(W, H) * 0.62);
    vg.addColorStop(0, 'rgba(0,0,0,0)');
    vg.addColorStop(1, night ? 'rgba(255,255,255,.022)' : 'rgba(0,0,0,.022)');
    vignette = vg;
  }

  /* 每家的颜色烘成一张软边墨点，192 个点只做 drawImage，不掉帧 */
  function buildSprites() {
    sprites = {};
    G.engines.forEach(function (e) {
      var c = engineColor(e);
      if (night) {
        /* 夜读原子 sprite：压到极低饱和的暖灰，各家只留一丝色相暗示 */
        var cc = hex2rgb(c);
        var hsl = rgb2hsl(cc[0] / 255, cc[1] / 255, cc[2] / 255);
        hsl[1] = hsl[1] * 0.18;
        hsl[2] = 0.62;
        var oc = hsl2rgb(hsl[0], hsl[1], hsl[2]);
        c = rgb2hex(oc[0] * 255, oc[1] * 255, oc[2] * 255);
      }
      var s = document.createElement('canvas');
      s.width = s.height = 64;
      var g = s.getContext('2d');
      var grd = g.createRadialGradient(32, 32, 0, 32, 32, 32);
      grd.addColorStop(0, c);
      grd.addColorStop(night ? 0.58 : 0.72, c);
      grd.addColorStop(1, c + '00');
      g.fillStyle = grd;
      g.beginPath(); g.arc(32, 32, 32, 0, Math.PI * 2); g.fill();
      sprites[e.id] = s;
    });
    /* 给原子节点补上颜色：白天直接用实色，不用 sprite */
    atomNodes.forEach(function (a) {
      var e = byId[a.eng];
      a.color = e ? engineColor(e) : '#888';
    });
  }

  /* 每个引擎生成一条不规则的墨滴轮廓——边缘带笔触抖动，不再是不加修饰的几何圆 */
  function buildEnginePaths() {
    ENG_PATHS = {};
    engineNodes.forEach(function (e) {
      var pts = [], SEG = 22;
      var seed = e.i * 2.399 + 0.7;
      for (var i = 0; i < SEG; i++) {
        var a = (i / SEG) * Math.PI * 2;
        var wob = 1
          + 0.14 * Math.sin(a * 3 + seed)
          + 0.07 * Math.sin(a * 7 + seed * 1.7)
          + 0.04 * Math.sin(a * 11 + seed * 2.3);
        pts.push({ ang: a, k: wob });
      }
      ENG_PATHS[e.id] = pts;
    });
  }

  /* 沿贝塞尔曲线取点：丝线不再是直线，墨向中心弯——像手法被公共手法吸过去 */
  function bezPoint(s, t, u, cx0, cy0) {
    var mx = (s.x + t.x) / 2, my = (s.y + t.y) / 2;
    var qx = mx + (cx0 - mx) * u, qy = my + (cy0 - my) * u;
    var a1x = s.x + (qx - s.x) * 0.5, a1y = s.y + (qy - s.y) * 0.5;
    var a2x = qx + (t.x - qx) * 0.5, a2y = qy + (t.y - qy) * 0.5;
    return {
      x: a1x + (a2x - a1x) * 0.5,
      y: a1y + (a2y - a1y) * 0.5
    };
  }

  /* ---------------- 建模 ---------------- */
  function build() {
    N = []; L = []; byId = {}; engineNodes = []; familyNodes = []; atomNodes = [];

    G.engines.forEach(function (e, i) {
      var n = {
        id: e.id, type: 'engine', label: e.name, color: e.color, m: e.n, i: i,
        r: 8.5, x: 0, y: 0, vx: 0, vy: 0, tx: 0, ty: 0, ang: 0, appear: 0
      };
      N.push(n); byId[e.id] = n; engineNodes.push(n);
    });

    G.families.forEach(function (f, i) {
      var n = {
        id: 'fam:' + f.id, type: 'family', label: f.id, m: f.n, i: i,
        span: f.engines ? f.engines.length : 0,
        r: 4.2, x: 0, y: 0, vx: 0, vy: 0, tx: 0, ty: 0, appear: 0, members: []
      };
      N.push(n); byId[n.id] = n; familyNodes.push(n);
    });

    G.atoms.forEach(function (a, i) {
      var n = {
        id: a.id, type: 'atom', label: a.name, eng: a.e, fam: a.f, tier: a.t, one: a.o, i: i,
        color: null,   // 在 buildSprites 之后补上引擎色
        /* 层级重编码：核心最大最亮，签名次之但带光环，普通最小——一眼读出哪一层 */
        r0: a.t === '核心' ? 5.2 : a.t === '签名' ? 3.9 : 2.8,
        depth: a.t === '核心' ? 1 : a.t === '签名' ? 0.82 : 0.66,
        x: 0, y: 0, vx: 0, vy: 0, tx: 0, ty: 0, appear: 0
      };
      N.push(n); byId[a.id] = n; atomNodes.push(n);
      var fn = a.f && a.f !== '独有' ? byId['fam:' + a.f] : null;
      if (fn) { fn.members.push(n); L.push({ s: n, t: fn, span: fn.span || 0 }); }
    });

    /* 族环引力场：半径随跨度（span）缩放，公共财产越大越醒目 */
    familyNodes.forEach(function (f) {
      f.r = 3.2 + Math.min(8, f.span * 0.9);
    });

    /* 朱红走线上的流动墨滴：手法从一家引擎流向内环的族，再流向下一家 */
    DROPS = [];
    var big = L.filter(function (lk) { return lk.span >= 5; });
    big.forEach(function (lk, i) {
      if (i % 2) return;                    // 隔一条放一个，避免过密
      DROPS.push({ s: lk.s, t: lk.t, span: lk.span, off: (i * 0.173) % 1, speed: 0.000045 + 0.00002 * Math.random() });
    });
  }

  function orbitOf(e) { return (24 + Math.sqrt(Math.max(6, e.m)) * 4.4) * ORB; }

  /* ---------------- 版式：外环引擎 + 内环族 ---------------- */
  function layout(reinit) {
    var rect = cv.getBoundingClientRect();
    W = Math.max(300, rect.width);
    H = Math.max(300, rect.height);
    DPR = Math.min(window.devicePixelRatio || 1, 2);
    cv.width = Math.round(W * DPR);
    cv.height = Math.round(H * DPR);
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    CX = W / 2; CY = H / 2;

    var mobile = W < 680;
    ORB = mobile ? 0.5 : 1;
    var orbMax = 24 + Math.sqrt(21) * 4.4;
    var pad = mobile ? 22 : 52;
    RE = Math.min(W, H) / 2 - orbMax * ORB - pad;
    RF = RE * 0.60;

    /* 引擎均分在外环 */
    engineNodes.forEach(function (e, i) {
      e.ang = -Math.PI / 2 + (i * Math.PI * 2) / engineNodes.length;
      e.tx = CX + Math.cos(e.ang) * RE;
      e.ty = CY + Math.sin(e.ang) * RE;
    });

    /* 原子：绕自家引擎均分一圈，角度加一点抖动，避免看起来像机械表盘 */
    var bucket = {};
    atomNodes.forEach(function (a) { (bucket[a.eng] = bucket[a.eng] || []).push(a); });
    Object.keys(bucket).forEach(function (k) {
      var e = byId[k], list = bucket[k], n = list.length, orb = orbitOf(e);
      list.forEach(function (a, j) {
        var ang = e.ang + (j / n) * Math.PI * 2 + 0.13 * Math.sin(j * 2.7);
        var rad = orb * (0.9 + 0.16 * Math.sin(j * 3.1 + 1.7));
        a.tx = e.tx + Math.cos(ang) * rad;
        a.ty = e.ty + Math.sin(ang) * rad;
        a.ang = ang;
        a.wave = n ? j / n : 0;   // 入场时绕自家引擎顺时针渗出
      });
    });

    /* 族：按成员的平均方位排序，再均分到内环，尽量少交叉 */
    var withAng = familyNodes.map(function (f) {
      var sx = 0, sy = 0;
      f.members.forEach(function (m) {
        sx += Math.cos(m.ang); sy += Math.sin(m.ang);
      });
      f.meanAng = Math.atan2(sy, sx);
      return f;
    });
    withAng.sort(function (a, b) { return a.meanAng - b.meanAng; });
    var base = withAng.length ? withAng[0].meanAng : 0;
    withAng.forEach(function (f, i) {
      f.slotAng = base + (i * Math.PI * 2) / withAng.length;
      f.tx = CX + Math.cos(f.slotAng) * RF;
      f.ty = CY + Math.sin(f.slotAng) * RF;
    });

    /* 族名：贪心避让，挤不下的就不标，宁可少不可乱。
       窄屏只标跨度最大的几个族，留出呼吸；引擎名改用切线方向标在外圈。 */
    famLabels = [];
    var boxes = [];
    var famMin = mobile ? 7 : 5;
    withAng.filter(function (f) { return f.span >= famMin; })
      .sort(function (a, b) { return b.span - a.span; }).forEach(function (f) {
      ctx.font = (mobile ? '9px' : '10px') + " 'Noto Serif SC', serif";
      var w = ctx.measureText(f.label).width;
      var up = (f.i % 2 === 1);
      var lx = f.tx, ly = f.ty + (up ? -(f.r + 9) : (f.r + 12));
      var box = [lx - w / 2 - 3, ly - 8, lx + w / 2 + 3, ly + 4];
      var clash = boxes.some(function (b) {
        return !(box[2] < b[0] || box[0] > b[2] || box[3] < b[1] || box[1] > b[3]);
      });
      if (!clash) { boxes.push(box); famLabels.push({ f: f, x: lx, y: ly }); }
    });

    var ar = mobile ? 0.82 : 1;
    atomNodes.forEach(function (a) { a.r = a.r0 * ar; });

    /* 复位：位置先落在目标上，动画从引擎处开始。
       普通 resize 不重排，只换目标位，让节点自己滑过去——
       否则手机地址栏一收一放，整张图会“塌”回引擎再散开。 */
    if (reinit !== false) {
      engineNodes.forEach(function (e) { e.x = e.tx; e.y = e.ty; e.vx = e.vy = 0; });
      atomNodes.forEach(function (a) {
        var e = byId[a.eng] || engineNodes[0];
        a.x = e.tx; a.y = e.ty; a.vx = a.vy = 0;
      });
      familyNodes.forEach(function (f) {
        f.x = CX; f.y = CY; f.vx = f.vy = 0;
      });
    }
    buildVignette();
  }

  /* ---------------- 力学：弹簧到目标位 ---------------- */
  function tick() {
    var damp = 0.855;
    for (var i = 0; i < N.length; i++) {
      var p = N[i];
      if (p.fixed) continue;
      var k = p.type === 'engine' ? 0.26 : p.type === 'family' ? 0.085 : 0.075;
      p.vx += (p.tx - p.x) * k;
      p.vy += (p.ty - p.y) * k;
      p.vx *= damp; p.vy *= damp;
      p.x += p.vx;
      p.y += p.vy;
    }
  }

  function nearTarget() {
    for (var i = 0; i < N.length; i++) {
      var p = N[i];
      if (p.fixed) continue;
      if (Math.abs(p.tx - p.x) > 0.4 || Math.abs(p.ty - p.y) > 0.4) return false;
    }
    return true;
  }

  /* ---------------- 高亮关系 ---------------- */
  function neighborsOf(n) {
    var out = {};
    out[n.id] = 1;
    if (n.type === 'atom') {
      out[n.eng] = 1;
      if (n.fam && n.fam !== '独有' && byId['fam:' + n.fam]) out['fam:' + n.fam] = 1;
    } else if (n.type === 'engine') {
      atomNodes.forEach(function (a) { if (a.eng === n.id) out[a.id] = 1; });
    } else if (n.type === 'family') {
      n.members.forEach(function (m) { out[m.id] = 1; out[m.eng] = 1; });
    }
    return out;
  }
  function focusNode() { return hover || sel; }

  /* ---------------- 绘制 ---------------- */
  function eased(t) { return t <= 0 ? 0 : t >= 1 ? 1 : 1 - Math.pow(1 - t, 3); }

  function draw(ts) {
    var el = (ts - t0) / 1000;
    var foc = focusNode();
    var hi = foc ? neighborsOf(foc) : null;
    var drift = 0.5;

    ctx.clearRect(0, 0, W, H);

    /* 纸面上的一层极淡的晕，让中心沉下去 */
    if (!vignette) buildVignette();
    ctx.fillStyle = vignette;
    ctx.fillRect(0, 0, W, H);

    /* 丝线：贝塞尔曲线，墨向中心弯 */
    ctx.lineCap = 'round';
    L.forEach(function (lk) {
      var s = lk.s, t = lk.t;
      /* 最后缝合：族落位之后丝线才一段段接上；朱红的公共走线再慢半拍，
         让“私有的先静、公共的后连”这个次序看得出来 */
      var stitch = reduce ? 1 : eased((el - (t.span >= 5 ? 1.34 : 1.18)) / 0.55);
      var vis = Math.min(s.appear, t.appear) * stitch;
      if (vis <= 0.01) return;
      var both = hi && hi[s.id] && hi[t.id];
      var isSelFam = sel && sel.type === 'family' && sel.id === t.id;
      var qx = (s.x + t.x) / 2 + (CX - (s.x + t.x) / 2) * 0.22;
      var qy = (s.y + t.y) / 2 + (CY - (s.y + t.y) / 2) * 0.22;
      ctx.beginPath();
      ctx.moveTo(s.x, s.y);
      ctx.quadraticCurveTo(qx, qy, t.x, t.y);
      if (isSelFam || (both && foc)) {
        ctx.strokeStyle = theme.zhu;
        ctx.globalAlpha = (isSelFam ? 0.55 : 0.34) * vis;
        ctx.lineWidth = isSelFam ? 1.2 : 0.9;
      } else if (!foc && t.span >= 5) {
        /* 跨 5 家以上的公共手法：默认朱红，带极缓的呼吸脉动——墨在血管里流动。
           夜读下朱红压一档但不消失：暗底上 0.16 是平衡点。 */
        var pulse = 0.19 + 0.06 * Math.sin(ts * 0.0011 + t.i * 1.3);
        ctx.strokeStyle = theme.zhu;
        ctx.globalAlpha = (night ? 0.16 : pulse) * vis;
        ctx.lineWidth = 0.65;
      } else {
        ctx.strokeStyle = theme.ink2;
        ctx.globalAlpha = (foc ? dm(0.028) : dm(0.115)) * vis;
        ctx.lineWidth = 0.55;
      }
      ctx.stroke();
    });
    ctx.globalAlpha = 1;

    /* 朱红走线上的墨滴：手法从一家流向公共的族，让“流动”看得见。
       低端设备（帧耗时持续超预算）自动省掉这一层，丝线本身不受影响。 */
    if (!reduce && !perf.low) {
      var flow = eased((el - 1.9) / 0.8);
      DROPS.forEach(function (d) {
        var vis = Math.min(d.s.appear, d.t.appear) * flow;
        if (vis <= 0.01) return;
        var prog = (ts * d.speed + d.off) % 1;
        var dir = prog < 0.5 ? prog * 2 : (1 - prog) * 2;
        var qx = (d.s.x + d.t.x) / 2 + (CX - (d.s.x + d.t.x) / 2) * 0.22;
        var qy = (d.s.y + d.t.y) / 2 + (CY - (d.s.y + d.t.y) / 2) * 0.22;
        var ax = d.s.x + (qx - d.s.x) * dir, ay = d.s.y + (qy - d.s.y) * dir;
        var bx = qx + (d.t.x - qx) * dir, by = qy + (d.t.y - qy) * dir;
        var x = ax + (bx - ax) * dir, y = ay + (by - ay) * dir;
        var fade = Math.sin(prog * Math.PI);
        ctx.globalAlpha = fade * vis * dm(0.55);
        ctx.fillStyle = theme.zhu;
        ctx.beginPath(); ctx.arc(x, y, 1.7, 0, Math.PI * 2); ctx.fill();
      });
      ctx.globalAlpha = 1;
    }

    /* 族：内环的引力场——渐变填充的墨点，跨度越大越实 */
    familyNodes.forEach(function (f) {
      f.touch = null;
      var vis = f.appear;
      if (vis <= 0.01) return;
      var on = !hi || hi[f.id];
      var active = foc && (foc === f || (foc.type === 'atom' && foc.fam === f.label));
      var jx = Math.sin(ts * 0.0004 + f.i) * drift;
      var jy = Math.cos(ts * 0.00035 + f.i) * drift;
      var fx = f.x + jx, fy = f.y + jy;
      var rr = f.r * (active ? 1.5 : 1);

      /* 渐变墨点：内实外虚，像引力场而不是空心圈。低端设备上用一层平涂代替，
         少建 19 个渐变，形状和层级不变 */
      if (perf.low) {
        ctx.globalAlpha = vis * (on ? (active ? 0.30 : 0.12) : dm(0.04));
        ctx.fillStyle = active ? theme.zhu : theme.ink2;
        ctx.beginPath(); ctx.arc(fx, fy, rr * 1.6, 0, Math.PI * 2); ctx.fill();
      } else {
        var gg = ctx.createRadialGradient(fx, fy, 0, fx, fy, rr * 2.6);
        gg.addColorStop(0, active ? theme.zhu : theme.ink2);
        gg.addColorStop(1, (active ? theme.zhu : theme.ink2) + '00');
        ctx.globalAlpha = vis * (on ? (active ? 0.42 : 0.20) : dm(0.04));
        ctx.fillStyle = gg;
        ctx.beginPath(); ctx.arc(fx, fy, rr * 2.6, 0, Math.PI * 2); ctx.fill();
      }

      ctx.beginPath();
      ctx.arc(fx, fy, rr, 0, Math.PI * 2);
      ctx.globalAlpha = vis * (on ? (active ? 0.95 : 0.72) : dm(0.1));
      ctx.strokeStyle = active ? theme.zhu : theme.ink2;
      ctx.lineWidth = active ? 1.6 : 1;
      ctx.stroke();
      if (active) {
        ctx.globalAlpha = vis * 0.20;
        ctx.fillStyle = theme.zhu;
        ctx.fill();
      }

      /* 悬停/点选族：这条族触手可及的引擎先记下来，引擎那一层据此让墨点醒来 */
      if (active && f.members.length) {
        var engSet = {};
        f.members.forEach(function (m) { engSet[m.eng] = 1; });
        f.touch = engSet;
        ctx.setLineDash([4, 7]);
        ctx.lineDashOffset = -ts * 0.02;
        Object.keys(engSet).forEach(function (eid) {
          var e = byId[eid];
          if (!e) return;
          var qx = (fx + e.x) / 2 + (CX - (fx + e.x) / 2) * 0.1;
          var qy = (fy + e.y) / 2 + (CY - (fy + e.y) / 2) * 0.1;
          ctx.beginPath();
          ctx.moveTo(fx, fy);
          ctx.quadraticCurveTo(qx, qy, e.x, e.y);
          ctx.strokeStyle = theme.zhu;
          ctx.globalAlpha = vis * 0.5;
          ctx.lineWidth = 1.3;
          ctx.stroke();
        });
        ctx.setLineDash([]);
      }
    });
    ctx.globalAlpha = 1;

    /* 所有字最后落笔：族名、引擎名都压在墨点之上，纸白描边让它们从丝线里浮出来。
       定义在 draw 内部、末尾调用——这样和悬停状态共享同一份 foc/hi。 */
    function drawLabels() {
    var disp = [];
    function putLabel(tx, ty, text, wt, opts) {
      var w = ctx.measureText(text).width;
      var ax = tx;
      if (opts.align === 'left') ax = tx + w / 2;
      else if (opts.align === 'right') ax = tx - w / 2;
      disp.push({ tx: ax, ty: ty, text: text, w: w, wt: wt,
        box: [ax - w / 2 - 2, ty - 7, ax + w / 2 + 2, ty + 5],
        stroke: opts.stroke, color: opts.color, alpha: opts.alpha });
    }
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    var lr = labelRing();
    /* 窄屏把 17 个引擎名沿切线方向立在外圈：不占横向空间，也不糊成一排。
       宽屏仍用水平字，读起来更顺。 */
    if (W < 680) {
      engineNodes.forEach(function (e) {
        if (e.appear <= 0.01) return;
        var isFoc = foc === e;
        var linked = !!(foc && foc.type === 'family' && foc.touch && foc.touch[e.id]);
        var dim = foc && !isFoc && !linked;
        var mx = CX + Math.cos(e.ang) * lr;
        var my = CY + Math.sin(e.ang) * lr;
        var rot = e.ang + Math.PI / 2;
        while (rot > Math.PI) rot -= Math.PI * 2;
        while (rot < -Math.PI) rot += Math.PI * 2;
        if (rot > Math.PI / 2 || rot < -Math.PI / 2) rot += Math.PI;
        ctx.save();
        ctx.translate(mx, my);
        ctx.rotate(rot);
        ctx.font = mlblFont();
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.globalAlpha = e.appear * (dim ? dm(0.07) : linked ? 0.96 : 0.82);
        ctx.lineWidth = 2.6;
        ctx.strokeStyle = theme.paper;
        ctx.strokeText(e.label, 0, 0);
        ctx.fillStyle = isFoc ? theme.zhu : theme.ink;
        ctx.fillText(e.label, 0, 0);
        ctx.restore();
      });
    } else {
      engineNodes.forEach(function (e) {
        if (e.appear <= 0.01) return;
        var isFoc = foc === e;
        var linked = !!(foc && foc.type === 'family' && foc.touch && foc.touch[e.id]);
        var dim = foc && !isFoc && !linked;
        var lx = CX + Math.cos(e.ang) * lr;
        var ly = CY + Math.sin(e.ang) * lr;
        var cosv = Math.cos(e.ang);
        ctx.font = mlblFont();
        putLabel(lx, ly, e.label, e.m, {
          align: cosv > 0.3 ? 'left' : cosv < -0.3 ? 'right' : 'center',
          stroke: true,
          color: isFoc ? theme.zhu : theme.ink,
          alpha: e.appear * (dim ? dm(0.14) : linked ? 0.96 : 0.9)
        });
      });
    }
    ctx.font = (W < 680 ? '9px' : '10px') + " 'Noto Serif SC', serif";
    famLabels.forEach(function (lb) {
      var f = lb.f;
      if (f.appear <= 0.01) return;
      var active = foc && (foc === f || (foc.type === 'atom' && foc.fam === f.label));
      var on = !hi || hi[f.id];
      putLabel(lb.x, lb.y, f.label, f.span, {
        stroke: true,
        color: active ? theme.zhu : theme.ink2,
        alpha: f.appear * (active ? 0.98 : on ? 0.62 : dm(0.1))
      });
    });
    /* 避让：按权重（关键度）从高到低，与已放下的框相撞就压隐；
       权重相同就按原序——同一帧里结果稳定，不会来回闪。 */
    var placed = [];
    disp.slice().sort(function (a, b) { return b.wt - a.wt; }).forEach(function (d) {
      var clash = placed.some(function (b) {
        return !(d.box[2] < b[0] || d.box[0] > b[2] || d.box[3] < b[1] || d.box[1] > b[3]);
      });
      d.dimK = clash ? 0.16 : 1;
      if (!clash) placed.push(d.box);
    });
    disp.forEach(function (d) {
      ctx.globalAlpha = d.alpha * d.dimK;
      if (d.stroke) {
        ctx.lineWidth = 3;
        ctx.strokeStyle = theme.paper;
        ctx.strokeText(d.text, d.tx, d.ty);
      }
      ctx.fillStyle = d.color;
      ctx.fillText(d.text, d.tx, d.ty);
    });
    ctx.globalAlpha = 1;
    }

    /* 原子：按层级分景深——核心最大最亮、签名带光环、普通后退虚化 */
    atomNodes.forEach(function (at) {
      var vis = at.appear;
      if (vis <= 0.01) return;
      var spr = sprites[at.eng] || sprites[G.engines[0].id];
      var on = !hi || hi[at.id];
      var jx = Math.sin(ts * 0.00045 + at.i * 1.7) * drift;
      var jy = Math.cos(ts * 0.00038 + at.i * 2.3) * drift;
      var ax = at.x + jx, ay = at.y + jy;
      var isFocA = at === foc;
      var r = at.r * (isFocA ? 2.2 : 1);
      var dep = at.depth;
      /* 夜读下原子已被 dm() 放大，但 sprite 本身已提亮——两者叠加会过艳，
         所以夜读不再放大原子的基础透明度，让颜色沉进纸里 */
      var baseA = on ? (foc ? 1 : (night ? 0.78 : 0.94)) : dm(0.085);
      ctx.globalAlpha = vis * baseA * dep;
      if (night && spr) {
        /* 夜读：sprite 软边，颜色沉进纸里 */
        ctx.drawImage(spr, ax - r * 1.5, ay - r * 1.5, r * 3, r * 3);
      } else {
        /* 白天：实心圆更锐利，原子不能看起来像一团雾 */
        ctx.fillStyle = at.color || theme.ink2;
        ctx.beginPath(); ctx.arc(ax, ay, r, 0, Math.PI * 2); ctx.fill();
      }

      /* 签名原子：独门招牌，加一圈缓慢呼吸的朱红外环 */
      if (at.tier === '签名' && !reduce && !perf.low) {
        var br = r * (1.9 + 0.28 * Math.sin(ts * 0.0009 + at.i));
        ctx.globalAlpha = vis * baseA * dep * (0.22 + 0.12 * Math.sin(ts * 0.0009 + at.i));
        ctx.strokeStyle = theme.zhu;
        ctx.lineWidth = 0.7;
        ctx.beginPath(); ctx.arc(ax, ay, br, 0, Math.PI * 2); ctx.stroke();
      }
    });
    ctx.globalAlpha = 1;

    /* 引擎：外环的墨点 + 环外的字 */
    engineNodes.forEach(function (e) {
      var vis = e.appear;
      if (vis <= 0.01) return;
      var on = !hi || hi[e.id];
      var isFoc = foc === e;
      /* 族被聚焦时，触手所指的引擎一起醒来：放大、亮一层、一圈朱红细环。
         触手把视线送过去，引擎点接住它——这是视线闭环的另一半。 */
      var touched = !!(foc && foc.type === 'family' && foc.touch && foc.touch[e.id]);
      var c = engineColor(e);
      var jx = Math.sin(ts * 0.0003 + e.i * 0.9) * drift * 0.6;
      var jy = Math.cos(ts * 0.00028 + e.i * 1.1) * drift * 0.6;
      var x = e.x + jx, y = e.y + jy;
      var k = touched ? (reduce ? 1.5 : 1.5 + 0.1 * Math.sin(ts * 0.006 + e.i)) : 1;
      /* 落墨：圆点从小长到本位，配一圈向外洇开的淡环 */
      var born = 0.55 + 0.45 * vis;
      var hr = e.r * (isFoc ? 4.6 : 3.2) * born;

      /* 夜读下光晕收敛一半：暗底上任何颜色都更跳，要让引擎退到只有名字和淡晕 */
      var glowA = night ? (isFoc ? 0.16 : touched ? 0.13 : 0.06) : (isFoc ? 0.3 : touched ? 0.2 : 0.12);
      if (perf.low) {
        /* 低端设备：用一圈平涂代替径向渐变 */
        ctx.globalAlpha = vis * glowA * 0.8 * (on ? 1 : 0.2);
        ctx.fillStyle = c;
        ctx.beginPath(); ctx.arc(x, y, hr * k * 0.85, 0, Math.PI * 2); ctx.fill();
      } else {
        var grd = ctx.createRadialGradient(x, y, 0, x, y, hr * k);
        grd.addColorStop(0, c);
        grd.addColorStop(1, c + '00');
        ctx.globalAlpha = vis * glowA * (on ? 1 : 0.2);
        ctx.fillStyle = grd;
        ctx.beginPath(); ctx.arc(x, y, hr * k, 0, Math.PI * 2); ctx.fill();
      }

      /* 不规则墨滴轮廓：引擎不再是几何圆，边缘带笔触抖动 */
      var pts = ENG_PATHS[e.id];
      /* 夜读下引擎墨滴也收敛：实色变半透明 */
      var bodyA = night ? 0.55 : 1;
      ctx.globalAlpha = vis * (on ? bodyA : touched ? 0.22 : 0.12);
      ctx.fillStyle = c;
      var rr2 = e.r * k * born * (isFoc ? 1.25 : 1);
      if (pts) {
        ctx.beginPath();
        for (var pi = 0; pi < pts.length; pi++) {
          var pp = pts[pi];
          var px = x + Math.cos(pp.ang) * rr2 * pp.k;
          var py = y + Math.sin(pp.ang) * rr2 * pp.k;
          if (pi === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        }
        ctx.closePath();
        ctx.fill();
      } else {
        ctx.beginPath(); ctx.arc(x, y, rr2, 0, Math.PI * 2); ctx.fill();
      }

      if (!reduce && !perf.low) {
        var age = el - 0.05 * e.i;
        if (age > 0.1 && age < 1.2) {
          var rk = (age - 0.1) / 1.1;
          ctx.globalAlpha = vis * (1 - rk) * (night ? 0.16 : 0.24);
          ctx.strokeStyle = c;
          ctx.lineWidth = 0.9;
          ctx.beginPath(); ctx.arc(x, y, e.r * (1.5 + 4 * rk), 0, Math.PI * 2); ctx.stroke();
        }
      }

      if (touched) {
        /* 朱红细环随脉动一涨一落，描在墨滴外沿 */
        var pr = rr2 * 1.32 + 2.2 + (reduce ? 0 : 2.4 * Math.sin(ts * 0.006 + e.i));
        ctx.globalAlpha = vis * (night ? 0.5 : 0.62);
        ctx.strokeStyle = theme.zhu;
        ctx.lineWidth = 0.9;
        ctx.beginPath(); ctx.arc(x, y, pr, 0, Math.PI * 2); ctx.stroke();
      }
    });
    ctx.globalAlpha = 1;
    drawLabels();
  }
  function labelRing() {
    return Math.min(RE + Math.sqrt(21) * 4.4 * ORB + (W < 680 ? 22 : 30),
                    Math.min(W, H) / 2 - (W < 680 ? 10 : 16));
  }
  function mlblFont() { return (W < 680 ? "10px" : "12.5px") + " 'Noto Serif SC', serif"; }

  /* ---------------- 出场 ---------------- */
  function updateAppear(ts) {
    var el = (ts - t0) / 1000;
    if (reduce) {
      N.forEach(function (n) { n.appear = 1; });
      return;
    }
    engineNodes.forEach(function (e) {
      e.appear = eased((el - 0.05 * e.i) / 0.55);
    });
    atomNodes.forEach(function (a) {
      var e = byId[a.eng];
      /* 绕自家引擎顺时针渗出：角度越靠后，出现得越晚，像墨沿着纸纤维走了一圈 */
      var base = 0.4 + (e ? e.i * 0.038 : 0) + (a.wave || 0) * 0.22 + (a.i % 7) * 0.012;
      a.appear = eased((el - base) / 0.45);
    });
    familyNodes.forEach(function (f) {
      f.appear = eased((el - 1.02 - f.i * 0.02) / 0.6);
    });
  }

  /* ---------------- 主循环 ---------------- */
  function loop(ts) {
    requestAnimationFrame(loop);
    if (paused) return;
    updateAppear(ts);
    tick();
    var t1 = performance.now();
    draw(ts);
    /* 帧耗时自适应：每 60 帧结一次账，均值超过 26ms 记一次慢；连续三次慢就降级。
       只降不升——降级后再也不会因为偶发抖动反弹，避免画面忽有忽无。 */
    if (!perf.low && ts > t0 + 1800) {
      perf.cost += performance.now() - t1;
      if (++perf.n >= 60) {
        if (perf.cost / perf.n > 26) perf.slow++; else perf.slow = 0;
        if (perf.slow >= 3) perf.low = true;
        perf.cost = 0; perf.n = 0;
      }
    }
  }

  /* ---------------- 命中 ---------------- */
  function pick(mx, my) {
    var best = null, bd = 1e9;
    for (var i = N.length - 1; i >= 0; i--) {
      var n = N[i];
      if (n.appear < 0.25) continue;
      var dx = mx - n.x, dy = my - n.y;
      var d2 = dx * dx + dy * dy;
      var lim = n.type === 'engine' ? (W < 680 ? 13 : 17) : n.type === 'family' ? (W < 680 ? 13 : 10) : (W < 680 ? 11 : 8);
      if (d2 < lim * lim && d2 < bd) { bd = d2; best = n; }
    }
    return best;
  }

  function showPanel(n, quiet) {
    if (!panel) return;
    if (!n) { panel.hidden = true; return; }
    var k = '', t = '', o = '', a = '';
    if (n.type === 'atom') {
      k = (byId[n.eng] ? byId[n.eng].label : '') + ' · ' + n.tier + ' · ' + n.fam;
      t = n.label; o = n.one || '';
      a = '<a class="np-a" href="' + n.id + '.html">查看讲透 →</a>';
    } else if (n.type === 'engine') {
      k = '引擎 · ' + n.m + ' 个原子';
      t = n.label;
      o = '点它，只看这一家。';
    } else {
      var es = {};
      n.members.forEach(function (m) { es[m.eng] = 1; });
      var names = Object.keys(es).map(function (e) { return byId[e] ? byId[e].label : e; });
      k = '族 · ' + n.m + ' 个原子 · 跨 ' + names.length + ' 家';
      t = n.label;
      /* 触手指向哪几家，面板把名字写出来：张力和位置之外，给一个确定的读法 */
      o = (names.length > 1 ? names.join('、') + '。' : '') + '点它，看这套手法散落在哪些引擎里。';
    }
    panel.innerHTML = '<div class="np-k">' + k + '</div><div class="np-t">' + t + '</div>' +
      (o ? '<div class="np-o">' + o + '</div>' : '') + a;
    panel.hidden = false;
    if (!quiet) say(n);
  }

  /* 读屏：把当前聚焦的这一枚节点念出来（面板是 pointer-events:none，读屏读不到） */
  var lastSaid = '';
  function say(n) {
    if (!live || !n) return;
    var s;
    if (n.type === 'atom') s = '原子：' + n.label + '。' + (byId[n.eng] ? byId[n.eng].label : '') +
      '，' + n.tier + '，族：' + n.fam + '。' + (n.one || '');
    else if (n.type === 'engine') s = '引擎：' + n.label + '，' + n.m + ' 个原子。';
    else {
      var c = {};
      n.members.forEach(function (m) { c[m.eng] = 1; });
      s = '族：' + n.label + '，' + n.m + ' 个原子，跨 ' + Object.keys(c).length + ' 家引擎。';
    }
    if (s !== lastSaid) { live.textContent = s; lastSaid = s; }
  }

  /* 静态版（reduced-motion）没有 rAF，任何状态变化都要手动补一帧 */
  function repaint() { if (reduce) draw(performance.now()); }

  /* ---------------- 交互 ---------------- */
  var dragging = null, dragMoved = false;

  function pos(ev) {
    var r = cv.getBoundingClientRect();
    var p = ev.touches ? ev.touches[0] : ev;
    return { x: p.clientX - r.left, y: p.clientY - r.top };
  }

  function onDown(ev) {
    /* pointerdown 的 preventDefault 会拦掉浏览器默认的聚焦，
       这里手动把焦点交给画布，点完之后方向键就能接着用 */
    cv.focus({ preventScroll: true });
    /* 上一回若在窗口外松手、click 没派发，dragMoved 会一直挂着；
       新的一次按下先清零，免得吞掉这次点击 */
    dragMoved = false;
    var p = pos(ev);
    var n = pick(p.x, p.y);
    if (n) {
      /* 若上一次拖动没收到 pointerup（指针移出窗口），先把旧抓手放下来，
         免得它永远钉在原地、不再回应 */
      if (dragging && dragging !== n) dragging.fixed = false;
      dragging = n; dragMoved = false;
      n.fixed = true;
      ev.preventDefault();
    }
  }
  function onMove(ev) {
    if (ev.pointerType === 'touch') return;   // 手指没有悬停，触控交给点按
    var p = pos(ev);
    if (dragging) {
      dragging.x = p.x; dragging.y = p.y;
      dragging.vx = dragging.vy = 0;
      dragMoved = true;
      ev.preventDefault();
      return;
    }
    var n = pick(p.x, p.y);
    if (n !== hover) {
      hover = n;
      cv.style.cursor = n ? 'pointer' : 'default';
      showPanel(n || sel, true);
      repaint();
    }
  }
  function onUp() {
    if (dragging) {
      /* 只是轻点一下不算重排：节点自己弹回原位，图保持原样 */
      if (!dragMoved) dragging.fixed = false;
      dragging = null;
    }
  }

  function onClick(ev) {
    var p = pos(ev);
    var n = pick(p.x, p.y);
    if (dragMoved) { dragMoved = false; return; }
    if (n) {
      sel = (sel === n && n.type !== 'atom') ? null : n;
    } else {
      sel = null;
    }
    showPanel(sel || hover);
    repaint();
  }

  /* ---------------- 图例 ---------------- */
  function buildLegend() {
    if (!legend) return;
    var h = '<button type="button" class="on" aria-pressed="true" data-e="">全部</button>';
    G.engines.forEach(function (e) {
      h += '<button type="button" aria-pressed="false" data-e="' + e.id + '">' +
        '<i style="background:' + e.color + '" aria-hidden="true"></i>' + e.name + '</button>';
    });
    legend.innerHTML = h;
    Array.prototype.forEach.call(legend.querySelectorAll('button'), function (b) {
      b.onclick = function () {
        Array.prototype.forEach.call(legend.querySelectorAll('button'), function (x) {
          x.classList.toggle('on', x === b);
          x.setAttribute('aria-pressed', x === b ? 'true' : 'false');
        });
        var id = b.dataset.e;
        sel = id ? byId[id] : null;
        hover = null;
        showPanel(sel);
        draw(performance.now());
      };
    });
  }

  /* ---------------- 启动 ---------------- */
  function start() {
    readTheme();
    /* 先建模再烘色：buildSprites 要给原子补上各家颜色，
       顺序反了白天所有原子都会落成同一种灰。 */
    build();
    buildSprites();
    buildEnginePaths();
    layout();
    buildLegend();

    cv.addEventListener('pointerdown', onDown);
    cv.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
    cv.addEventListener('click', onClick);
    cv.addEventListener('pointerleave', function (ev) {
      /* 指针移进面板里的“查看讲透”链接时不算离开画布，
         否则链接会在点中它之前消失 */
      if (panel && ev.relatedTarget && panel.contains(ev.relatedTarget)) return;
      hover = null; showPanel(sel, true); repaint();
    });

    var rst = document.getElementById('netreset');
    if (rst) rst.onclick = reset;

    var nt = document.getElementById('night');
    if (nt) nt.addEventListener('click', function () {
      /* 60ms 后重读主题；若此刻滚动/切页导致 rAF 暂停，再补一帧，别留旧主题的白屏 */
      setTimeout(function () { readTheme(); buildVignette(); buildSprites(); draw(performance.now()); }, 60);
    });

    var rt = null;
    if (window.ResizeObserver) {
      rt = new ResizeObserver(function () {
        layout(false);   // 保留现有位置，只换目标位：手机上地址栏收放不会让图塌掉
        draw(performance.now());   // resize 会清空画布，暂停态下必须补这一帧
      });
      rt.observe(cv);
    }

    /* 键盘：Tab 进出画布即是一枚焦点环；方向键在节点间走，Enter 选中，Esc 放下，R 复位 */
    cv.addEventListener('keydown', function (ev) {
      var k = ev.key;
      var handled = true;
      if (k === 'Tab' || k === 'Shift') handled = false;
      else if (k === 'r' || k === 'R') reset();
      else if (k === 'Escape') { sel = null; hover = null; showPanel(null); }
      else if (k === 'Enter' || k === ' ' || k === 'Spacebar') {
        var f = focusNode();
        if (f) { sel = (sel === f && f.type !== 'atom') ? null : f; showPanel(sel || hover); }
      } else if (k.indexOf('Arrow') === 0) {
        sel = step(sel, k);
        showPanel(sel);
      } else handled = false;
      if (handled) { ev.preventDefault(); repaint(); }
    });
    if (cv.tagName === 'CANVAS') {
      cv.tabIndex = 0;
      cv.style.touchAction = 'none';
    }

    t0 = performance.now();
    if (reduce) {
      N.forEach(function (n) { n.appear = 1; });
      initStatic();
      return;   // 静态版：没有 rAF，靠 IntersectionObserver / visibilitychange 在回到视野时补帧
    }
    requestAnimationFrame(loop);
    var firstSight = false;
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (es) {
        var vis = es[0].isIntersecting;
        if (vis && !firstSight) { firstSight = true; t0 = performance.now(); }
        paused = !vis;
        if (vis) draw(performance.now());
      }, { threshold: 0.02 }).observe(cv);
    }
    document.addEventListener('visibilitychange', function () {
      paused = document.hidden;
      if (!paused) draw(performance.now());
    });
  }

  function initStatic() {
    N.forEach(function (n) { n.appear = 1; });
    for (var i = 0; i < 260; i++) tick();
    draw(performance.now());
  }

  function reset() {
    sel = null; hover = null; showPanel(null);
    if (live) { live.textContent = '已复位'; lastSaid = ''; }
    N.forEach(function (n) { n.fixed = false; });
    if (legend) Array.prototype.forEach.call(legend.querySelectorAll('button'), function (x, i) {
      x.classList.toggle('on', i === 0);
      x.setAttribute('aria-pressed', i === 0 ? 'true' : 'false');
    });
    layout();
    buildVignette();
    t0 = performance.now();
    if (reduce) { N.forEach(function (n) { n.appear = 1; }); initStatic(); }
  }

  /* 方向键：左右在外环的引擎间绕圈，上下在内环的族之间走；
     从原子起步先回到它所属的引擎，像把笔提回外圈再走。 */
  function step(cur, key) {
    var horiz = key === 'ArrowLeft' || key === 'ArrowRight';
    var pool = horiz ? engineNodes : familyNodes;
    if (!cur) return angleRank(pool, key);
    if (cur.type === 'atom') return byId[cur.eng] || cur;
    if (pool.indexOf(cur) < 0) return angleRank(pool, key);
    if (horiz) {
      var e2 = pool.slice().sort(function (a, b) { return a.ang - b.ang; });
      var i0 = e2.indexOf(cur), d = key === 'ArrowRight' ? 1 : -1;
      return e2[(i0 + d + e2.length) % e2.length];
    }
    /* 上下：朝那个方向最近的族 */
    var up = key === 'ArrowUp' ? -1 : 1, far = null, fd = 1e9;
    pool.forEach(function (n) {
      if (n === cur) return;
      var dy = n.y - cur.y;
      if (Math.sign(dy) !== up || Math.abs(dy) < 1) return;
      var d2 = Math.abs(dy) + Math.abs(n.x - cur.x) * 0.35;
      if (d2 < fd) { fd = d2; far = n; }
    });
    return far || angleRank(pool, key);
  }
  function angleRank(pool, key) {
    var want = key === 'ArrowLeft' ? Math.PI : key === 'ArrowUp' ? -Math.PI / 2 : key === 'ArrowDown' ? Math.PI / 2 : 0;
    var best = pool[0], bd = 9;
    pool.forEach(function (n) {
      var a = n.y !== CY ? Math.atan2(n.y - CY, n.x - CX) : 0;
      var d = Math.abs(((a - want + Math.PI * 3) % (Math.PI * 2)) - Math.PI);
      if (d < bd) { bd = d; best = n; }
    });
    return best;
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
