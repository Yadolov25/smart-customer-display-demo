const COLS = 128;
const ROWS = 64;
const LED_W = [12, 12, 12];
const LED_G = [0, 115, 52];
const LED_R = [196, 24, 30];
const LED_Y = [170, 95, 0];
const LINE1_Y = 24;
const LINE2_Y = 36;
const LINE_X = 4;

const CATALOG_IDS = [
  { id: "kefir", qty: 1, sum: 222 },
  { id: "bread", qty: 2, sum: 179.8 },
  { id: "milk", qty: 1, sum: 109.9 },
  { id: "cheese", qty: 1, sum: 87.1 },
];

const CHAR_ADV = window.CHAR_ADV || 6;
const LINE_CHARS = window.LINE_CHARS || 20;

function catalogEntry(id) {
  const base = CATALOG_IDS.find((x) => x.id === id) || CATALOG_IDS[0];
  return { id: base.id, name: t("cat_" + base.id), qty: base.qty, sum: base.sum };
}

const state = {
  idle: false,
  lamp: { color: null, blink: false, full: true, x: 16, y: 16, w: 64, h: 32 },
  items: [{ id: "kefir", name: "Кефир 3.2% 1л.п", qty: 1, sum: 222 }],
  ads: {
    slide: "bananas",
    ticker: "",
    vtext: "",
    tickerCustom: false,
  },
  studioTab: "pos",
  selected: "pos",
  posLayout: "items",
  blinkOn: true,
  playing: false,
  log: [],
  ports: { 1: "IDLE", 2: "JSON RECEIPT", 3: "STOP_IDLE" },
};

const buf = new Uint8Array(COLS * ROWS * 4);

const $ = (id) => document.getElementById(id);
window.state = state;
window.$ = $;

function px(x, y, rgb) {
  if (x < 0 || y < 0 || x >= COLS || y >= ROWS) return;
  const i = (y * COLS + x) * 4;
  if (rgb[0] + rgb[1] + rgb[2] < 28) {
    buf[i + 3] = 0;
    return;
  }
  buf[i] = rgb[0];
  buf[i + 1] = rgb[1];
  buf[i + 2] = rgb[2];
  buf[i + 3] = 255;
}

function clearBuf() {
  buf.fill(0);
}

function fillRect(x, y, w, h, rgb) {
  const x2 = Math.min(COLS, x + w);
  const y2 = Math.min(ROWS, y + h);
  for (let yy = Math.max(0, y); yy < y2; yy++) {
    for (let xx = Math.max(0, x); xx < x2; xx++) px(xx, yy, rgb);
  }
}

function blitImageData(img, ox, oy, rgb, threshold = 80) {
  const d = img.data;
  for (let y = 0; y < img.height; y++) {
    for (let x = 0; x < img.width; x++) {
      const i = (y * img.width + x) * 4;
      if (d[i + 3] > threshold && d[i] + d[i + 1] + d[i + 2] > threshold) {
        px(ox + x, oy + y, rgb || [d[i], d[i + 1], d[i + 2]]);
      }
    }
  }
}

function glyph(ch) {
  const F = window.FONT5X7 || {};
  return F[ch] || F[ch.toUpperCase()] || F["?"];
}

function drawChar(ch, x, y, rgb) {
  const cols = glyph(ch);
  if (!cols) return;
  for (let c = 0; c < 5; c++) {
    const bits = cols[c];
    for (let r = 0; r < 7; r++) {
      if (bits & (1 << r)) px(x + c, y + r, rgb);
    }
  }
}

function drawLine(text, y, rgb = LED_W) {
  const s = String(text);
  for (let i = 0; i < s.length && i < 21; i++) {
    drawChar(s[i], LINE_X + i * CHAR_ADV, y, rgb);
  }
}

function padLine(left, right, width = LINE_CHARS) {
  left = String(left);
  right = String(right);
  if (left.length + right.length >= width) {
    left = left.slice(0, Math.max(1, width - right.length - 1));
  }
  const gap = Math.max(1, width - left.length - right.length);
  return left + " ".repeat(gap) + right;
}

function money(n) {
  return Number(n).toFixed(2).replace(".", ",");
}

function totalSum() {
  return state.items.reduce((s, i) => s + i.sum, 0);
}

function lastItem() {
  return state.items[state.items.length - 1] || { name: "", qty: 0, sum: 0 };
}

function drawPos() {
  if (state.posLayout === "qr") {
    drawLine(padLine(t("payQrShort"), "NFC"), LINE1_Y);
    drawLine(padLine("", t("total") + ":" + money(totalSum())), LINE2_Y);
    return;
  }
  const it = lastItem();
  const total = state.items.length === 1 && it.sum === 222 ? 222.01 : totalSum();
  drawLine(padLine(it.name, "x" + it.qty), LINE1_Y);
  drawLine(padLine("=" + money(it.sum), t("total") + ":" + money(total)), LINE2_Y);
}

function drawAds() {
  drawLine(padLine(t("adsDeal"), t("adsBananas")), LINE1_Y, LED_Y);
  drawLine(padLine("69,90", t("adsInstead") + " 99,90"), LINE2_Y, LED_W);
}

function drawLamp() {
  if (!state.lamp.color) return;
  if (state.lamp.blink && !state.blinkOn) return;
  const rgb = state.lamp.color === "red" ? LED_R : state.lamp.color === "yellow" ? LED_Y : LED_G;
  if (state.lamp.full) fillRect(0, 0, COLS, ROWS, rgb);
  else fillRect(state.lamp.x, state.lamp.y, state.lamp.w, state.lamp.h, rgb);
}

function compose() {
  clearBuf();
  if (state.idle) drawAds();
  else drawPos();
  drawLamp();
}

function renderGlass(canvas) {
  const dpr = Math.max(1, Math.min(2, window.devicePixelRatio || 1));
  const cw = canvas.clientWidth || 860;
  const ch = canvas.clientHeight || 215;
  canvas.width = Math.floor(cw * dpr);
  canvas.height = Math.floor(ch * dpr);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, cw, ch);
  const cellW = cw / COLS;
  const cellH = ch / ROWS;
  const r = Math.min(cellW, cellH) * 0.5;
  const TAU = Math.PI * 2;

  const lit = [];
  for (let y = 0; y < ROWS; y++) {
    for (let x = 0; x < COLS; x++) {
      const i = (y * COLS + x) * 4;
      if (buf[i + 3] < 20) continue;
      lit.push({
        x: (x + 0.5) * cellW,
        y: (y + 0.5) * cellH,
        r: buf[i],
        g: buf[i + 1],
        b: buf[i + 2],
      });
    }
  }

  ctx.globalCompositeOperation = "lighter";
  if (lit.length < 900) {
    for (const p of lit) {
      const bloom = r * 2.6;
      const g = ctx.createRadialGradient(p.x, p.y, r * 0.2, p.x, p.y, bloom);
      const bright = Math.max(p.r, p.g, p.b);
      const alpha = bright < 100 ? 0.12 : 0.35;
      g.addColorStop(0, `rgba(${p.r},${p.g},${p.b},${alpha})`);
      g.addColorStop(0.45, `rgba(${p.r},${p.g},${p.b},${alpha * 0.45})`);
      g.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(p.x, p.y, bloom, 0, TAU);
      ctx.fill();
    }
  }
  ctx.globalCompositeOperation = "source-over";
  for (const p of lit) {
    ctx.fillStyle = `rgb(${p.r},${p.g},${p.b})`;
    ctx.beginPath();
    ctx.arc(p.x, p.y, r, 0, TAU);
    ctx.fill();
  }
}

function log(line, cls = "out") {
  state.log.push({ t: new Date().toLocaleTimeString("ru-RU"), line, cls });
  if (state.log.length > 80) state.log.shift();
  const el = $("termLog");
  if (!el) return;
  el.innerHTML = state.log
    .map((x) => `<div class="${x.cls}">${x.t}  ${escapeHtml(x.line)}</div>`)
    .join("");
  el.scrollTop = el.scrollHeight;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
}

function setPort(n, msg) {
  state.ports[n] = msg;
  renderPorts();
}

function renderPorts() {
  const el = $("portStatus");
  if (!el) return;
  el.innerHTML = `
    <span>${t("com1Lamp")} <b>${state.ports[1]}</b></span>
    <span>${t("com2Receipt")} <b>${state.ports[2]}</b></span>
    <span>${t("com3Ads")} <b>${state.ports[3]}</b></span>
    <span>${t("matrixLabel")} <b>${state.idle ? t("idleAds") : t("posMode")}</b></span>`;
}

function renderTicket() {
  const ticket = $("ticket");
  const jsonEl = $("posJson");
  if (!ticket && !jsonEl) return;
  const it = lastItem();
  const total = state.items.length === 1 && it.sum === 222 ? 222.01 : totalSum();
  if (ticket) {
    ticket.innerHTML =
      state.items
        .map((i) => `<div class="ticket-row"><span>${i.name}</span><span>x${i.qty}</span></div>
          <div class="ticket-row"><span>=${money(i.sum)}</span><span></span></div>`)
        .join("") +
      `<div class="ticket-row ticket-total"><span>${t("total")}</span><span>${money(total)}</span></div>
       <p class="muted" style="margin:8px 0 0;font-size:11px">${t("twoLines")}</p>`;
  }
  if (jsonEl) {
    jsonEl.textContent = JSON.stringify(
      {
        line1: padLine(it.name, "x" + it.qty),
        line2: padLine("=" + money(it.sum), t("total") + ":" + money(total)),
        total: Number(total.toFixed(2)),
      },
      null,
      2
    );
  }
}

function lampCmd(cmd) {
  const c = cmd.toUpperCase();
  if (c === "S2" || c === "RED_ON" || c === "2") {
    state.lamp.color = "red";
    state.lamp.blink = false;
    setPort(1, "RED_ON");
    log("COM1 > " + cmd, "in");
    log("OK RED_ON FULL=" + state.lamp.full);
    return;
  }
  if (c === "S3" || c === "RED_BLINK" || c === "6") {
    state.lamp.color = "red";
    state.lamp.blink = true;
    setPort(1, "RED_BLINK");
    log("COM1 > " + cmd, "in");
    log("OK RED_BLINK");
    return;
  }
  if (c === "Y1" || c === "YELLOW_ON" || c === "1") {
    state.lamp.color = "yellow";
    state.lamp.blink = false;
    setPort(1, "YELLOW_ON");
    log("COM1 > " + cmd, "in");
    log("OK YELLOW_ON");
    return;
  }
  if (c === "Y3" || c === "5") {
    state.lamp.color = "yellow";
    state.lamp.blink = true;
    setPort(1, "YELLOW_BLINK");
    log("COM1 > " + cmd, "in");
    log("OK YELLOW_BLINK");
    return;
  }
  if (c === "G1" || c === "GREEN_ON" || c === "0") {
    state.lamp.color = "green";
    state.lamp.blink = false;
    setPort(1, "GREEN_ON");
    log("COM1 > " + cmd, "in");
    log("OK GREEN_ON");
    return;
  }
  if (c === "G3" || c === "4") {
    state.lamp.color = "green";
    state.lamp.blink = true;
    setPort(1, "GREEN_BLINK");
    log("COM1 > " + cmd, "in");
    log("OK GREEN_BLINK");
    return;
  }
  if (c === "S0" || c === "OFF" || c === "3" || c === "7" || c === "8" || c === "9") {
    state.lamp.color = null;
    state.lamp.blink = false;
    setPort(1, "OFF");
    log("COM1 > " + cmd, "in");
    log("OK OFF");
    return;
  }
  log("COM1 ERR unknown " + cmd);
}

function posCmd(raw) {
  log("COM2 > " + raw.slice(0, 80), "in");
  if (raw.trim().toUpperCase() === "CLR") {
    state.items = [];
    renderTicket();
    setPort(2, "CLR");
    log("OK CLR");
    return;
  }
  try {
    const pkt = JSON.parse(raw);
    if (pkt.lines) state.items = pkt.lines;
    state.idle = false;
    setPort(2, "JSON RECEIPT");
    setPort(3, "STOP_IDLE");
    renderTicket();
    log("OK JSON lines=" + state.items.length);
  } catch {
    log("ERR JSON/ESC");
  }
}

function adCmd(raw) {
  log("COM3 > " + raw, "in");
  const c = raw.trim();
  if (c.startsWith("SHOW_SLIDE")) {
    state.ads.slide = "bananas";
    state.idle = true;
    setPort(3, "SHOW_SLIDE:bananas");
    log("OK SLIDE=bananas");
    return;
  }
  if (c === "START_IDLE") {
    state.idle = true;
    setPort(3, "START_IDLE");
    log("OK IDLE ON");
    return;
  }
  if (c === "STOP_IDLE") {
    state.idle = false;
    setPort(3, "STOP_IDLE");
    log("OK IDLE OFF");
    return;
  }
  log("ERR media");
}

function sendCli(port, raw) {
  if (port === "1") lampCmd(raw);
  else if (port === "2") posCmd(raw);
  else adCmd(raw);
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

async function playDemo() {
  if (state.playing) return;
  state.playing = true;
  const btn = $("playDemo");
  if (btn) btn.disabled = true;
  lampCmd("S0");
  adCmd("START_IDLE");
  await sleep(1600);
  adCmd("STOP_IDLE");
  state.items = [catalogEntry("kefir")];
  posCmd(JSON.stringify({ lines: state.items, total: 222.01 }));
  await sleep(1800);
  state.items = [catalogEntry("kefir"), catalogEntry("bread")];
  posCmd(JSON.stringify({ lines: state.items }));
  await sleep(1600);
  lampCmd("S3");
  await sleep(1800);
  lampCmd("S0");
  adCmd("START_IDLE");
  if (btn) btn.disabled = false;
  state.playing = false;
}

function bind() {
  document.querySelectorAll(".lang-switch button").forEach((b) => {
    b.addEventListener("click", () => setLang(b.dataset.lang));
  });

  document.querySelectorAll(".dock-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".dock-tab").forEach((x) => x.classList.remove("active"));
      document.querySelectorAll(".dock-panel").forEach((p) => p.classList.remove("active"));
      tab.classList.add("active");
      const panel = $("panel-" + tab.dataset.panel);
      if (panel) panel.classList.add("active");
    });
  });

  const panelCom1 = $("panel-com1");
  if (panelCom1) {
    panelCom1.addEventListener("click", (e) => {
      const b = e.target.closest("[data-cmd]");
      if (b) lampCmd(b.dataset.cmd);
    });
  }
  const lampFull = $("lampFull");
  if (lampFull) {
    lampFull.addEventListener("change", () => {
      state.lamp.full = lampFull.checked;
    });
  }
  ["lx", "ly", "lw", "lh"].forEach((id) => {
    const el = $(id);
    if (!el) return;
    el.addEventListener("input", () => {
      state.lamp.x = +$("lx").value;
      state.lamp.y = +$("ly").value;
      state.lamp.w = +$("lw").value;
      state.lamp.h = +$("lh").value;
    });
  });

  const addItem = $("addItem");
  if (addItem) {
    addItem.addEventListener("click", () => {
      const next = catalogEntry(CATALOG_IDS[state.items.length % CATALOG_IDS.length].id);
      state.items.push(next);
      state.idle = false;
      setPort(3, "STOP_IDLE");
      setPort(2, "LINE +" + next.name);
      renderTicket();
    });
  }
  const clrPos = $("clrPos");
  if (clrPos) clrPos.addEventListener("click", () => posCmd("CLR"));
  const sendPos = $("sendPos");
  if (sendPos) {
    sendPos.addEventListener("click", () => {
      state.idle = false;
      posCmd(JSON.stringify({ lines: state.items, total: totalSum() }));
    });
  }

  const topStripe = $("topStripe");
  if (topStripe) {
    topStripe.addEventListener("click", () => {
      const full = $("lampFull");
      if (full) full.checked = false;
      state.lamp.full = false;
      state.lamp.x = 0;
      state.lamp.y = 0;
      state.lamp.w = 128;
      state.lamp.h = 6;
      ["lx", "ly", "lw", "lh"].forEach((id, index) => {
        const el = $(id);
        if (el) el.value = [0, 0, 128, 6][index];
      });
      lampCmd("S2");
    });
  }

  const panelCom3 = $("panel-com3");
  if (panelCom3) {
    panelCom3.addEventListener("click", (e) => {
      const b = e.target.closest("[data-ad]");
      if (b) adCmd(b.dataset.ad);
    });
  }
  const tickerInput = $("tickerInput");
  if (tickerInput) {
    tickerInput.addEventListener("input", (e) => {
      state.ads.ticker = e.target.value;
      state.ads.tickerCustom = true;
    });
  }

  const cliForm = $("cliForm");
  if (cliForm) {
    cliForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const v = $("cliInput").value.trim();
      if (!v) return;
      sendCli($("cliPort").value, v);
      $("cliInput").value = "";
    });
  }
  const playBtn = $("playDemo");
  if (playBtn) playBtn.addEventListener("click", playDemo);
  if (typeof bindStudio === "function" && $("studioTabs")) bindStudio();
}

let lastBlink = 0;
function frame(t) {
  if (t - lastBlink > 400) {
    state.blinkOn = !state.blinkOn;
    lastBlink = t;
  }
  compose();
  const led = $("led");
  if (led) renderGlass(led);
  const studioLed = $("studioLed");
  if (studioLed && typeof renderStudioPreview === "function") renderStudioPreview(studioLed);
  requestAnimationFrame(frame);
}

function syncLangContent() {
  state.items.forEach((item) => {
    if (item.id) item.name = t("cat_" + item.id);
  });
  if (!state.ads.tickerCustom) {
    state.ads.ticker = t("tickerDefault");
    const input = $("tickerInput");
    if (input) input.value = state.ads.ticker;
  }
  if (!state.ads.vtext || state.ads.vtext === "АКЦИЯ" || state.ads.vtext === "SALE") {
    state.ads.vtext = t("promo");
  }
  renderTicket();
  renderPorts();
  if (typeof renderStudioUI === "function" && $("studioTabs")) renderStudioUI();
}

window.onLangChange = syncLangContent;

function init() {
  if (!state.ads.ticker) state.ads.ticker = t("tickerDefault");
  if (!state.ads.vtext) state.ads.vtext = t("promo");
  state.items = [catalogEntry("kefir")];
  bind();
  applyI18n();
  renderTicket();
  renderPorts();
  if (typeof renderStudioUI === "function" && $("studioTabs")) renderStudioUI();
  log("CDC ready · COM2 5x7 · ESPLED Studio 128x64");
  requestAnimationFrame(frame);
}

init();
