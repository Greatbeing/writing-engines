/* 原子库 · 墨脉
 *
 * 结构即论点：
 *   外环 18 个引擎，各自带一圈原子（花瓣）；
 *   内环 19 个族，按成员方位排好序，丝线从外环的原子拉向内环的族；
 *   63 个「独有」原子没有丝线——那是各家私有的手法，一眼能看出来。
 *
 * 所以这张图讲的是：外环是各家，内环是公共手法，中间的丝线是同一套动作在不同文风里的走线。
 * 动效走「墨在纸上洇开」：引擎先落墨，原子自各家渗出，族从中心飞出成环，最后丝线缝合。
 */
(function () {
  'use strict';

  var G = window.ATOMS_GRAPH;
  var cv = document.getElementById('net');
  if (!G || !cv) return;

  var ctx = cv.getContext('2d');
  var panel = document.getElementById('netpanel');
  var legend = document.getElementById('nlegend');
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  var W = 0, H = 0, DPR = 1, CX = 0, CY = 0, RE = 260, RF = 140, ORB = 0.78;
  var theme = {}, night = false;
  var N = [], L = [], byId = {}, engineNodes = [], familyNodes = [], atomNodes = [];
  var hover = null, sel = null, sprites = {};
  var started = 0, paused = false, t0 = 0;
  var famLabels = [];
  var DROPS = [];              // 朱红走线上流动的墨滴
  var ENG_PATHS = {};          // 每个引擎的不规则墨滴轮廓（一次性生成）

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
  function layout() {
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

    /* 族名：贪心避让，挤不下的就不标，宁可少不可乱 */
    famLabels = [];
    var boxes = [];
    withAng.filter(function (f) { return f.span >= 5; })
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

    /* 复位：位置先落在目标上，动画从引擎处开始 */
    engineNodes.forEach(function (e) { e.x = e.tx; e.y = e.ty; e.vx = e.vy = 0; });
    atomNodes.forEach(function (a) {
      var e = byId[a.eng] || engineNodes[0];
      a.x = e.tx; a.y = e.ty; a.vx = a.vy = 0;
    });
    familyNodes.forEach(function (f) {
      f.x = CX; f.y = CY; f.vx = f.vy = 0;
    });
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
    var vg = ctx.createRadialGradient(CX, CY, RF * 0.2, CX, CY, Math.max(W, H) * 0.62);
    vg.addColorStop(0, 'rgba(0,0,0,0)');
    vg.addColorStop(1, night ? 'rgba(255,255,255,.022)' : 'rgba(0,0,0,.022)');
    ctx.fillStyle = vg;
    ctx.fillRect(0, 0, W, H);

    /* 丝线：贝塞尔曲线，墨向中心弯 */
    ctx.lineCap = 'round';
    L.forEach(function (lk) {
      var s = lk.s, t = lk.t;
      var vis = Math.min(s.appear, t.appear);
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

    /* 朱红走线上的墨滴：手法从一家流向公共的族，让「流动」看得见 */
    if (!reduce) {
      DROPS.forEach(function (d) {
        var vis = Math.min(d.s.appear, d.t.appear);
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
      var vis = f.appear;
      if (vis <= 0.01) return;
      var on = !hi || hi[f.id];
      var active = foc && (foc === f || (foc.type === 'atom' && foc.fam === f.fam));
      var jx = Math.sin(ts * 0.0004 + f.i) * drift;
      var jy = Math.cos(ts * 0.00035 + f.i) * drift;
      var fx = f.x + jx, fy = f.y + jy;
      var rr = f.r * (active ? 1.5 : 1);

      /* 渐变墨点：内实外虚，像引力场而不是空心圈 */
      var gg = ctx.createRadialGradient(fx, fy, 0, fx, fy, rr * 2.6);
      gg.addColorStop(0, active ? theme.zhu : theme.ink2);
      gg.addColorStop(1, (active ? theme.zhu : theme.ink2) + '00');
      ctx.globalAlpha = vis * (on ? (active ? 0.42 : 0.20) : dm(0.04));
      ctx.fillStyle = gg;
      ctx.beginPath(); ctx.arc(fx, fy, rr * 2.6, 0, Math.PI * 2); ctx.fill();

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

      /* 悬停/点选族：触手伸向它跨的每一家引擎 */
      if (active && f.members.length) {
        var engSet = {};
        f.members.forEach(function (m) { engSet[m.eng] = 1; });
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

    /* 族名 */
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.font = (W < 680 ? '9px' : '10px') + " 'Noto Serif SC', serif";
    if (W >= 680) famLabels.forEach(function (lb) {
      var f = lb.f;
      var vis = f.appear;
      if (vis <= 0.01) return;
      var active = foc && (foc === f || (foc.type === 'atom' && foc.fam === f.label));
      var on = !hi || hi[f.id];
      ctx.globalAlpha = vis * (active ? 0.98 : on ? 0.62 : dm(0.1));
      ctx.lineWidth = 3;
      ctx.strokeStyle = theme.paper;
      ctx.strokeText(f.label, lb.x, lb.y);
      ctx.fillStyle = active ? theme.zhu : theme.ink2;
      ctx.fillText(f.label, lb.x, lb.y);
    });
    ctx.globalAlpha = 1;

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
      if (at.tier === '签名' && !reduce) {
        var br = r * (1.9 + 0.28 * Math.sin(ts * 0.0009 + at.i));
        ctx.globalAlpha = vis * baseA * dep * (0.22 + 0.12 * Math.sin(ts * 0.0009 + at.i));
        ctx.strokeStyle = theme.zhu;
        ctx.lineWidth = 0.7;
        ctx.beginPath(); ctx.arc(ax, ay, br, 0, Math.PI * 2); ctx.stroke();
      }
    });
    ctx.globalAlpha = 1;

    /* 引擎：外环的墨点 + 环外的字 */
    var lr = Math.min(RE + Math.sqrt(21) * 4.4 * ORB + (W < 680 ? 18 : 26),
                      Math.min(W, H) / 2 - (W < 680 ? 12 : 16));
    engineNodes.forEach(function (e) {
      var vis = e.appear;
      if (vis <= 0.01) return;
      var on = !hi || hi[e.id];
      var isFoc = foc === e;
      var c = engineColor(e);
      var jx = Math.sin(ts * 0.0003 + e.i * 0.9) * drift * 0.6;
      var jy = Math.cos(ts * 0.00028 + e.i * 1.1) * drift * 0.6;
      var x = e.x + jx, y = e.y + jy;

      var grd = ctx.createRadialGradient(x, y, 0, x, y, e.r * (isFoc ? 4.6 : 3.2));
      grd.addColorStop(0, c);
      grd.addColorStop(1, c + '00');
      /* 夜读下光晕收敛一半：暗底上任何颜色都更跳，要让引擎退到只有名字和淡晕 */
      var glowA = night ? (isFoc ? 0.16 : 0.06) : (isFoc ? 0.3 : 0.12);
      ctx.globalAlpha = vis * glowA * (on ? 1 : 0.2);
      ctx.fillStyle = grd;
      ctx.beginPath(); ctx.arc(x, y, e.r * (isFoc ? 4.6 : 3.2), 0, Math.PI * 2); ctx.fill();

      /* 不规则墨滴轮廓：引擎不再是几何圆，边缘带笔触抖动 */
      var pts = ENG_PATHS[e.id];
      /* 夜读下引擎墨滴也收敛：实色变半透明 */
      var bodyA = night ? 0.55 : 1;
      ctx.globalAlpha = vis * (on ? bodyA : 0.12);
      ctx.fillStyle = c;
      if (pts) {
        var rr2 = e.r * (isFoc ? 1.25 : 1);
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
        ctx.beginPath(); ctx.arc(x, y, e.r * (isFoc ? 1.25 : 1), 0, Math.PI * 2); ctx.fill();
      }

      if (W < 680) return;   // 窄屏不标名字，靠图例与点按面板
      var lx = CX + Math.cos(e.ang) * lr;
      var ly = CY + Math.sin(e.ang) * lr;
      var cosv = Math.cos(e.ang);
      ctx.font = "12.5px 'Noto Serif SC', serif";
      ctx.textAlign = cosv > 0.3 ? 'left' : cosv < -0.3 ? 'right' : 'center';
      ctx.textBaseline = 'middle';
      ctx.globalAlpha = vis * (on ? (foc && !isFoc ? 0.28 : 0.92) : dm(0.12));
      ctx.lineWidth = 3.5;
      ctx.strokeStyle = theme.paper;
      ctx.strokeText(e.label, lx, ly);
      ctx.fillStyle = isFoc ? theme.zhu : theme.ink;
      ctx.fillText(e.label, lx, ly);
    });
    ctx.globalAlpha = 1;
  }

  /* ---------------- 出场 ---------------- */
  function updateAppear(ts) {
    var el = (ts - t0) / 1000;
    if (reduce) {
      N.forEach(function (n) { n.appear = 1; });
      return;
    }
    engineNodes.forEach(function (e) {
      e.appear = eased((el - 0.05 * e.i) / 0.5);
    });
    atomNodes.forEach(function (a) {
      var e = byId[a.eng];
      var base = 0.4 + (e ? e.i * 0.038 : 0) + (a.i % 9) * 0.022;
      a.appear = eased((el - base) / 0.45);
    });
    familyNodes.forEach(function (f) {
      f.appear = eased((el - 0.95 - f.i * 0.018) / 0.55);
    });
  }

  /* ---------------- 主循环 ---------------- */
  function loop(ts) {
    requestAnimationFrame(loop);
    if (paused) return;
    updateAppear(ts);
    tick();
    draw(ts);
  }

  /* ---------------- 命中 ---------------- */
  function pick(mx, my) {
    var best = null, bd = 1e9;
    for (var i = N.length - 1; i >= 0; i--) {
      var n = N[i];
      if (n.appear < 0.25) continue;
      var dx = mx - n.x, dy = my - n.y;
      var d2 = dx * dx + dy * dy;
      var lim = n.type === 'engine' ? 17 : n.type === 'family' ? 10 : 8;
      if (d2 < lim * lim && d2 < bd) { bd = d2; best = n; }
    }
    return best;
  }

  function showPanel(n) {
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
      k = '族 · ' + n.m + ' 个原子 · 跨 ' + Object.keys(es).length + ' 家';
      t = n.label;
      o = '点它，看这套手法散落在哪些引擎里。';
    }
    panel.innerHTML = '<div class="np-k">' + k + '</div><div class="np-t">' + t + '</div>' +
      (o ? '<div class="np-o">' + o + '</div>' : '') + a;
    panel.hidden = false;
  }

  /* ---------------- 交互 ---------------- */
  var dragging = null, dragMoved = false;

  function pos(ev) {
    var r = cv.getBoundingClientRect();
    var p = ev.touches ? ev.touches[0] : ev;
    return { x: p.clientX - r.left, y: p.clientY - r.top };
  }

  function onDown(ev) {
    var p = pos(ev);
    var n = pick(p.x, p.y);
    if (n) {
      dragging = n; dragMoved = false;
      n.fixed = true;
      ev.preventDefault();
    }
  }
  function onMove(ev) {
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
      showPanel(n || sel);
    }
  }
  function onUp() {
    if (dragging) { dragging = null; }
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
  }

  /* ---------------- 图例 ---------------- */
  function buildLegend() {
    if (!legend) return;
    var h = '<button class="on" data-e="">全部</button>';
    G.engines.forEach(function (e) {
      h += '<button data-e="' + e.id + '"><i style="background:' + e.color + '"></i>' + e.name + '</button>';
    });
    legend.innerHTML = h;
    Array.prototype.forEach.call(legend.querySelectorAll('button'), function (b) {
      b.onclick = function () {
        Array.prototype.forEach.call(legend.querySelectorAll('button'), function (x) {
          x.classList.toggle('on', x === b);
        });
        var id = b.dataset.e;
        sel = id ? byId[id] : null;
        showPanel(sel);
      };
    });
  }

  /* ---------------- 启动 ---------------- */
  function start() {
    readTheme();
    buildSprites();
    build();
    buildEnginePaths();
    layout();
    buildLegend();

    cv.addEventListener('pointerdown', onDown);
    cv.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
    cv.addEventListener('click', onClick);
    cv.addEventListener('pointerleave', function () { hover = null; showPanel(sel); });

    var rst = document.getElementById('netreset');
    if (rst) rst.onclick = function () {
      sel = null; hover = null; showPanel(null);
      N.forEach(function (n) { n.fixed = false; });
      Array.prototype.forEach.call(legend.querySelectorAll('button'), function (x, i) {
        x.classList.toggle('on', i === 0);
      });
      layout();
      t0 = performance.now();
    };

    var nt = document.getElementById('night');
    if (nt) nt.addEventListener('click', function () {
      setTimeout(function () { readTheme(); buildSprites(); }, 60);
    });

    var rt = null;
    if (window.ResizeObserver) {
      rt = new ResizeObserver(function () {
        layout();
        draw(performance.now());   // resize 会清空画布，暂停态下必须补这一帧
      });
      rt.observe(cv);
    }

    t0 = performance.now();
    if (reduce) {
      N.forEach(function (n) { n.appear = 1; });
      for (var i = 0; i < 260; i++) tick();
      draw(performance.now());
      return;
    }
    requestAnimationFrame(loop);

    /* 第一次进视口才开始计时：在首屏之下的用户滚到时，仍能看到墨迹洇开的那一下 */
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

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
