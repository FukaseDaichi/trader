/* AI株トレーダー、育ててみた（そして勝てなかった）
   各スライドは init(kit) で要素を置き、render(t) は t だけから状態を決める。stops が停止点（秒）。 */
const { seg, eo, ei, eio, eob, lerp, TextFx } = kit;

// 共通の小道具 ---------------------------------------------------------------
const ground = () => { const g = kit.h('<div class="ground"></div>'); kit.stage.append(g); return g; };
const fade = (st, t, a, dx = 30, d = 0.5) => {
  const o = eo(seg(t, a, a + d));
  st.opacity = o;
  st.transform = 'translateX(' + lerp(dx, 0, o) + 'px)';
  return o;
};
const rise = (st, t, a, dy = 26, d = 0.6) => {
  const o = eo(seg(t, a, a + d));
  st.opacity = o;
  st.transform = 'translateY(' + lerp(dy, 0, o) + 'px)';
  return o;
};
const head = (g, eyebrow, title, size = 60, width = 1640) => {
  const w = kit.h('<div class="words" style="left:140px;top:80px;width:' + width + 'px;gap:14px">' +
    '<p class="eyebrow"></p><h2 class="line" style="font-size:' + size + 'px"></h2></div>');
  w.children[0].textContent = eyebrow;
  w.children[1].textContent = title;
  g.append(w);
  return w.style;
};
const text = (g, cls, style, str) => {
  const w = kit.h('<div class="words" style="' + style + '"><p class="' + cls + '" style="font-size:inherit;font-weight:inherit"></p></div>');
  // クラスの既定サイズを包みに移し、呼び出し側が包みの style で上書きできるようにする
  const size = /\bline\b/.test(cls) ? 84 : /\bsub\b/.test(cls) ? 38 : /\beyebrow\b/.test(cls) ? 30 : 0;
  if (size) w.style.fontSize = size + 'px';
  if (/\b(line|eyebrow)\b/.test(cls)) w.style.fontWeight = 700;
  w.firstChild.textContent = str;
  g.append(w);
  return w;
};
const dotGrid = (g, o) => {
  const els = [];
  for (let i = 0; i < o.n; i++) {
    const x = o.left + (i % o.cols) * o.pitch, y = o.top + Math.floor(i / o.cols) * o.pitch;
    const d = kit.h('<div style="position:absolute;left:' + x + 'px;top:' + y + 'px;width:' + o.size + 'px;height:' + o.size +
      'px;box-sizing:border-box;border-radius:50%;border:5px solid var(--main);background:var(--main)"></div>');
    g.append(d);
    els.push(d.style);
  }
  return els;
};
const FAINT = 'color-mix(in srgb, var(--second) 28%, var(--ground))';

// 1. はじめに ---------------------------------------------------------------
kit.slide('cover', {
  title: 'はじめに',
  stops: [2.0, 4.6],
  init(kit) {
    const g = ground();
    const w = kit.h('<div class="words" style="left:140px;top:290px;width:1040px;gap:26px">' +
      '<p class="eyebrow">社内共有 ・ 個人開発のふりかえり</p>' +
      '<h1 class="line big">AI株トレーダー</h1>' +
      '<p class="sub">毎朝、上がりそうな日本株を LINE で教えてくれる。<br>……はずだった</p></div>');
    g.append(w);
    this.eye = w.children[0].style; this.name = w.children[1]; this.sub = w.children[2].style;
    const bub = 'margin:0;background:#FFFFFF;color:#111111;border-radius:6px 28px 28px 28px;box-shadow:0 2px 4px rgba(0,0,0,.08)';
    const ph = kit.h('<div style="position:absolute;left:1270px;top:150px;width:510px;height:780px;box-sizing:border-box;border-radius:56px;border:12px solid #1E1E1E;background:#8CABD9;overflow:hidden;box-shadow:0 24px 50px rgba(0,0,0,.18)">' +
      '<div style="height:96px;background:#06C755;color:#FFFFFF;display:flex;align-items:center;gap:16px;padding:0 28px;font-size:32px;font-weight:700">' +
      '<span style="font-size:36px">‹</span><span>AI株トレーダー</span></div>' +
      '<p style="margin:22px auto 0;width:max-content;padding:4px 18px;border-radius:999px;background:rgba(0,0,0,.18);color:#FFFFFF;font-size:22px">今日 7:00</p>' +
      '<div style="margin:22px 0 0 96px;display:flex;flex-direction:column;gap:20px;align-items:flex-start">' +
      '<p style="' + bub + ';padding:18px 24px;font-size:30px;line-height:1.4">おはよう！<br>今日の「買い」は…</p>' +
      '<p style="' + bub + ';padding:6px 34px;font-size:116px;font-weight:700;line-height:1.3;color:#F24B4B">なし</p>' +
      '<p style="' + bub + ';padding:14px 22px;font-size:26px">（12月8日から、ずっと）</p></div>' +
      '<div style="position:absolute;left:22px;top:176px;width:60px;height:60px;border-radius:50%;background:#06C755;color:#FFFFFF;display:flex;align-items:center;justify-content:center;font-size:24px;font-weight:700">AI</div>' +
      '<div style="position:absolute;left:0;right:0;bottom:0;height:84px;background:#FFFFFF;display:flex;align-items:center;padding:0 24px"><div style="flex:1;height:48px;border-radius:24px;background:#F0F1F4"></div></div></div>');
    g.append(ph);
    this.ph = ph.style;
    this.b = [...ph.children[2].children].map(e => e.style);
  },
  render(t) {
    const T = t + 0.6;
    this.eye.opacity = eo(seg(T, 0, 0.5));
    TextFx.fadeFromRight(this.name, T, 0.05, { dx: 30 });
    fade(this.sub, T, 0.7, 26, 0.6);
    rise(this.ph, t, 0.5, 40, 0.8);
    fade(this.b[0], t, 2.3, 20);
    const p = seg(t, 3.1, 3.6);
    this.b[1].opacity = eo(p);
    this.b[1].transform = 'scale(' + (0.6 + 0.4 * eob(p, 1.7)) + ')';
    this.b[1].transformOrigin = '0 50%';
    fade(this.b[2], t, 3.9, 20);
  },
});

// 2. ねらい -----------------------------------------------------------------
const AIM = [
  ['ねらう', '約1週間で上がる株', 'これから5営業日のうちに値上がりしそうな日本株'],
  ['教えてもらう', '朝の LINE 1通', '取引が始まる前に届く。多くても5銘柄まで'],
  ['出口も決める', '利確・損切り・期限', '「ここで売る」を買う前に3つ決めておく'],
];
kit.slide('aim', {
  title: 'ねらい',
  stops: [1.6, 4.6, 6.2],
  init(kit) {
    const g = ground();
    this.head = head(g, 'ねらい', '上がる株を毎朝教えてもらって、爆益！', 68);
    this.cards = AIM.map(([a, b, c], i) => {
      const p = kit.h('<div class="panel" style="left:' + (140 + i * 560) + 'px;top:320px;width:520px;height:320px;display:flex;flex-direction:column;gap:18px">' +
        '<p class="eyebrow" style="margin:0"></p><p style="margin:0;font-size:46px;font-weight:700;line-height:1.3"></p><p class="sub" style="margin:0;font-size:30px"></p></div>');
      p.children[0].textContent = a; p.children[1].textContent = b; p.children[2].textContent = c;
      g.append(p);
      return p.style;
    });
    this.n1 = text(g, 'sub', 'left:140px;top:720px;width:1640px', 'いまは自分で売買して様子を見る。').style;
    const d = kit.h('<div class="words" style="left:140px;top:800px;width:1640px;gap:6px">' +
      '<p class="eyebrow">でっかい夢</p><p class="line acc" style="font-size:76px">最終的には、売り買いまで完全自動化！</p></div>');
    g.append(d);
    this.n2 = d.style;
  },
  render(t) {
    fade(this.head, t, 0, 30, 0.6);
    this.cards.forEach((s, i) => {
      const o = seg(t, 1.9 + i * 0.7, 2.5 + i * 0.7);
      s.opacity = eo(o);
      s.transform = 'translateY(' + lerp(30, 0, eob(o, 1.5)) + 'px)';
    });
    fade(this.n1, t, 4.8, 24);
    fade(this.n2, t, 5.4, 24);
  },
});

// 3. 野球チーム -------------------------------------------------------------
const TEAM = [
  ['スカウト', 'スカウト', '良さそうな会社を見つけて、2軍に入れる'],
  ['選抜', '1軍選抜', '毎日採点して、2軍と入れ替え'],
  ['AI', 'AI（予想）', '過去の結果から「この株、上がりそう？」を考える'],
  ['審判', '審判', '本当に勝てそうか判断。まぐれっぽければ強制ではじく'],
  ['LINE', 'LINEで通知', '本当に良さそうなら、LINE で知らせる'],
  ['採点', '答え合わせ', '毎日記録して、土曜に「どうだったか」採点する'],
];
kit.slide('team', {
  title: '野球チーム',
  stops: [1.8, 5.6, 9.4, 10.6],
  init(kit) {
    const g = ground();
    this.head = head(g, '仕組み', '野球チームだと思ってください', 64, 1000);
    this.ring = parts.ring(kit, { cx: 540, cy: 640, r: 270, labels: TEAM.map(r => r[0]) });
    this.ring.root.querySelectorAll('.ring-node').forEach(n => { if (n.textContent.length > 2) n.style.fontSize = '38px'; });
    g.append(this.ring.root);
    this.rows = TEAM.map(([, name, desc], i) => {
      const w = kit.h('<div class="words" style="left:1000px;top:' + (220 + i * 120) + 'px;width:860px;gap:4px">' +
        '<p style="font-size:40px;font-weight:700"></p><p class="sub" style="font-size:30px"></p></div>');
      w.children[0].textContent = '①②③④⑤⑥'[i] + ' ' + name; w.children[1].textContent = desc;
      g.append(w);
      return w.style;
    });
    this.foot = text(g, 'sub acc', 'left:1000px;top:965px;width:860px', 'これを毎営業日、全自動でぐるぐる回す').style;
    this.foot.fontWeight = 700;
  },
  render(t) {
    fade(this.head, t, 0, 30, 0.6);
    const t0 = 1.8, lap = 7.6, n = TEAM.length;
    const p = Math.min(1, Math.max(0, t - t0) / lap);
    const show = TEAM.map((_, i) => seg(t, 0.3 + i * 0.15, 0.8 + i * 0.15));
    const lit = TEAM.map((_, i) => {
      const d = Math.abs(((p - i / n) % 1 + 1.5) % 1 - 0.5);
      return t > t0 - 0.1 && p < 1 ? Math.max(0, 1 - d * 12) : 0;
    });
    this.ring.set({ draw: eio(seg(t, 0, 1.2)), p, trail: Math.min(0.12, p * 0.5), dot: eo(seg(t, 1.4, 1.8)), show, lit });
    this.rows.forEach((s, i) => {
      const a = t0 + i * lap / n;
      const o = fade(s, t, a, 24);
      const dim = seg(t, a + 1.3, a + 1.8) * (1 - eio(seg(t, 9.6, 10.2)));
      s.opacity = o * lerp(1, 0.6, i === n - 1 ? 0 : dim);
    });
    fade(this.foot, t, 9.8, 24);
  },
});

// 4. ピックアップ（クッション） -----------------------------------------------
const PK = [['① スカウト', false], ['② 1軍選抜', false], ['③ AI（予想）', true], ['④ 審判', true], ['⑤ LINE通知', false], ['⑥ 答え合わせ', false]];
kit.slide('pickup', {
  title: 'ピックアップ',
  stops: [1.8, 3.8],
  init(kit) {
    const g = ground();
    const w = kit.h('<div class="words" style="left:140px;top:200px;width:1640px;gap:20px">' +
      '<p class="eyebrow">ここからは</p>' +
      '<h2 class="line" style="font-size:72px">2つだけピックアップして、お話しします</h2></div>');
    g.append(w);
    this.head = w.style;
    this.boxes = PK.map(([label], i) => {
      const b = kit.h('<div style="position:absolute;left:' + (130 + i * 280) + 'px;top:520px;width:260px;height:150px;box-sizing:border-box;border-radius:20px;border:5px solid var(--main);display:flex;align-items:center;justify-content:center;font-size:34px;font-weight:700"></div>');
      b.textContent = label;
      g.append(b);
      return b.style;
    });
    this.sub = text(g, 'sub', 'left:140px;top:770px;width:1640px', 'キモは AI（予想）と審判。ここが分かれば、だいたい分かる').style;
  },
  render(t) {
    fade(this.head, t, 0, 30, 0.6);
    const pick = eio(seg(t, 2.2, 2.9));
    this.boxes.forEach((s, i) => {
      const o = seg(t, 0.5 + i * 0.15, 1.0 + i * 0.15);
      const on = PK[i][1];
      s.opacity = eo(o) * (on ? 1 : lerp(1, 0.28, pick));
      s.transform = 'translateY(' + (lerp(24, 0, eob(o, 1.5)) - (on ? 26 * pick : 0)) + 'px) scale(' + (on ? 1 + 0.06 * pick : 1) + ')';
      s.background = on && pick > 0.5 ? 'var(--main)' : 'var(--ground)';
      s.color = on && pick > 0.5 ? 'var(--ground)' : 'var(--main)';
    });
    fade(this.sub, t, 3.1, 24);
  },
});

// 5. AI（予想） -------------------------------------------------------------
const AI_IN = ['直近の値動き', '出来高', '移動平均', '為替', '金利', '日経平均・TOPIX'];
const AI_BAR = { left: 140, top: 720, w: 1640, h: 64 };
kit.slide('ai', {
  title: 'AI（予想）',
  stops: [2.0, 5.0, 7.6, 9.2],
  init(kit) {
    const g = ground();
    this.head = head(g, 'ピックアップ① AI（予想）', '今日のチャートを見て、「5営業日で上がる確率」を出す');
    this.l1 = text(g, 'eyebrow', 'left:140px;top:270px;width:700px', 'AIが見るもの（毎日・1銘柄ずつ）').style;
    const ch = kit.h('<div style="position:absolute;left:140px;top:330px;width:640px;display:flex;flex-wrap:wrap;gap:16px">' +
      AI_IN.map(x => '<div class="chip" style="position:relative;font-size:30px">' + x + '</div>').join('') + '</div>');
    g.append(ch);
    this.chips = [...ch.children].map(e => e.style);
    this.l2 = text(g, 'sub', 'left:140px;top:560px;width:700px', 'チャート系34種類 ＋ 世の中の動き11種類').style;
    this.l2.fontSize = '28px';
    const art = kit.h('<svg class="art" viewBox="0 0 1920 1080">' +
      '<path d="M790 440 L 880 440" fill="none" stroke="var(--main)" stroke-width="8" stroke-linecap="round"/>' +
      '<path d="M1070 440 L 1160 440" fill="none" stroke="var(--main)" stroke-width="8" stroke-linecap="round"/></svg>');
    g.append(art);
    this.arrows = [...art.children].map(e => parts.stroke(e));
    const ai = kit.h('<div style="position:absolute;left:885px;top:350px;width:180px;height:180px;border-radius:50%;background:var(--main);color:var(--ground);display:flex;align-items:center;justify-content:center;font-size:68px;font-weight:700">AI</div>');
    g.append(ai);
    this.ai = ai.style;
    const out = kit.h('<div class="panel" style="left:1170px;top:310px;width:630px;height:270px;display:flex;flex-direction:column;gap:6px">' +
      '<p style="margin:0;font-size:30px;font-weight:700">A社が5営業日で上がる確率</p>' +
      '<p class="code" style="margin:0;font-size:130px;font-weight:700;line-height:1.2"></p></div>');
    g.append(out);
    this.out = out.style; this.num = out.children[1];
    const B = AI_BAR, zone = (a, b, bg, label, fg) => '<div style="position:absolute;left:' + a + '%;width:' + (b - a) + '%;top:0;bottom:0;background:' + bg + ';color:' + fg + ';display:flex;align-items:center;justify-content:center;font-size:30px;font-weight:700">' + label + '</div>';
    const bar = kit.h('<div style="position:absolute;left:' + B.left + 'px;top:' + B.top + 'px;width:' + B.w + 'px;height:' + B.h + 'px;border-radius:14px;overflow:hidden">' +
      zone(0, 55, 'color-mix(in srgb, var(--second) 14%, var(--ground))', '見送り', 'var(--second)') +
      zone(55, 70, 'color-mix(in srgb, var(--main) 55%, var(--ground))', 'やや買い', 'var(--ground)') +
      zone(70, 100, 'var(--main)', '買い', 'var(--ground)') + '</div>');
    g.append(bar);
    this.bar = bar.style;
    this.ticks = [55, 70].map(v => {
      const tk = kit.h('<p style="position:absolute;margin:0;left:' + (B.left + B.w * v / 100 - 60) + 'px;top:' + (B.top + B.h + 8) + 'px;width:120px;text-align:center;font-size:28px;font-weight:700">' + v + '%</p>');
      g.append(tk);
      return tk.style;
    });
    const pt = kit.h('<div style="position:absolute;left:0;top:' + (B.top - 56) + 'px;width:0;height:0"><div style="position:absolute;left:-70px;top:-8px;width:140px;text-align:center;font-size:32px;font-weight:700;color:var(--accent)">72%</div>' +
      '<div style="position:absolute;left:-16px;top:34px;border-left:16px solid transparent;border-right:16px solid transparent;border-top:22px solid var(--accent)"></div></div>');
    g.append(pt);
    this.pt = pt.style;
    this.note = text(g, 'sub', 'left:140px;top:' + (B.top + B.h + 60) + 'px;width:1640px', '線の位置は銘柄ごとに自動で調整（多いのは55%と70%）').style;
    this.note.fontSize = '28px';
    const e = kit.h('<div class="words" style="left:140px;top:920px;width:1640px"><p class="line acc" style="font-size:48px">でも、これだけでは通知しない。次は審判へ</p></div>');
    g.append(e);
    this.end = e.style;
  },
  render(t) {
    fade(this.head, t, 0, 30, 0.6);
    this.l1.opacity = eo(seg(t, 0.4, 0.9));
    this.chips.forEach((s, i) => {
      const o = seg(t, 0.6 + i * 0.12, 1.0 + i * 0.12);
      s.opacity = eo(o);
      s.transform = 'scale(' + (0.7 + 0.3 * eob(o, 1.6)) + ')';
    });
    this.l2.opacity = eo(seg(t, 1.3, 1.8));
    const a = seg(t, 1.0, 1.6);
    this.ai.opacity = eo(a);
    this.ai.transform = 'scale(' + (0.6 + 0.4 * eob(a, 1.7)) + ')';
    this.arrows[0].set({ draw: eio(seg(t, 2.2, 2.8)) });
    this.arrows[1].set({ draw: eio(seg(t, 2.9, 3.5)) });
    rise(this.out, t, 3.3);
    this.num.textContent = Math.round(72 * eio(seg(t, 3.7, 4.8))) + '%';
    this.bar.opacity = eo(seg(t, 5.2, 5.8));
    this.ticks.forEach(s => { s.opacity = eo(seg(t, 5.5, 6.0)); });
    this.pt.opacity = eo(seg(t, 5.9, 6.3));
    this.pt.transform = 'translateX(' + (AI_BAR.left + AI_BAR.w * 0.72 * eio(seg(t, 5.9, 7.0))) + 'px)';
    this.note.opacity = eo(seg(t, 6.9, 7.4));
    fade(this.end, t, 8.0, 30, 0.7);
  },
});

// 6. 審判①：AIの成績表 ------------------------------------------------------
const GT_LINES = ['手数料を引いて年3%以上', '途中の下落は25%以内', '売買10回以上', 'まぐれでなく実力（次へ）'];
kit.slide('gate', {
  title: '審判',
  stops: [2.4, 5.8, 8.2],
  init(kit) {
    const g = ground();
    this.head = head(g, 'ピックアップ② 審判', '審判が見るのは、株じゃなくて「AIの成績表」');
    const bub = (top, h, who, say, accent) => {
      const b = kit.h('<div class="panel" style="left:140px;top:' + top + 'px;width:720px;height:' + h + 'px;display:flex;flex-direction:column;gap:10px' + (accent ? ';border-color:var(--accent);border-width:5px' : '') + '">' +
        '<p class="eyebrow" style="margin:0' + (accent ? ';color:var(--accent)' : '') + '"></p><p style="margin:0;font-size:42px;font-weight:700;line-height:1.4"></p></div>');
      b.children[0].textContent = who; b.children[1].textContent = say;
      g.append(b);
      return b.style;
    };
    this.b1 = bub(290, 170, 'AI', '「A社、上がる！ 確率72%」', false);
    this.b2 = bub(490, 250, '審判', '「そのAI、A社でここ60日、本当に当ててきたの？」', true);
    const r = kit.rng(7);
    let bars = '';
    for (let i = 0; i < 60; i++) {
      const v = (r() - 0.47) * 2, hgt = Math.max(6, Math.abs(v) * 90);
      bars += '<div class="gate-bar" style="position:absolute;left:' + (i * 13) + 'px;' + (v >= 0 ? 'bottom:100px' : 'top:100px') + ';width:9px;height:' + hgt + 'px;border-radius:3px;background:' + (v >= 0 ? 'var(--accent)' : 'var(--main)') + ';transform-origin:50% ' + (v >= 0 ? '100%' : '0') + '"></div>';
    }
    const p = kit.h('<div class="panel" style="left:940px;top:290px;width:860px;height:450px;display:flex;flex-direction:column;gap:18px">' +
      '<p style="margin:0;font-size:32px;font-weight:700">A社についての「AIの成績表」（直近約60日）</p>' +
      '<div style="position:relative;height:200px;width:780px"><div style="position:absolute;left:0;right:0;top:99px;height:2px;background:color-mix(in srgb, var(--second) 40%, transparent)"></div>' + bars + '</div>' +
      '<p class="sub" style="margin:0;font-size:28px">AIの言うとおりに売買したつもりで、毎日の損益をつける（赤＝儲け、紺＝損。手数料込み）</p></div>');
    g.append(p);
    this.panel = p.style;
    this.bars = [...p.querySelectorAll('.gate-bar')].map(e => e.style);
    this.psub = p.children[2].style;
    this.ll = text(g, 'eyebrow', 'left:140px;top:790px;width:800px', '合格ライン（ぜんぶ満たしたら通知OK）').style;
    const row = kit.h('<div style="position:absolute;left:140px;top:850px;width:1700px;display:flex;gap:18px">' +
      GT_LINES.map((x, i) => '<div class="chip" style="position:relative;font-size:30px' + (i === 3 ? ';background:var(--accent)' : '') + '">' + x + '</div>').join('') + '</div>');
    g.append(row);
    this.lines = [...row.children].map(e => e.style);
    this.note = text(g, 'sub', 'left:1040px;top:990px;width:760px', '※ A社とグラフ・数字は説明用の例です').style;
    this.note.fontSize = '24px'; this.note.textAlign = 'right';
  },
  render(t) {
    fade(this.head, t, 0, 30, 0.6);
    rise(this.b1, t, 0.6);
    rise(this.b2, t, 1.5);
    rise(this.panel, t, 2.7);
    this.bars.forEach((s, i) => { s.transform = 'scaleY(' + eo(seg(t, 3.3 + i * 0.025, 3.7 + i * 0.025)) + ')'; });
    this.psub.opacity = eo(seg(t, 5.0, 5.6));
    this.note.opacity = eo(seg(t, 5.0, 5.6)) * 0.8;
    this.ll.opacity = eo(seg(t, 6.0, 6.5));
    this.lines.forEach((s, i) => {
      const o = seg(t, 6.3 + i * 0.4, 6.8 + i * 0.4);
      s.opacity = eo(o);
      s.transform = 'translateY(' + lerp(20, 0, eob(o, 1.5)) + 'px)';
    });
  },
});

// 7. 審判②：まぐれチェック --------------------------------------------------
const LK_VAL = [3, -2, 1, 4, -3, 2, -1, -2, 5, 1, -2, 1];
const LK_ROWS = [[0, 3, 8, 8, 1, 5, 9, 2, 11, 3, 6, 0], [4, 2, 5, 7, 0, 9, 10, 3, 1, 11, 6, 8], [4, 4, 7, 1, 10, 6, 2, 4, 7, 11, 1, 9]];
const LK_PCT = 0.62;
kit.slide('luck', {
  title: 'まぐれチェック',
  stops: [2.2, 6.0, 9.0, 10.6],
  init(kit) {
    const g = ground();
    this.head = head(g, 'ピックアップ② 審判（つづき）', 'まぐれ？ 実力？ を「2000回のくじ引き」で確かめる');
    const blocks = (top, idx, h) => idx.map((k, i) => {
      const pos = LK_VAL[k] > 0;
      const b = kit.h('<div style="position:absolute;left:' + (140 + i * 112) + 'px;top:' + top + 'px;width:100px;height:' + h + 'px;border-radius:10px;display:flex;align-items:center;justify-content:center;font-size:30px;font-weight:700;color:var(--ground);background:' + (pos ? 'var(--accent)' : 'var(--main)') + '">' + (pos ? '＋' : '−') + '</div>');
      g.append(b);
      return b.style;
    });
    this.l0 = text(g, 'eyebrow', 'left:140px;top:262px;width:1300px', '本物の成績表：60日を5日ずつ、12個の束に分ける').style;
    this.orig = blocks(312, LK_VAL.map((_, i) => i), 60);
    this.l1 = text(g, 'eyebrow', 'left:140px;top:408px;width:1300px', '束をくじ引きで選び直して「もしもの60日」を作る').style;
    this.rows = LK_ROWS.map((idx, r) => {
      const sum = idx.reduce((a, k) => a + LK_VAL[k], 0);
      const res = text(g, '', 'left:1500px;top:' + (462 + r * 72) + 'px;width:320px', sum > 0 ? '→ プラス' : '→ マイナス');
      res.style.fontSize = '34px'; res.style.fontWeight = 700; res.style.lineHeight = '52px';
      return { bs: blocks(460 + r * 72, idx, 52), res: res.style };
    });
    this.more = text(g, '', 'left:140px;top:680px;width:1300px', '……これを2000回くり返す').style;
    this.more.fontSize = '34px'; this.more.fontWeight = 700;
    this.l2 = text(g, 'eyebrow', 'left:140px;top:770px;width:1300px', '2000回のうち、プラスだった割合').style;
    const tr = kit.h('<div style="position:absolute;left:140px;top:826px;width:1200px;height:60px;border-radius:14px;background:color-mix(in srgb, var(--second) 12%, transparent)">' +
      '<div style="position:absolute;inset:0;width:' + (LK_PCT * 100) + '%;border-radius:14px;background:var(--main);transform-origin:0 50%"></div>' +
      '<div style="position:absolute;left:90%;top:-14px;bottom:-14px;width:6px;background:var(--accent)"></div>' +
      '<p style="position:absolute;margin:0;left:calc(90% - 130px);top:-56px;width:260px;text-align:center;font-size:28px;font-weight:700;color:var(--accent)">合格ライン 90%</p></div>');
    g.append(tr);
    this.tr = tr.style; this.fill = tr.children[0].style;
    this.val = kit.h('<p style="position:absolute;margin:0;left:1370px;top:826px;width:460px;font-size:34px;font-weight:700;line-height:60px"></p>');
    g.append(this.val);
    const e = kit.h('<div class="words" style="left:140px;top:930px;width:1700px"><p class="line acc" style="font-size:40px">9割以上プラスなら「実力」と認めて LINE へ。届かなければ、AIが強気でも止める</p></div>');
    g.append(e);
    this.end = e.style;
    this.note = text(g, 'sub', 'left:1340px;top:262px;width:460px', '※ 数字は説明用の例です').style;
    this.note.fontSize = '24px'; this.note.textAlign = 'right';
  },
  render(t) {
    fade(this.head, t, 0, 30, 0.6);
    this.l0.opacity = eo(seg(t, 0.5, 1.0));
    this.note.opacity = eo(seg(t, 0.5, 1.0)) * 0.8;
    this.orig.forEach((s, i) => {
      const o = seg(t, 0.8 + i * 0.07, 1.2 + i * 0.07);
      s.opacity = eo(o);
      s.transform = 'scale(' + (0.6 + 0.4 * eob(o, 1.6)) + ')';
    });
    this.l1.opacity = eo(seg(t, 2.4, 2.9));
    this.rows.forEach((R, r) => {
      const a = 2.8 + r * 0.9;
      R.bs.forEach((s, i) => {
        const o = seg(t, a + i * 0.04, a + 0.3 + i * 0.04);
        s.opacity = eo(o);
        s.transform = 'translateY(' + lerp(-24, 0, eo(o)) + 'px)';
      });
      R.res.opacity = eo(seg(t, a + 0.6, a + 0.9));
    });
    fade(this.more, t, 5.4, 20);
    this.l2.opacity = eo(seg(t, 6.2, 6.7));
    this.tr.opacity = eo(seg(t, 6.4, 6.9));
    const f = eio(seg(t, 6.9, 8.2));
    this.fill.transform = 'scaleX(' + f + ')';
    this.val.textContent = Math.round(LK_PCT * 100 * f) + '%' + (t >= 8.3 ? ' → 届かず「見送り」' : '');
    this.val.style.opacity = eo(seg(t, 6.9, 7.2));
    fade(this.end, t, 9.4, 30, 0.7);
  },
});

// 結果の前のクッション -------------------------------------------------------
kit.slide('cushion', {
  title: '結果はどうなった？',
  stops: [1.8, 4.2],
  init(kit) {
    const g = ground();
    const w = kit.h('<div class="words" style="left:140px;top:210px;width:1640px;gap:30px">' +
      '<p class="eyebrow">仕組みは分かった</p>' +
      '<h2 class="line big">で、結果はどうなった？</h2>' +
      '<div style="height:10px;width:560px;border-radius:5px;background:var(--accent);transform-origin:0 50%"></div>' +
      '<p class="sub">最初のころは、毎朝 LINE に「買い」が届いていた。<br>わくわくしながら、楽しく見ていた</p></div>');
    g.append(w);
    const c = kit.h('<div style="position:absolute;left:140px;top:720px;width:900px;height:200px;box-sizing:border-box;border-radius:28px;background:#8CABD9;display:flex;align-items:center;gap:22px;padding:0 36px;box-shadow:0 18px 40px rgba(0,0,0,.10)">' +
      '<div style="flex:none;width:76px;height:76px;border-radius:50%;background:#06C755;color:#FFFFFF;display:flex;align-items:center;justify-content:center;font-size:30px;font-weight:700">AI</div>' +
      '<p style="margin:0;padding:22px 30px;background:#FFFFFF;color:#111111;border-radius:6px 30px 30px 30px;font-size:40px;font-weight:700">おはよう！今日の「買い」は 3銘柄</p></div>');
    g.append(c);
    this.chat = c.style;
    this.eye = w.children[0].style; this.name = w.children[1]; this.ul = w.children[2].style; this.sub = w.children[3].style;
  },
  render(t) {
    this.eye.opacity = eo(seg(t, 0, 0.5));
    TextFx.fadeFromRight(this.name, t, 0.3, { dx: 30 });
    this.ul.transform = 'scaleX(' + eio(seg(t, 0.9, 1.6)) + ')';
    fade(this.sub, t, 2.2, 24, 0.6);
    rise(this.chat, t, 3.2, 30, 0.7);
  },
});

// 結果①：通知がゼロに ---------------------------------------------------------
const RS_CHAT = [
  ['最初のころ：買いも売りも届いていた', ['買い：3銘柄', '売り：1銘柄', '買い：2銘柄'], false],
  ['12月8日〜：学習するにつれて……', ['買い：なし', '買い：なし', '買い：なし'], true],
];
kit.slide('result', {
  title: '通知がゼロに',
  stops: [2.8, 5.6, 7.0],
  init(kit) {
    const g = ground();
    this.head = head(g, '結果', '最初は来ていた通知が、12月8日から「買い」ゼロに！');
    this.panels = RS_CHAT.map(([label, msgs, zero], i) => {
      const left = 140 + i * 900;
      const l = text(g, 'eyebrow', 'left:' + left + 'px;top:270px;width:760px', label).style;
      const p = kit.h('<div style="position:absolute;left:' + left + 'px;top:330px;width:740px;height:420px;box-sizing:border-box;border-radius:28px;background:#8CABD9;padding:34px 36px;display:flex;flex-direction:column;gap:24px;align-items:flex-start;box-shadow:0 18px 40px rgba(0,0,0,.10)"></div>');
      const bs = msgs.map(m => {
        const b = kit.h('<p style="margin:0;padding:18px 30px;background:#FFFFFF;border-radius:6px 30px 30px 30px;font-size:40px;font-weight:700;color:' + (zero ? '#F24B4B' : '#111111') + '"></p>');
        b.textContent = m;
        p.append(b);
        return b.style;
      });
      g.append(p);
      return { l, p: p.style, bs };
    });
    this.arrow = text(g, 'line', 'left:900px;top:480px;width:120px', '→').style;
    this.why = text(g, 'line acc', 'left:140px;top:800px;width:1640px', '⇒ なぜ？？').style;
    this.why.fontSize = '120px';
    this.note = text(g, 'sub', 'left:1040px;top:980px;width:740px', '※ 吹き出しの銘柄数はイメージです').style;
    this.note.fontSize = '24px'; this.note.textAlign = 'right';
  },
  render(t) {
    fade(this.head, t, 0, 30, 0.6);
    this.panels.forEach((P, i) => {
      const a = i === 0 ? 0.6 : 3.4;
      P.l.opacity = eo(seg(t, a, a + 0.5));
      rise(P.p, t, a);
      P.bs.forEach((s, k) => {
        const o = seg(t, a + 0.5 + k * 0.45, a + 0.95 + k * 0.45);
        s.opacity = eo(o);
        s.transform = 'scale(' + (0.7 + 0.3 * eob(o, 1.6)) + ')';
        s.transformOrigin = '0 50%';
      });
    });
    this.arrow.opacity = eo(seg(t, 3.0, 3.5));
    this.note.opacity = eo(seg(t, 2.2, 2.7)) * 0.8;
    const w = seg(t, 6.0, 6.6);
    this.why.opacity = eo(w);
    this.why.transform = 'scale(' + (0.7 + 0.3 * eob(w, 1.8)) + ')';
    this.why.transformOrigin = '0 50%';
  },
});

// 結果②：成績 -----------------------------------------------------------------
kit.slide('score', {
  title: '成績',
  stops: [1.8, 5.4, 7.4],
  init(kit) {
    const g = ground();
    this.head = head(g, '調べてみると', '通知が来ていたころの「買い」も、ほぼトントンだった');
    this.l0 = text(g, 'eyebrow', 'left:140px;top:270px;width:1640px', 'これまでの「買い」約250回の成績（5営業日後）').style;
    const lab = (top, html) => { const w = kit.h('<div class="words" style="left:140px;top:' + top + 'px;width:1640px"><p style="font-size:36px">' + html + '</p></div>'); g.append(w); return w.style; };
    this.wl = lab(340, '勝率 <b>51%</b>　<span style="opacity:.6">（コイン投げ ＝ 50%）</span>');
    const tr = kit.h('<div style="position:absolute;left:140px;top:410px;width:1200px;height:60px;border-radius:14px;background:color-mix(in srgb, var(--second) 12%, transparent)">' +
      '<div style="position:absolute;inset:0;width:51%;border-radius:14px;background:var(--main);transform-origin:0 50%"></div>' +
      '<div style="position:absolute;left:50%;top:-12px;bottom:-12px;width:5px;background:var(--second)"></div></div>');
    g.append(tr);
    this.tr = tr.style; this.wb = tr.firstChild.style; this.wm = tr.lastChild.style;
    this.al = lab(540, '1回あたりの平均');
    const bar = (top, w, color, html) => {
      const b = kit.h('<div style="position:absolute;left:140px;top:' + top + 'px;width:' + w + 'px;height:60px;border-radius:14px;background:' + color + ';transform-origin:0 50%"></div>');
      const p = kit.h('<p style="position:absolute;margin:0;left:' + (140 + w + 26) + 'px;top:' + top + 'px;font-size:36px;line-height:60px">' + html + '</p>');
      g.append(b, p);
      return [b.style, p.style];
    };
    [this.b1, this.t1] = bar(610, 800, 'var(--main)', '値上がり <b>+0.4%</b>');
    [this.b2, this.t2] = bar(690, 600, 'var(--accent)', '往復コストの想定 <b>0.3%</b>');
    const e = kit.h('<div class="words" style="left:140px;top:850px;width:1660px"><p class="line acc" style="font-size:58px">結論：コストを引くと、ほぼトントン。勝ててない</p></div>');
    g.append(e);
    this.end = e.style;
  },
  render(t) {
    fade(this.head, t, 0, 30, 0.6);
    this.l0.opacity = eo(seg(t, 0.6, 1.1));
    fade(this.wl, t, 2.0, 20);
    this.tr.opacity = eo(seg(t, 2.2, 2.6));
    this.wb.transform = 'scaleX(' + eio(seg(t, 2.4, 3.2)) + ')';
    this.wm.opacity = eo(seg(t, 3.0, 3.4));
    fade(this.al, t, 3.5, 20);
    this.b1.transform = 'scaleX(' + eio(seg(t, 3.8, 4.4)) + ')';
    this.t1.opacity = eo(seg(t, 4.1, 4.5));
    this.b2.transform = 'scaleX(' + eio(seg(t, 4.5, 5.1)) + ')';
    this.t2.opacity = eo(seg(t, 4.8, 5.2));
    fade(this.end, t, 6.0, 30, 0.7);
  },
});

// 7. 理由① ------------------------------------------------------------------
const WH1 = { left: 170, top: 360, px: 130, py: 106, size: 48, cols: 5, n: 20, me: 12, tx: 1100, ty: 560 };
kit.slide('why1', {
  title: '理由①',
  stops: [1.8, 4.8, 7.0],
  init(kit) {
    const g = ground();
    this.head = head(g, '勝てない理由 ①', 'みんなと同じ材料を見ている', 64);
    this.lab = text(g, 'eyebrow', 'left:170px;top:290px', '世界中の投資家（プロもAIも）').style;
    let svg = '<svg class="art" viewBox="0 0 1920 1080">';
    const pos = [];
    for (let i = 0; i < WH1.n; i++) {
      const x = WH1.left + (i % WH1.cols) * WH1.px + WH1.size / 2, y = WH1.top + Math.floor(i / WH1.cols) * WH1.py + WH1.size / 2;
      pos.push([x, y]);
      svg += '<line x1="' + x + '" y1="' + y + '" x2="' + WH1.tx + '" y2="' + WH1.ty + '" stroke="' + (i === WH1.me ? 'var(--accent)' : FAINT) + '" stroke-width="' + (i === WH1.me ? 6 : 4) + '" stroke-linecap="round"/>';
    }
    const art = kit.h(svg + '</svg>');
    g.append(art);
    this.lines = [...art.children].map(l => parts.stroke(l));
    this.dots = pos.map(([x, y], i) => {
      const d = kit.h('<div style="position:absolute;left:' + (x - WH1.size / 2) + 'px;top:' + (y - WH1.size / 2) + 'px;width:' + WH1.size + 'px;height:' + WH1.size +
        'px;border-radius:50%;background:' + (i === WH1.me ? 'var(--accent)' : 'var(--main)') + '"></div>');
      g.append(d);
      return d.style;
    });
    const mx = pos[WH1.me];
    this.me = text(g, 'acc', 'left:' + (mx[0] - 70) + 'px;top:' + (mx[1] + 26) + 'px', 'うちのAI').style;
    this.me.fontSize = '28px'; this.me.fontWeight = 700;
    const p = kit.h('<div class="panel" style="left:1100px;top:380px;width:700px;height:360px;display:flex;flex-direction:column;gap:28px">' +
      '<p style="margin:0;font-size:34px;font-weight:700">みんなが見ている材料</p>' +
      '<div style="display:flex;flex-wrap:wrap;gap:18px">' +
      ['過去の株価', '出来高', '為替', '金利'].map(s => '<div class="chip" style="position:relative">' + s + '</div>').join('') + '</div>' +
      '<p class="sub" style="margin:0;font-size:28px">うちのAIが見ているのも、これ</p></div>');
    g.append(p);
    this.panel = p.style;
    this.cap = text(g, 'sub', 'left:170px;top:790px;width:800px', '全員、同じ画面を見て売り買いしている').style;
    this.cap.fontWeight = 700;
    const e = kit.h('<div class="words" style="left:170px;top:870px;width:1640px;gap:10px">' +
      '<p style="font-size:44px;font-weight:700">全員が同じ天気予報を見てる街で、傘を売ろうとしてる状態</p>' +
      '<p class="sub" style="font-size:30px">しかも相手は、いちばん研究されている有名な大型株</p></div>');
    g.append(e);
    this.end = e.style;
  },
  render(t) {
    fade(this.head, t, 0, 30, 0.6);
    this.lab.opacity = eo(seg(t, 0.3, 0.8));
    this.dots.forEach((s, i) => {
      const o = seg(t, 0.4 + i * 0.03, 0.8 + i * 0.03);
      s.opacity = eo(o);
      s.transform = 'scale(' + (0.6 + 0.4 * eob(o, 1.7)) + ')';
    });
    this.me.opacity = eo(seg(t, 1.1, 1.6));
    rise(this.panel, t, 0.9);
    this.lines.forEach((l, i) => l.set({ draw: eio(seg(t, 2.0 + i * 0.08, 2.7 + i * 0.08)) }));
    fade(this.cap, t, 4.2, 24);
    fade(this.end, t, 5.3, 30, 0.7);
  },
});

// 8. 理由② ------------------------------------------------------------------
kit.slide('why2', {
  title: '理由②',
  stops: [1.6, 4.6, 7.0],
  init(kit) {
    const g = ground();
    this.head = head(g, '勝てない理由 ②', '当たっても、勝ち幅が手数料より小さい', 64);
    const row = (top, label, w, color) => {
      const l = text(g, '', 'left:140px;top:' + top + 'px;width:1640px', label).style;
      l.fontSize = '34px'; l.fontWeight = 700;
      const tr = kit.h('<div style="position:absolute;left:140px;top:' + (top + 66) + 'px;width:1200px;height:72px;border-radius:14px;background:color-mix(in srgb, var(--second) 10%, transparent)">' +
        '<div style="width:' + w + 'px;height:100%;border-radius:14px;background:' + color + ';transform-origin:0 50%"></div></div>');
      g.append(tr);
      const v = kit.h('<p class="code" style="position:absolute;margin:0;left:' + (140 + w + 30) + 'px;top:' + (top + 62) + 'px;font-size:64px;font-weight:700;line-height:80px;color:' + color + '"></p>');
      g.append(v);
      return { l, tr: tr.style, bar: tr.firstChild.style, v };
    };
    this.r1 = row(290, 'いちばんマシだった作戦の勝ち幅（5日間・市場平均との差）', 480, 'var(--main)');
    this.r2 = row(490, '売り買いの往復コスト（検証での想定）', 1200, 'var(--accent)');
    const p = kit.h('<div class="panel" style="left:140px;top:730px;width:1640px;display:flex;flex-direction:column;gap:14px">' +
      '<p style="margin:0;font-size:38px;font-weight:700">「じゃあ、手数料ゼロの証券会社なら？」</p>' +
      '<p class="sub" style="margin:0;font-size:32px">往復0.10%以下で計算し直しても、「偶然じゃない」と言える儲けは残らなかった</p></div>');
    g.append(p);
    this.panel = p.style;
    this.q = p.children[1].style;
  },
  render(t) {
    fade(this.head, t, 0, 30, 0.6);
    [this.r1, this.r2].forEach((r, i) => {
      fade(r.l, t, 0.5 + i * 0.4, 24);
      r.tr.opacity = eo(seg(t, 0.7 + i * 0.4, 1.2 + i * 0.4));
    });
    const a = eio(seg(t, 1.9, 2.7)), b = eio(seg(t, 2.9, 4.2));
    this.r1.bar.transform = 'scaleX(' + a + ')';
    this.r1.v.textContent = '+' + (0.12 * a).toFixed(2) + '%';
    this.r1.v.style.opacity = eo(seg(t, 1.9, 2.2));
    this.r2.bar.transform = 'scaleX(' + b + ')';
    this.r2.v.textContent = (0.30 * b).toFixed(2) + '%';
    this.r2.v.style.opacity = eo(seg(t, 3.6, 4.2));
    rise(this.panel, t, 5.0);
    fade(this.q, t, 5.8, 20);
  },
});

// 9. 理由③ ------------------------------------------------------------------
const W3_L = [7, 23, 41], W3_R = [12, 30, 38];
kit.slide('why3', {
  title: '理由③',
  stops: [2.0, 5.2, 8.4, 10.0],
  init(kit) {
    const g = ground();
    this.head = head(g, '勝てない理由 ③', '運なのか実力なのか、見分けられない', 64);
    const grid = (left, label, cap) => {
      const l = text(g, '', 'left:' + left + 'px;top:300px;width:700px', label).style;
      l.fontSize = '34px'; l.fontWeight = 700;
      const dots = dotGrid(g, { left, top: 390, cols: 10, n: 50, pitch: 66, size: 46 });
      dots.forEach(s => { s.borderColor = FAINT; s.background = 'var(--ground)'; });
      const c = text(g, 'sub', 'left:' + left + 'px;top:740px;width:760px', cap).style;
      c.fontSize = '30px'; c.fontWeight = 700;
      return { l, dots, c };
    };
    this.L = grid(140, '予想をデタラメに並べ替えたAI', '運だけで合格：約3社（合格率5.7%）');
    this.R = grid(1100, '本物のAI（テスト期間を約1年に延ばした版）', '合格：3社');
    const e = kit.h('<div class="words" style="left:140px;top:850px;width:1660px;gap:10px">' +
      '<p class="line acc" style="font-size:54px">……同じじゃん。「受かった ＝ 実力」とは言えない</p>' +
      '<p class="sub" style="font-size:30px">1銘柄ずつ・短い期間で採点すると、まぐれ当たりが混ざる</p></div>');
    g.append(e);
    this.end = e.style;
  },
  render(t) {
    fade(this.head, t, 0, 30, 0.6);
    const side = (S, lucky, a0, t1) => {
      fade(S.l, t, a0, 24);
      S.dots.forEach((s, i) => {
        s.opacity = eo(seg(t, a0 + 0.2 + i * 0.01, a0 + 0.6 + i * 0.01));
        const k = lucky.indexOf(i);
        if (k < 0) return;
        const p = seg(t, t1 + k * 0.6, t1 + 0.5 + k * 0.6);
        s.background = p > 0.3 ? 'var(--main)' : 'var(--ground)';
        s.borderColor = p > 0.3 ? 'var(--main)' : FAINT;
        s.transform = 'scale(' + (1 + 0.35 * Math.sin(Math.PI * p)) + ')';
      });
      fade(S.c, t, t1 + 2.0, 24);
    };
    side(this.L, W3_L, 0.4, 2.4);
    side(this.R, W3_R, 0.8, 5.6);
    fade(this.end, t, 8.8, 30, 0.7);
  },
});

// 10. まとめ ----------------------------------------------------------------
const END = [
  ['いま', '全銘柄「見送り」を継続中', '損はしない。通知が鳴らないだけ'],
  ['再開の条件', '他の人がまだ見ていない材料が手に入ったら', '例：会社の業績予想の修正を、その日のうちに知る手段'],
];
kit.slide('end', {
  title: 'まとめ',
  stops: [2.0, 4.4, 6.4],
  init(kit) {
    const g = ground();
    const w = kit.h('<div class="words" style="left:140px;top:110px;width:1640px;gap:20px">' +
      '<p class="eyebrow">まとめ</p>' +
      '<h2 class="line" style="font-size:116px">自信がないときは、黙る。</h2>' +
      '<div style="height:10px;width:720px;margin-top:14px;border-radius:5px;background:var(--accent);transform-origin:0 50%"></div>' +
      '<p class="sub">「儲かるAI」ではなく、まぐれを実力と言わない「正直なAI」ができた</p></div>');
    g.append(w);
    this.eye = w.children[0].style; this.name = w.children[1]; this.ul = w.children[2].style; this.sub = w.children[3].style;
    this.cards = END.map(([a, b, c], i) => {
      const p = kit.h('<div class="panel" style="left:' + (140 + i * 840) + 'px;top:540px;width:800px;height:320px;display:flex;flex-direction:column;gap:16px">' +
        '<p class="eyebrow" style="margin:0"></p><p style="margin:0;font-size:38px;font-weight:700;line-height:1.35"></p><p class="sub" style="margin:0;font-size:28px"></p></div>');
      p.children[0].textContent = a; p.children[1].textContent = b; p.children[2].textContent = c;
      g.append(p);
      return p.style;
    });
    this.note = text(g, 'sub', 'left:140px;top:910px;width:1640px', '※ 個人開発の検証記録です。投資の助言ではありません').style;
    this.note.fontSize = '26px';
  },
  render(t) {
    this.eye.opacity = eo(seg(t, 0, 0.4));
    TextFx.fadeFromRight(this.name, t, 0.1, { dx: 30 });
    this.ul.transform = 'scaleX(' + eio(seg(t, 0.7, 1.3)) + ')';
    fade(this.sub, t, 1.2, 24, 0.6);
    rise(this.cards[0], t, 2.6);
    rise(this.cards[1], t, 4.8);
    this.note.opacity = eo(seg(t, 5.6, 6.2)) * 0.8;
  },
});
