/* 10908 · 澄洋云 DC-7 机房 PUE 与制冷能耗看板 —— 参考成品逻辑（无第三方库、无外部请求）
 * 数据来源：src/data.js（由 02_inputs/tools/gen_inputs.py 按 seed=2026110908 生成）
 * 口径真源：02_inputs/scene.json（thresholds / metrics / traps）
 */
(function () {
  'use strict';

  var DATA = window.DC_DATA, SC = window.DC_SCENE, PAL = window.DC_PALETTE;
  var TH = SC.thresholds, SITE = SC.site;
  var DETAIL = SC.detailFields, LABELS = SC.fieldLabels;
  var NS = 'http://www.w3.org/2000/svg';

  // ---------- 调色板写入 CSS 变量 ----------
  Object.keys(PAL).forEach(function (k) {
    if (typeof PAL[k] === 'string' && k !== 'theme' && k !== 'note') {
      document.documentElement.style.setProperty('--c-' + k, PAL[k]);
    }
  });

  // ---------- 小工具 ----------
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function svg(tag, attrs, parent) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) { if (Object.prototype.hasOwnProperty.call(attrs, k)) e.setAttribute(k, attrs[k]); }
    if (parent) parent.appendChild(e);
    return e;
  }
  function text(parent, x, y, s, attrs) {
    var a = { x: x, y: y }, k;
    for (k in attrs || {}) { if (Object.prototype.hasOwnProperty.call(attrs, k)) a[k] = attrs[k]; }
    var t = svg('text', a, parent);
    t.textContent = s;
    return t;
  }
  function clear(g) { while (g.firstChild) g.removeChild(g.firstChild); }
  function rnd(v, n) { var p = Math.pow(10, n); return Math.round(v * p) / p; }
  function num(v, n) { return (v === null || v === undefined || isNaN(v)) ? '–' : Number(v).toFixed(n); }
  function grouped(v) { return String(Math.round(v)).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
  function md(ds) { return ds.slice(5); }
  function sum(arr) { var s = 0; for (var i = 0; i < arr.length; i++) s += arr[i]; return s; }
  function isValid(d) { return !d.missing && d.pue !== null && d.pue !== undefined; }

  // ---------- 状态 ----------
  var state = { range: 7, activeDay: null, hoverDay: null, ready: false };

  // ---------- 模型层（口径唯一实现点）----------
  function windowDays(n) { return DATA.days.slice(-n); }

  function computeModel(n) {
    var ds = windowDays(n);
    var vs = ds.filter(isValid);
    var it = sum(vs.map(function (d) { return d.it_kwh; }));
    var cool = sum(vs.map(function (d) { return d.cooling_kwh; }));
    var loss = sum(vs.map(function (d) { return d.loss_kwh; }));
    var tot = sum(vs.map(function (d) { return d.total_kwh; }));
    var weighted = tot / it;                                   // 正确口径：能耗加权
    var naive = sum(vs.map(function (d) { return d.pue; })) / vs.length; // 错法对照：日 PUE 算术平均
    var peak = vs[0];
    for (var i = 1; i < vs.length; i++) { if (vs[i].pue > peak.pue) peak = vs[i]; }
    var nat = sum(vs.map(function (d) { return d.natural_hours; }));
    var wbh = sum(vs.map(function (d) { return d.wb_below_hours; }));
    var over = vs.filter(function (d) { return d.pue > TH.pueAnomaly; });  // 严格大于
    return {
      n: n, ds: ds, vs: vs, it: it, cool: cool, loss: loss, tot: tot,
      weighted: weighted, naive: naive, peak: peak, nat: nat, wbh: wbh,
      over: over, coolingShare: cool / tot * 100, missing: ds.length - vs.length,
      last: vs[vs.length - 1]
    };
  }

  function dayByDate(ds) {
    for (var i = 0; i < DATA.days.length; i++) { if (DATA.days[i].date === ds) return DATA.days[i]; }
    return null;
  }

  // ---------- 摘要区（5 个数值块）----------
  function renderTiles(m) {
    var tp = $('[data-testid="sum-pue"]');
    tp.setAttribute('data-value', m.weighted.toFixed(3));
    $('#sum-pue-num').textContent = m.weighted.toFixed(3);
    $('#sum-pue-sub').textContent = m.vs.length + '/' + m.n + ' 有效日 · ' + m.missing + ' 天缺测（不计入）';

    var tk = $('[data-testid="sum-peak"]');
    tk.setAttribute('data-value', m.peak.date);
    tk.setAttribute('data-pue', m.peak.pue.toFixed(3));
    $('#sum-peak-num').textContent = md(m.peak.date);
    $('#sum-peak-val').textContent = 'PUE ' + m.peak.pue.toFixed(3);
    $('#sum-peak-sub').textContent = m.peak.date + ' · 冷机常开';

    var tc = $('[data-testid="sum-cool"]');
    tc.setAttribute('data-value', m.coolingShare.toFixed(1));
    $('#sum-cool-num').textContent = m.coolingShare.toFixed(1);
    $('#sum-cool-sub').textContent = '制冷 ' + (m.cool / 1000).toFixed(1) + ' MWh / 总 ' + (m.tot / 1000).toFixed(1) + ' MWh';

    var tn = $('[data-testid="sum-nat"]');
    tn.setAttribute('data-value', String(m.nat));
    $('#sum-nat-num').textContent = grouped(m.nat);
    $('#sum-nat-sub').textContent = '湿球<14°C 共 ' + grouped(m.wbh) + ' h · 双条件后 ' + grouped(m.nat) + ' h';

    var to = $('[data-testid="sum-over"]');
    to.setAttribute('data-value', String(m.over.length));
    $('#sum-over-num').textContent = String(m.over.length);
    $('#sum-over-sub').textContent = 'PUE > 1.55（边界日 1.55 不计）';
  }

  // ---------- 主图：PUE 折线 + 阈值带 ----------
  var LINE = { W: 1112, H: 236, L: 58, R: 16, T: 14, B: 30 };
  var lineGeo = null;

  function renderLine(m) {
    var W = LINE.W, H = LINE.H, L = LINE.L, R = LINE.R, T = LINE.T, B = LINE.B;
    var PW = W - L - R, PH = H - T - B;
    var y0 = TH.pueAxisMin, y1 = TH.pueAxisMax;
    function y(p) { return T + (y1 - p) / (y1 - y0) * PH; }
    var step = PW / m.n;
    function xc(i) { return L + (i + 0.5) * step; }
    lineGeo = { y: y, xc: xc, step: step, T: T, PH: PH, L: L, PW: PW };

    var gBand = $('#g-band'), gGrid = $('#g-grid'), gY = $('#g-y');
    var gAnom = $('#g-anom'), gSeries = $('#g-series'), gX = $('#g-x'), gHit = $('#g-hit');
    [gBand, gGrid, gY, gAnom, gSeries, gX, gHit].forEach(clear);

    // 合规阈值带 1.30 – 1.55
    svg('rect', {
      'data-testid': 'thresh-band', 'data-upper': String(TH.pueAnomaly),
      x: L, y: y(TH.pueAnomaly), width: PW, height: y(y0) - y(TH.pueAnomaly),
      fill: 'var(--c-band)', opacity: '.85'
    }, gBand);
    svg('line', {
      'data-testid': 'thresh-line', 'data-upper': String(TH.pueAnomaly),
      x1: L, x2: W - R, y1: y(TH.pueAnomaly), y2: y(TH.pueAnomaly),
      stroke: 'var(--c-anomaly)', 'stroke-width': '1.4', 'stroke-dasharray': '6 4', opacity: '.85'
    }, gBand);
    text(gBand, W - R - 4, y(TH.pueAnomaly) - 5, '阈值 ' + TH.pueAnomaly.toFixed(2),
      { 'text-anchor': 'end', 'font-size': '10', fill: 'var(--c-anomaly)' });

    // 网格与 Y 轴
    for (var p = Math.round(y0 * 10) / 10; p <= y1 + 1e-9; p = Math.round((p + 0.1) * 10) / 10) {
      var gy = y(p);
      svg('line', { x1: L, x2: W - R, y1: gy, y2: gy, stroke: 'var(--c-grid)', 'stroke-width': '1' }, gGrid);
      text(gY, L - 8, gy + 3, p.toFixed(1), { 'text-anchor': 'end', 'class': 'tick-label' });
    }
    text(gY, L - 8, T - 4, 'PUE', { 'text-anchor': 'end', 'class': 'axis-label' });

    // 异常日背景条（PUE > 1.55）
    m.ds.forEach(function (d, i) {
      if (isValid(d) && d.pue > TH.pueAnomaly) {
        svg('rect', {
          x: L + i * step, y: T, width: step, height: PH,
          fill: 'var(--c-anomalySoft)', opacity: '.55'
        }, gAnom);
      }
    });

    // 折线（缺测日断线，不补 0）
    var runs = [], cur = [];
    m.ds.forEach(function (d, i) {
      if (isValid(d)) { cur.push([xc(i), y(d.pue)]); }
      else { if (cur.length > 1) runs.push(cur); cur = []; }
    });
    if (cur.length > 1) runs.push(cur);
    runs.forEach(function (pts) {
      svg('polyline', {
        'data-testid': 'line-path',
        points: pts.map(function (q) { return q[0].toFixed(1) + ',' + q[1].toFixed(1); }).join(' '),
        fill: 'none', stroke: 'var(--c-pue)', 'stroke-width': '2.4',
        'stroke-linejoin': 'round', 'stroke-linecap': 'round'
      }, gSeries);
    });
    // 数据点
    m.ds.forEach(function (d, i) {
      if (!isValid(d)) return;
      var anom = d.pue > TH.pueAnomaly;
      svg('circle', {
        'data-testid': 'pt', 'data-date': d.date, 'data-pue': String(d.pue),
        'data-anomaly': anom ? '1' : '0',
        cx: xc(i).toFixed(1), cy: y(d.pue).toFixed(1), r: anom ? '5.2' : '3.4',
        fill: anom ? 'var(--c-anomaly)' : 'var(--c-pue)',
        stroke: '#FFFFFF', 'stroke-width': '1'
      }, gSeries);
    });
    // 异常日标记
    m.ds.forEach(function (d, i) {
      if (!(isValid(d) && d.pue > TH.pueAnomaly)) return;
      var g = svg('g', { 'data-testid': 'anom-mark', 'data-date': d.date, 'data-pue': String(d.pue) }, gAnom);
      svg('circle', {
        cx: xc(i).toFixed(1), cy: y(d.pue).toFixed(1), r: '9',
        fill: 'none', stroke: 'var(--c-anomaly)', 'stroke-width': '1.4', 'stroke-dasharray': '3 3'
      }, g);
      var ly = y(d.pue) - 14;
      if (ly < T + 8) ly = y(d.pue) + 20;
      text(g, xc(i), ly.toFixed(1), '▲ ' + d.pue.toFixed(2),
        { 'text-anchor': 'middle', 'font-size': '10', 'font-weight': '700', fill: 'var(--c-anomaly)' });
    });
    // X 轴日期
    m.ds.forEach(function (d, i) {
      var showAll = m.n <= 7;
      if (!showAll && !(i % 5 === 0 || i === m.n - 1)) return;
      text(gX, xc(i).toFixed(1), H - 10, md(d.date),
        { 'text-anchor': 'middle', 'class': 'tick-label' });
    });
    // 热区（hover / click）
    m.ds.forEach(function (d, i) {
      var anom = isValid(d) && d.pue > TH.pueAnomaly;
      var rect = svg('rect', {
        'data-testid': 'day', 'data-date': d.date, 'data-index': i,
        'data-missing': d.missing ? '1' : '0',
        'data-anomaly': anom ? '1' : '0',
        'data-value': isValid(d) ? String(d.pue) : '',
        'data-selected': state.activeDay === d.date ? '1' : '0',
        'class': 'hit', x: (L + i * step).toFixed(2), y: T,
        width: step.toFixed(2), height: PH
      }, gHit);
      rect.addEventListener('mouseenter', function () { showTooltip(d, rect); });
      rect.addEventListener('click', function () { selectDay(d.date); });
    });

    // 图表无障碍标签随窗口更新
    var chart = $('#chart');
    chart.setAttribute('data-range', String(m.n));
    chart.setAttribute('aria-label',
      'PUE 近 ' + m.n + ' 天折线图：加权均值 ' + m.weighted.toFixed(3) +
      '，阈值带上限 1.55，异常日 ' + m.over.length + ' 天，缺测 ' + m.missing + ' 天');
    $('#chart-title').textContent = 'PUE · 近 ' + m.n + ' 天';
  }

  // ---------- tooltip ----------
  function showTooltip(d, anchor) {
    var tip = $('#tooltip');
    tip.hidden = false;
    tip.setAttribute('data-date', d.date);
    tip.setAttribute('data-value', isValid(d) ? String(d.pue) : '');
    tip.setAttribute('data-missing', d.missing ? '1' : '0');
    $('#tooltip-date').textContent = d.date;
    if (isValid(d)) {
      $('#tooltip-value').textContent = 'PUE ' + Number(d.pue).toFixed(3);
      $('#tooltip-extra').textContent = d.pue > TH.pueAnomaly
        ? '异常 · 冷机常开，自然冷却 ' + d.natural_hours + ' h'
        : '正常 · 自然冷却 ' + d.natural_hours + ' h · 湿球 ' + d.wetbulb_c.toFixed(1) + '°C';
    } else {
      $('#tooltip-value').textContent = '缺测';
      $('#tooltip-extra').textContent = '电表掉线，不计入均值与合计';
    }
    var wrap = tip.parentElement;
    var wr = wrap.getBoundingClientRect(), ar = anchor.getBoundingClientRect();
    var left = ar.left - wr.left + ar.width / 2 - 78;
    if (left < 4) left = 4;
    if (left > wr.width - 190) left = wr.width - 190;
    tip.style.left = left.toFixed(0) + 'px';
    tip.style.top = '6px';
    state.hoverDay = d.date;
  }
  function hideTooltip() {
    $('#tooltip').hidden = true;
    state.hoverDay = null;
  }

  // ---------- 分项能耗堆叠柱 ----------
  var STACK = { W: 452, H: 176, L: 40, R: 6, T: 8, B: 26 };

  function renderStack(m) {
    var W = STACK.W, H = STACK.H, L = STACK.L, R = STACK.R, T = STACK.T, B = STACK.B;
    var PW = W - L - R, PH = H - T - B;
    var maxMwh = 0;
    m.ds.forEach(function (d) { if (isValid(d)) maxMwh = Math.max(maxMwh, d.total_kwh / 1000); });
    var ymax = Math.ceil(maxMwh * 1.12 / 5) * 5;
    if (!(ymax > 0)) ymax = 20;
    function y(v) { return T + PH - (v / ymax) * PH; }
    var step = PW / m.n, barW = Math.max(4, Math.min(step * 0.66, 26));

    var gGrid = $('#stack-grid'), gBars = $('#stack-bars'), gX = $('#stack-x');
    [gGrid, gBars, gX].forEach(clear);

    [0, ymax / 2, ymax].forEach(function (t) {
      svg('line', { x1: L, x2: W - R, y1: y(t), y2: y(t), stroke: 'var(--c-grid)', 'stroke-width': '1' }, gGrid);
      text(gGrid, L - 5, y(t) + 3, t.toFixed(0), { 'text-anchor': 'end', 'class': 'tick-label' });
    });
    text(gGrid, L - 5, T - 0, 'MWh', { 'text-anchor': 'end', 'class': 'axis-label' });

    var PARTS = [['it', 'it_kwh'], ['cooling', 'cooling_kwh'], ['loss', 'loss_kwh']];
    m.ds.forEach(function (d, i) {
      var bx = L + i * step + (step - barW) / 2;
      var g = svg('g', { 'data-testid': 'bar-day', 'data-date': d.date }, gBars);
      if (d.missing) {
        g.setAttribute('data-missing', '1');
        g.setAttribute('data-anomaly', '0');
        g.setAttribute('data-value', '');
        g.setAttribute('data-kwh', '');
        svg('rect', {
          x: bx.toFixed(1), y: (T + PH - 6).toFixed(1), width: barW.toFixed(1), height: '6',
          fill: 'none', stroke: 'var(--c-axis)', 'stroke-width': '1', 'stroke-dasharray': '2 2'
        }, g);
        text(g, (bx + barW / 2).toFixed(1), T + PH - 10, '缺', { 'text-anchor': 'middle', 'font-size': '9', fill: 'var(--c-inkFaint)' });
        return;
      }
      g.setAttribute('data-missing', '0');
      g.setAttribute('data-anomaly', d.pue > TH.pueAnomaly ? '1' : '0');
      g.setAttribute('data-value', (d.total_kwh / 1000).toFixed(2));
      g.setAttribute('data-kwh', String(d.total_kwh));
      var cursor = T + PH;
      PARTS.forEach(function (pp) {
        var kwh = d[pp[1]];
        var h = kwh / 1000 / ymax * PH;
        cursor -= h;
        svg('rect', {
          'data-testid': 'stack-seg', 'data-part': pp[0],
          'data-kwh': String(kwh), 'data-h': rnd(h, 2).toFixed(2),
          x: bx.toFixed(1), y: rnd(cursor, 2).toFixed(2), width: barW.toFixed(1),
          height: rnd(h, 2).toFixed(2), fill: 'var(--c-' + pp[0] + ')'
        }, g);
      });
      g.addEventListener('click', function () { selectDay(d.date); });
    });

    m.ds.forEach(function (d, i) {
      if (m.n > 7 && !(i % 5 === 0 || i === m.n - 1)) return;
      text(gX, (L + (i + 0.5) * step).toFixed(1), H - 9, md(d.date),
        { 'text-anchor': 'middle', 'class': 'tick-label' });
    });

    var sc = $('#stack-chart');
    sc.setAttribute('data-range', String(m.n));
    $('#stack-sub').textContent = '近 ' + m.n + ' 天 · 单位 MWh';
  }

  // ---------- 环图 + 负载率仪表 ----------
  function renderGauge(m) {
    var d = m.last;
    var occ = d.rack_occupancy_pct;
    var loadRate = d.it_load_kw / SITE.itCapacityKw * 100;
    var g = $('#gauge-body');
    clear(g);
    var cx = 66, cy = 76, r = 44, sw = 16;
    var C = 2 * Math.PI * r;
    svg('circle', { cx: cx, cy: cy, r: r, fill: 'none', stroke: 'var(--c-gaugeTrack)', 'stroke-width': sw }, g);
    svg('circle', {
      'data-testid': 'donut', 'data-value': occ.toFixed(1), 'data-occurancy': String(occ),
      cx: cx, cy: cy, r: r, fill: 'none', stroke: 'var(--c-accent)', 'stroke-width': sw,
      'stroke-linecap': 'round',
      'stroke-dasharray': (C * occ / 100).toFixed(1) + ' ' + C.toFixed(1),
      transform: 'rotate(-90 ' + cx + ' ' + cy + ')'
    }, g);
    text(g, cx, cy + 5, occ.toFixed(1) + '%', { 'text-anchor': 'middle', 'class': 'gauge-big' });
    text(g, cx, cy + 22, '机柜上架率', { 'text-anchor': 'middle', 'class': 'gauge-cap' });

    text(g, 136, 34, '当前负载率', { 'class': 'gauge-cap' });
    text(g, 136, 58, loadRate.toFixed(1) + '%', { 'class': 'gauge-big' });
    svg('rect', { x: 136, y: 68, width: 112, height: 9, rx: 4.5, fill: 'var(--c-gaugeTrack)' }, g);
    svg('rect', {
      'data-testid': 'load-gauge', 'data-value': loadRate.toFixed(1),
      'data-kw': String(d.it_load_kw), 'data-capacity': String(SITE.itCapacityKw),
      x: 136, y: 68, width: (112 * loadRate / 100).toFixed(1), height: 9, rx: 4.5, fill: 'var(--c-accentWarm)'
    }, g);
    text(g, 136, 96, d.it_load_kw.toFixed(1) + ' / ' + SITE.itCapacityKw.toFixed(0) + ' kW',
      { 'class': 'gauge-cap' });
    text(g, 136, 116, '冷通道送风 ' + d.cold_aisle_c.toFixed(1) + '°C', { 'class': 'gauge-cap' });
    text(g, 136, 134, '冷冻水温差 ' + d.chw_delta_t.toFixed(1) + '°C', { 'class': 'gauge-cap' });

    $('#gauge-racks').textContent = '在架 ' + d.installed_racks + ' / ' + SITE.totalRacks + ' 柜 · ' + d.date;
    $('#gauge-load').textContent = 'IT 负载 ' + d.it_load_kw.toFixed(1) + ' kW';
    $('#gauge').setAttribute('data-range', String(m.n));
    $('#gauge').setAttribute('aria-label',
      '机柜上架率 ' + occ.toFixed(1) + '%，当前负载率 ' + loadRate.toFixed(1) + '%（' + d.date + '）');
  }

  // ---------- 散点：湿球温度 × PUE ----------
  var SCAT = { W: 340, H: 176, L: 36, R: 8, T: 8, B: 26 };

  function renderScatter(m) {
    var W = SCAT.W, H = SCAT.H, L = SCAT.L, R = SCAT.R, T = SCAT.T, B = SCAT.B;
    var PW = W - L - R, PH = H - T - B;
    var x0 = TH.scatterWbMin, x1 = TH.scatterWbMax, y0 = TH.pueAxisMin, y1 = TH.pueAxisMax;
    function x(w) { return L + (w - x0) / (x1 - x0) * PW; }
    function y(p) { return T + (y1 - p) / (y1 - y0) * PH; }
    var g = $('#scatter-body');
    clear(g);

    // 自然冷却候选区（湿球 < 14°C）
    svg('rect', {
      'data-testid': 'natural-zone', 'data-upper': String(TH.wetbulbNaturalMax),
      x: L, y: T, width: (x(TH.wetbulbNaturalMax) - L).toFixed(1), height: PH,
      fill: 'var(--c-naturalZone)', opacity: '.8'
    }, g);
    [1.3, 1.4, 1.5, 1.6, 1.7, 1.8].forEach(function (p) {
      svg('line', { x1: L, x2: W - R, y1: y(p), y2: y(p), stroke: 'var(--c-grid)', 'stroke-width': '1' }, g);
      text(g, L - 5, y(p) + 3, p.toFixed(1), { 'text-anchor': 'end', 'class': 'tick-label' });
    });
    [8, 10, 12, 14].forEach(function (w) {
      svg('line', { x1: x(w), x2: x(w), y1: T, y2: T + PH, stroke: 'var(--c-grid)', 'stroke-width': '1' }, g);
      text(g, x(w), H - 8, String(w), { 'text-anchor': 'middle', 'class': 'tick-label' });
    });
    svg('line', {
      'data-testid': 'wb-thresh-line', 'data-upper': String(TH.wetbulbNaturalMax),
      x1: x(TH.wetbulbNaturalMax), x2: x(TH.wetbulbNaturalMax), y1: T, y2: T + PH,
      stroke: 'var(--c-anomaly)', 'stroke-width': '1.2', 'stroke-dasharray': '4 3', opacity: '.8'
    }, g);
    text(g, L + 4, T + 12, '湿球 °C', { 'class': 'axis-label' });
    text(g, W - R - 2, T + 12, 'PUE', { 'text-anchor': 'end', 'class': 'axis-label' });

    // 异常日参考线（PUE = 1.55）
    svg('line', {
      x1: L, x2: W - R, y1: y(TH.pueAnomaly), y2: y(TH.pueAnomaly),
      stroke: 'var(--c-anomaly)', 'stroke-width': '1', 'stroke-dasharray': '2 3', opacity: '.45'
    }, g);

    m.vs.forEach(function (d) {
      var anom = d.pue > TH.pueAnomaly;
      var pt = svg('circle', {
        'data-testid': 'scatter-pt', 'data-date': d.date,
        'data-wb': String(d.wetbulb_c), 'data-pue': String(d.pue),
        'data-nat': String(d.natural_hours),
        cx: x(d.wetbulb_c).toFixed(1), cy: y(d.pue).toFixed(1), r: anom ? '5.4' : '3.7',
        fill: d.natural_hours > 0 ? 'var(--c-natural)' : 'var(--c-inkFaint)',
        stroke: anom ? 'var(--c-anomaly)' : '#FFFFFF', 'stroke-width': anom ? '1.6' : '1',
        opacity: '.92', style: 'cursor:pointer'
      }, g);
      pt.addEventListener('click', function () { selectDay(d.date); });
    });

    $('#scatter-chart').setAttribute('data-range', String(m.n));
    $('#scatter-sub').textContent = '近 ' + m.n + ' 天 · ' + m.vs.length + ' 个有效日';
    $('#scatter-note').textContent =
      '自然冷却可用 ' + grouped(m.nat) + ' h（湿球<14°C 且冷机停机）· 仅湿球达标 ' + grouped(m.wbh) + ' h';
    $('#scatter-chart').setAttribute('aria-label',
      '湿球温度与 PUE 散点图，' + m.vs.length + ' 个有效日，自然冷却可用 ' + m.nat + ' 小时');
  }

  // ---------- 当日明细条 + 异常日列表 ----------
  function fmtField(f, v) {
    if (v === null || v === undefined) return '–';
    if (f === 'pue') return Number(v).toFixed(3);
    if (f === 'natural_hours') return String(v);
    if (/kwh$/.test(f)) return grouped(v);
    return Number(v).toFixed(1);
  }

  function renderDayStrip(d) {
    var rows = $('#day-rows');
    rows.innerHTML = '';
    var badge = $('#day-badge');
    $('#day-date').textContent = d.date;
    badge.className = 'pill';
    if (d.missing) {
      badge.textContent = '缺测 · 不计入均值';
      badge.classList.add('miss');
    } else if (d.pue > TH.pueAnomaly) {
      badge.textContent = '异常 · PUE ' + d.pue.toFixed(3);
      badge.classList.add('warn');
    } else {
      badge.textContent = '正常 · PUE ' + d.pue.toFixed(3);
    }
    DETAIL.forEach(function (f) {
      var v = d[f];
      var li = document.createElement('li');
      li.setAttribute('data-field', f);
      li.setAttribute('data-value', (v === null || v === undefined) ? '' : String(v));
      if (f === 'pue' && !d.missing && v > TH.pueAnomaly) li.className = 'is-anom';
      var cap = document.createElement('span');
      cap.textContent = LABELS[f] || f;
      var val = document.createElement('b');
      val.textContent = fmtField(f, v);
      li.appendChild(cap); li.appendChild(val);
      rows.appendChild(li);
    });
    $('#aria-live').textContent = '已选 ' + d.date + '，' +
      (d.missing ? '缺测日，不计入均值' : 'PUE ' + d.pue.toFixed(3) + '，' + (d.pue > TH.pueAnomaly ? '异常日' : '正常日'));
  }

  function renderAnomalies(m) {
    var ul = $('#anomaly-list');
    ul.innerHTML = '';
    if (!m.over.length) {
      var none = document.createElement('li');
      none.className = 'none';
      none.textContent = '窗口内无异常日';
      ul.appendChild(none);
      return;
    }
    m.over.forEach(function (d) {
      var li = document.createElement('li');
      li.setAttribute('data-testid', 'anom-item');
      li.setAttribute('data-date', d.date);
      li.setAttribute('data-pue', String(d.pue));
      li.textContent = md(d.date) + ' · ' + d.pue.toFixed(2);
      li.title = d.date + ' PUE ' + d.pue.toFixed(3) + '（点击查看当日明细）';
      li.addEventListener('click', function () { selectDay(d.date); });
      ul.appendChild(li);
    });
  }

  // ---------- 交互 ----------
  function refreshSelection() {
    $$('#chart [data-testid="day"]').forEach(function (r) {
      r.setAttribute('data-selected', r.getAttribute('data-date') === state.activeDay ? '1' : '0');
    });
    var d = dayByDate(state.activeDay);
    if (d) renderDayStrip(d);
  }

  function selectDay(ds) {
    var d = dayByDate(ds);
    if (!d) return;
    state.activeDay = ds;
    refreshSelection();
  }

  function lastValidInWindow(n) {
    var vs = windowDays(n).filter(isValid);
    return vs.length ? vs[vs.length - 1].date : DATA.days[DATA.days.length - 1].date;
  }

  function setRange(n) {
    n = Number(n) === 30 ? 30 : 7;
    state.range = n;
    var app = $('#app');
    if (app) app.setAttribute('data-range', String(n));
    $$('.range-btn').forEach(function (b) {
      b.setAttribute('aria-pressed', b.getAttribute('data-range') === String(n) ? 'true' : 'false');
    });
    var m = computeModel(n);
    renderTiles(m);
    renderLine(m);
    renderStack(m);
    renderGauge(m);
    renderScatter(m);
    renderAnomalies(m);
    if (!state.activeDay || state.activeDay < m.ds[0].date) state.activeDay = m.vs[m.vs.length - 1].date;
    refreshSelection();
    hideTooltip();
  }

  function moveActive(step) {
    var m = computeModel(state.range);
    var idx = -1;
    for (var i = 0; i < m.ds.length; i++) { if (m.ds[i].date === state.activeDay) { idx = i; break; } }
    if (idx < 0) idx = m.ds.length - 1;
    var j = idx + step;
    while (j >= 0 && j < m.ds.length && !isValid(m.ds[j])) j += step;  // 跳过缺测日
    if (j < 0 || j >= m.ds.length) return;
    selectDay(m.ds[j].date);
  }

  // ---------- 对外 API ----------
  function getState() {
    var m = computeModel(state.range);
    var act = dayByDate(state.activeDay);
    return {
      ready: state.ready,
      range: state.range,
      chartType: 'line',
      chartTypes: ['line', 'stacked', 'donut', 'scatter'],
      avgPue: rnd(m.weighted, 3),
      naiveAvgPue: rnd(m.naive, 3),
      maxPueDate: m.peak.date,
      maxPue: rnd(m.peak.pue, 3),
      coolingShare: rnd(m.coolingShare, 1),
      naturalHours: m.nat,
      wetbulbHours: m.wbh,
      overDays: m.over.length,
      validDays: m.vs.length,
      totalDays: m.ds.length,
      missingDays: m.missing,
      anomalies: m.over.map(function (d) { return d.date; }),
      activeDay: state.activeDay,
      activeMissing: !!(act && act.missing),
      totals: { it: m.it, cooling: m.cool, loss: m.loss, total: m.tot },
      mwh: { it: rnd(m.it / 1000, 3), cooling: rnd(m.cool / 1000, 3), loss: rnd(m.loss / 1000, 3), total: rnd(m.tot / 1000, 3) },
      occupancy: m.last.rack_occupancy_pct,
      installedRacks: m.last.installed_racks,
      itLoadKw: m.last.it_load_kw,
      itCapacityKw: SITE.itCapacityKw,
      loadRate: rnd(m.last.it_load_kw / SITE.itCapacityKw * 100, 1),
      unit: 'kWh'
    };
  }

  window.Dashboard = {
    setRange: setRange,
    selectDay: selectDay,
    getState: getState,
    threshold: TH,
    state: state
  };

  // ---------- 事件绑定 ----------
  $$('.range-btn').forEach(function (b) {
    b.addEventListener('click', function () { setRange(b.getAttribute('data-range')); });
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowLeft') { e.preventDefault(); moveActive(-1); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); moveActive(1); }
  });
  var chartSvg = $('#chart');
  chartSvg.addEventListener('mouseleave', hideTooltip);

  // ---------- 初始化 ----------
  state.activeDay = lastValidInWindow(7);
  setRange(7);
  state.ready = true;
})();
