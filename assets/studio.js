function defaultProject() {
  return {
    name: "Project1.espled",
    screen: { width: 128, height: 64 },
    pos: { layout: "items", x: 2, y: 2, w: 123, h: 54 },
    programs: [
      {
        nameKey: "program",
        settings: {
          mode: "count",
          play_count: 1,
          duration: 60,
          schedule_enabled: false,
          start_date: "2026-08-31",
          end_date: "2026-09-30",
          start_time: "00:00:01",
          end_time: "23:59:59",
          weekdays: [true, true, true, true, true, true, true],
        },
        layers: [
          { kind: "video", serial: 1, x: 1, y: 0, w: 32, h: 32, content: "", z: 1 },
          {
            kind: "htext",
            serial: 1,
            x: 38,
            y: 4,
            w: 64,
            h: 16,
            contentKey: "demoText",
            content: "",
            font: "Noto Sans",
            size: 12,
            color: "#ffffff",
            align: "center",
            z: 2,
          },
          { kind: "image", serial: 1, x: 6, y: 29, w: 32, h: 32, content: "oranges", z: 3 },
        ],
      },
    ],
    templates: [
      {
        nameKey: "dynTemplate",
        layers: [
          {
            kind: "dyn",
            serial: 1,
            x: 7,
            y: 7,
            w: 116,
            h: 16,
            content: "Text1",
            field_id: "Text1",
            font: "Noto Sans",
            size: 12,
            color: "#ffffff",
            align: "center",
          },
          {
            kind: "dyn",
            serial: 2,
            x: 7,
            y: 30,
            w: 117,
            h: 16,
            content: "Text2",
            field_id: "Text2",
            font: "Arial",
            size: 12,
            color: "#ffffff",
            align: "center",
          },
        ],
      },
    ],
  };
}

function ensureProject() {
  if (!state.project) state.project = defaultProject();
  return state.project;
}

function studioLayers() {
  return ensureProject().programs[0].layers;
}

function layerTitle(l) {
  if (l.custom_name) return l.name;
  if (l.kind === "video") return t("video");
  if (l.kind === "image") return t("statImage") + (l.serial || "");
  if (l.kind === "vtext") return t("vtext") + (l.serial || "");
  if (l.kind === "dyn") return t("dynText") + (l.serial || "");
  return t("statText") + (l.serial || "");
}

function layerText(l) {
  if (l.contentKey) return t(l.contentKey);
  return l.content || "";
}

function selectedLayer() {
  const p = ensureProject();
  if (String(state.selected).startsWith("tpl-")) {
    const i = Number(state.selected.split("-")[1]);
    return p.templates[0].layers[i] || null;
  }
  if (String(state.selected).startsWith("layer-")) {
    return studioLayers()[Number(state.selected.split("-")[1])] || null;
  }
  if (typeof state.layerIndex === "number") return studioLayers()[state.layerIndex] || null;
  return null;
}

function treeHtml() {
  const p = ensureProject();
  const sel = (id) => (state.selected === id ? "on" : "");
  const layers = p.programs[0].layers
    .map(
      (l, i) =>
        `<li class="pad2 ${sel("layer-" + i)}" data-node="layer-${i}">${layerIcon(l.kind)} ${escapeHtml(layerTitle(l))}</li>`
    )
    .join("");
  const tpls = p.templates[0].layers
    .map(
      (l, i) =>
        `<li class="pad2 ${sel("tpl-" + i)}" data-node="tpl-${i}">≡ ${escapeHtml(layerTitle(l))}</li>`
    )
    .join("");
  return `
    <li class="${sel("screen")}" data-node="screen">${t("studioSize")}</li>
    <li class="pad ${sel("pos")}" data-node="pos">${t("posTab")}</li>
    <li class="pad ${sel("prog")}" data-node="prog">${t("program")}1</li>
    ${layers}
    <li class="pad ${sel("tpl")}" data-node="tpl">${t("dynTemplate")}1</li>
    ${tpls}`;
}

function layerIcon(kind) {
  if (kind === "video") return "▶";
  if (kind === "image") return "▣";
  if (kind === "vtext") return "↕";
  return "≡";
}

function bindLayerEditor(layer) {
  const sync = () => {
    const g = $("lg").value.trim().split(/\s+/).map(Number);
    if (g.length === 4 && g.every((n) => !Number.isNaN(n))) {
      [layer.x, layer.y, layer.w, layer.h] = g;
    }
    layer.content = $("lc").value;
    layer.contentKey = null;
    layer.custom_name = layer.custom_name || false;
    if ($("lf")) layer.font = $("lf").value;
    if ($("lsz")) layer.size = +$("lsz").value;
    if ($("lcol")) layer.color = $("lcol").value;
    if ($("lalign")) layer.align = $("lalign").value;
    if ($("lfid")) layer.field_id = $("lfid").value;
  };
  ["lg", "lc", "lsz", "lcol"].forEach((id) => {
    const el = $(id);
    if (el) el.addEventListener("input", sync);
  });
  ["lf", "lalign"].forEach((id) => {
    const el = $(id);
    if (el) el.addEventListener("change", sync);
  });
  if ($("saveL")) $("saveL").onclick = applyStudioToDevice;
}

function layerPropsHtml(layer) {
  const fonts = ["PT Serif", "PT Sans", "Noto Sans", "Open Sans", "Inter", "Arial"]
    .map((f) => `<option ${layer.font === f ? "selected" : ""}>${f}</option>`)
    .join("");
  return `
    <p class="panel-label">${t("geom")}</p>
    <label class="field">X / Y / W / H<input id="lg" value="${layer.x} ${layer.y} ${layer.w} ${layer.h}" /></label>
    <label class="field">${t("content")}<input id="lc" value="${escapeHtml(layerText(layer))}" /></label>
    ${
      layer.kind === "dyn"
        ? `<label class="field">${t("fieldId")}<input id="lfid" value="${escapeHtml(layer.field_id || "")}" /></label>`
        : ""
    }
    <label class="field">${t("font")}<select id="lf">${fonts}</select></label>
    <label class="field">${t("fontSize")}<input id="lsz" type="number" value="${layer.size || 12}" /></label>
    <label class="field">${t("color")}<input id="lcol" type="color" value="${(layer.color || "#ffffff").slice(0, 7)}" /></label>
    <label class="field">${t("align")}
      <select id="lalign">
        <option value="left" ${layer.align === "left" ? "selected" : ""}>left</option>
        <option value="center" ${layer.align === "center" ? "selected" : ""}>center</option>
        <option value="right" ${layer.align === "right" ? "selected" : ""}>right</option>
      </select>
    </label>
    <button class="color-btn" type="button" id="saveL">${t("applyDevice")}</button>`;
}

function renderStudioUI() {
  const tab = state.studioTab;
  const p = ensureProject();
  document.querySelectorAll("#studioTabs button").forEach((b) => b.classList.toggle("on", b.dataset.stab === tab));
  $("tree").innerHTML = treeHtml();
  $("studioRibbon").innerHTML = "";
  $("studioProps").innerHTML = "";
  $("studioFoot").innerHTML = "";
  if ($("studioRes")) $("studioRes").textContent = "128 × 64";

  if (tab === "home") {
    $("studioCrumb").textContent = t("home");
    $("studioRibbon").innerHTML = `<span>${t("connected")}</span>
      <label>${t("langLabel")}
        <select id="studioLang">
          <option value="ru"${window.lang === "ru" ? " selected" : ""}>Русский</option>
          <option value="en"${window.lang === "en" ? " selected" : ""}>English</option>
        </select>
      </label>
      <button class="color-btn" type="button" id="btnNew">${t("newProject")}</button>`;
    $("studioProps").innerHTML = `<p>${t("homeHint")}</p>
      <p><b>${t("recent")}</b><br>Project1.espled</p>
      <p>${t("usbCdc")}</p>`;
    $("studioLang").addEventListener("change", (e) => setLang(e.target.value));
    $("btnNew").onclick = () => {
      state.project = defaultProject();
      state.selected = "prog";
      state.studioTab = "prog";
      renderStudioUI();
    };
    return;
  }
  if (tab === "device") {
    $("studioCrumb").textContent = t("device");
    $("studioRibbon").innerHTML = `
      <button class="color-btn" type="button" id="btnRead">${t("readSettings")}</button>
      <button class="color-btn" type="button" id="btnSave">${t("saveDevice")}</button>
      <button class="color-btn" type="button" id="btnApply">${t("applyDevice")}</button>`;
    $("studioProps").innerHTML = `<p><b>${t("model")}</b> ML-TOPPER<br>STM32 · USB CDC ×3<br>Flash · ${t("connected")}</p>
      <p>COM1 ${state.ports[1]}<br>COM2 ${state.ports[2]}<br>COM3 ${state.ports[3]}</p>`;
    $("btnRead").onclick = () => log("DEVICE > READ_SETTINGS OK");
    $("btnSave").onclick = () => log("DEVICE > SAVE_FLASH OK layers=" + studioLayers().length);
    $("btnApply").onclick = applyStudioToDevice;
    return;
  }
  if (tab === "pos") {
    $("studioCrumb").textContent = `${t("studioSize")} / ${t("posTab")}`;
    $("studioRibbon").innerHTML = `
      <label>X <input id="sx" type="number" value="${p.pos.x}" /></label>
      <label>Y <input id="sy" type="number" value="${p.pos.y}" /></label>
      <label>W <input id="sw" type="number" value="${p.pos.w}" /></label>
      <label>H <input id="sh" type="number" value="${p.pos.h}" /></label>
      <button class="layout-btn ${p.pos.layout === "items" ? "on" : ""}" data-layout="items" type="button">${t("itemsTotal")}</button>
      <button class="layout-btn ${p.pos.layout === "qr" ? "on" : ""}" data-layout="qr" type="button">${t("payQr")}</button>
      <button class="color-btn" type="button" id="btnApplyPos">${t("applyDevice")}</button>`;
    $("studioProps").innerHTML = `<p>${t("posNote")}</p><p>${t("twoLines")}</p>`;
    ["sx", "sy", "sw", "sh"].forEach((id) => {
      $(id).addEventListener("input", () => {
        p.pos.x = +$("sx").value;
        p.pos.y = +$("sy").value;
        p.pos.w = +$("sw").value;
        p.pos.h = +$("sh").value;
      });
    });
    $("studioRibbon").querySelectorAll("[data-layout]").forEach((b) =>
      b.addEventListener("click", () => {
        p.pos.layout = b.dataset.layout;
        state.posLayout = b.dataset.layout;
        state.idle = false;
        state.selected = "pos";
        renderStudioUI();
      })
    );
    $("btnApplyPos").onclick = applyStudioToDevice;
    return;
  }
  if (tab === "prog") {
    const s = p.programs[0].settings;
    const layer = selectedLayer();
    $("studioCrumb").textContent = `${t("studioSize")} / ${t("program")}1`;
    $("studioRibbon").innerHTML = `
      <label><input type="radio" name="ord" checked /> ${t("inOrder")}</label>
      <label>${t("playCount")} <input id="pc" type="number" value="${s.play_count}" style="width:56px" /></label>
      <label>${t("playTime")} <input id="pd" type="number" value="${s.duration}" style="width:64px" /> ${t("seconds")}</label>
      <label><input id="sch" type="checkbox" ${s.schedule_enabled ? "checked" : ""} /> ${t("schedule")} ${s.start_date} — ${s.end_date}</label>
      <div class="wdays">${[0, 1, 2, 3, 4, 5, 6]
        .map(
          (i) =>
            `<label><input type="checkbox" data-wd="${i}" ${s.weekdays[i] ? "checked" : ""} /> ${t("wd" + i)}</label>`
        )
        .join("")}</div>
      <button class="color-btn" type="button" data-add="video">${t("addVideo")}</button>
      <button class="color-btn" type="button" data-add="image">${t("addImage")}</button>
      <button class="color-btn" type="button" data-add="htext">${t("addHText")}</button>
      <button class="color-btn" type="button" data-add="vtext">${t("addVText")}</button>`;
    $("studioProps").innerHTML = layer ? layerPropsHtml(layer) : `<p>${t("selectLayer")}</p>`;
    if (layer) bindLayerEditor(layer);
    $("pc").addEventListener("input", () => {
      s.play_count = +$("pc").value;
    });
    $("pd").addEventListener("input", () => {
      s.duration = +$("pd").value;
    });
    $("sch").addEventListener("change", () => {
      s.schedule_enabled = $("sch").checked;
    });
    $("studioRibbon").querySelectorAll("[data-wd]").forEach((box) =>
      box.addEventListener("change", () => {
        s.weekdays[+box.dataset.wd] = box.checked;
      })
    );
    $("studioRibbon").querySelectorAll("[data-add]").forEach((b) =>
      b.addEventListener("click", () => addStudioLayer(b.dataset.add))
    );
    return;
  }

  $("studioCrumb").textContent = `${t("preview")} · ${t("screenTest")}`;
  $("studioRibbon").innerHTML = `
    <div><b>${t("comSettings")}</b> · ${t("current")} · 115200 8N1</div>
    <label class="check" style="margin:0"><input id="sFull" type="checkbox" ${state.lamp.full ? "checked" : ""} /> ${t("fullScreen")}</label>
    <label>X <input id="tx" type="number" value="${state.lamp.x}" /></label>
    <label>Y <input id="ty" type="number" value="${state.lamp.y}" /></label>
    <label>W <input id="tw" type="number" value="${state.lamp.w}" /></label>
    <label>H <input id="th" type="number" value="${state.lamp.h}" /></label>
    <span>${t("timeout")}</span>`;
  const rows = [
    ["red", "S2"],
    ["yellow", "Y1"],
    ["green", "G1"],
    ["offRed", "S0"],
    ["offYellow", "S0"],
    ["offGreen", "S0"],
    ["blinkRed", "S3"],
    ["blinkYellow", "Y3"],
    ["blinkGreen", "G3"],
    ["exitHide", "S0"],
  ];
  $("studioProps").innerHTML = `<p>${t("asciiCmds")}</p>
    <table class="ascii"><tr><th>${t("action")}</th><th>ASCII</th><th>HEX</th><th></th></tr>
    ${rows
      .map(
        (r, i) =>
          `<tr><td>${t(r[0])}</td><td>${i}</td><td>${(0x30 + i).toString(16)}</td><td><button data-acmd="${r[1]}">${t("send")}</button></td></tr>`
      )
      .join("")}
    </table>`;
  $("studioFoot").innerHTML = `
    <button class="color-btn r" data-cmd="S2">${t("constant")} ${t("red")}</button>
    <button class="color-btn y" data-cmd="Y1">${t("constant")} ${t("yellow")}</button>
    <button class="color-btn g" data-cmd="G1">${t("constant")} ${t("green")}</button>
    <button class="color-btn r" data-cmd="S3">${t("blinking")} ${t("red")}</button>
    <button class="color-btn y" data-cmd="Y3">${t("blinking")} ${t("yellow")}</button>
    <button class="color-btn g" data-cmd="G3">${t("blinking")} ${t("green")}</button>
    <button class="color-btn" data-cmd="S0">${t("exitHide")}</button>`;
  const syncGeom = () => {
    state.lamp.x = +$("tx").value;
    state.lamp.y = +$("ty").value;
    state.lamp.w = +$("tw").value;
    state.lamp.h = +$("th").value;
    state.lamp.full = $("sFull").checked;
    $("lampFull").checked = state.lamp.full;
    $("lx").value = state.lamp.x;
    $("ly").value = state.lamp.y;
    $("lw").value = state.lamp.w;
    $("lh").value = state.lamp.h;
  };
  ["tx", "ty", "tw", "th"].forEach((id) => $(id).addEventListener("input", syncGeom));
  $("sFull").addEventListener("change", syncGeom);
  $("studioProps").querySelectorAll("[data-acmd]").forEach((b) => b.addEventListener("click", () => lampCmd(b.dataset.acmd)));
  $("studioFoot").querySelectorAll("[data-cmd]").forEach((b) => b.addEventListener("click", () => lampCmd(b.dataset.cmd)));
}

function addStudioLayer(kind) {
  const layers = studioLayers();
  const n = layers.length + 1;
  const layer = {
    kind,
    serial: n,
    x: 4 + (n % 4) * 8,
    y: 8,
    w: kind === "vtext" ? 10 : 40,
    h: kind === "vtext" ? 48 : 16,
    contentKey: kind === "htext" || kind === "vtext" ? "demoText" : null,
    content: "",
    font: "PT Serif",
    size: 12,
    color: "#ffffff",
    align: "center",
    z: n + 1,
  };
  layers.push(layer);
  state.layerIndex = layers.length - 1;
  state.selected = "layer-" + state.layerIndex;
  state.studioTab = "prog";
  renderStudioUI();
}

function applyStudioToDevice() {
  const tab = state.studioTab;
  if (tab === "pos" || state.selected === "pos") {
    state.idle = false;
    state.posLayout = ensureProject().pos.layout;
    setPort(3, "STOP_IDLE");
    setPort(2, "JSON RECEIPT");
    renderTicket();
    log("POS > APPLY layout=" + ensureProject().pos.layout);
    return;
  }
  if (tab === "prog" || String(state.selected).startsWith("layer") || String(state.selected).startsWith("tpl")) {
    const h = studioLayers().find((l) => l.kind === "htext" || l.kind === "vtext");
    if (h) state.ads.ticker = layerText(h);
    state.idle = true;
    setPort(3, "START_IDLE");
    log("PROG > SHOW_SLIDE layers=" + studioLayers().length);
    return;
  }
  log("DEVICE > APPLY OK");
}

function drawStudioText(ctx, text, x, y, w, h, opt) {
  ctx.save();
  ctx.beginPath();
  ctx.rect(x, y, w, h);
  ctx.clip();
  ctx.fillStyle = opt.color || "#fff";
  ctx.font = `${opt.size || 12}px "${opt.font || "PT Serif"}", "Noto Sans", sans-serif`;
  ctx.textBaseline = "middle";
  ctx.textAlign = opt.align || "left";
  const tx = opt.align === "center" ? x + w / 2 : opt.align === "right" ? x + w - 2 : x + 2;
  if (opt.vertical) {
    const chars = String(text).split("");
    const step = Math.min(h / Math.max(chars.length, 1), (opt.size || 12) + 2);
    chars.forEach((ch, i) => ctx.fillText(ch, x + w / 2, y + step * (i + 0.5)));
  } else {
    ctx.fillText(text, tx, y + h / 2);
  }
  ctx.restore();
}

function drawLayer(ctx, l, selected) {
  if (l.kind === "video") {
    ctx.fillStyle = "#2563eb";
    ctx.fillRect(l.x, l.y, l.w, l.h);
    ctx.fillStyle = "#fff";
    ctx.beginPath();
    ctx.moveTo(l.x + l.w * 0.38, l.y + l.h * 0.3);
    ctx.lineTo(l.x + l.w * 0.38, l.y + l.h * 0.7);
    ctx.lineTo(l.x + l.w * 0.72, l.y + l.h * 0.5);
    ctx.closePath();
    ctx.fill();
  } else if (l.kind === "image") {
    const g = ctx.createLinearGradient(l.x, l.y, l.x + l.w, l.y + l.h);
    g.addColorStop(0, "#f97316");
    g.addColorStop(1, "#facc15");
    ctx.fillStyle = g;
    ctx.fillRect(l.x, l.y, l.w, l.h);
    ctx.fillStyle = "rgba(255,255,255,0.35)";
    for (let i = 0; i < 6; i++) {
      ctx.beginPath();
      ctx.arc(l.x + 6 + (i % 3) * 10, l.y + 8 + Math.floor(i / 3) * 10, 4, 0, Math.PI * 2);
      ctx.fill();
    }
  } else if (l.kind === "vtext") {
    drawStudioText(ctx, layerText(l), l.x, l.y, l.w, l.h, {
      size: l.size,
      font: l.font,
      color: l.color,
      vertical: true,
      align: "center",
    });
  } else {
    drawStudioText(ctx, layerText(l), l.x, l.y, l.w, l.h, {
      size: l.size,
      font: l.font,
      color: l.color,
      align: l.align,
    });
  }
  if (selected) {
    ctx.strokeStyle = "#3dffc8";
    ctx.lineWidth = 0.8;
    ctx.strokeRect(l.x, l.y, l.w, l.h);
  }
}

function renderStudioPreview(canvas) {
  const W = 128;
  const H = 64;
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const cw = canvas.clientWidth || 640;
  const ch = canvas.clientHeight || 320;
  canvas.width = Math.floor(cw * dpr);
  canvas.height = Math.floor(ch * dpr);
  const ctx = canvas.getContext("2d");
  ctx.setTransform((cw / W) * dpr, 0, 0, (ch / H) * dpr, 0, 0);
  ctx.fillStyle = "#000";
  ctx.fillRect(0, 0, W, H);
  ctx.strokeStyle = "rgba(90,90,90,0.45)";
  ctx.lineWidth = 0.25;
  ctx.beginPath();
  for (let x = 0; x <= W; x += 4) {
    ctx.moveTo(x, 0);
    ctx.lineTo(x, H);
  }
  for (let y = 0; y <= H; y += 4) {
    ctx.moveTo(0, y);
    ctx.lineTo(W, y);
  }
  ctx.stroke();

  const tab = state.studioTab;
  if (tab === "test") {
    const rgb = state.lamp.color === "green" ? "#22c55e" : state.lamp.color === "yellow" ? "#eab308" : "#ef4444";
    if (state.lamp.color && !(state.lamp.blink && !state.blinkOn)) {
      ctx.fillStyle = rgb;
      if (state.lamp.full) ctx.fillRect(0, 0, W, H);
      else ctx.fillRect(state.lamp.x, state.lamp.y, state.lamp.w, state.lamp.h);
    } else if (!state.lamp.color) {
      ctx.fillStyle = "#ef4444";
      ctx.fillRect(state.lamp.x, state.lamp.y, state.lamp.w, state.lamp.h);
    }
    return;
  }

  const showTpl = String(state.selected).startsWith("tpl") || state.selected === "tpl";
  if (tab === "prog" && showTpl) {
    ensureProject().templates[0].layers.forEach((l, i) => {
      drawLayer(ctx, l, state.selected === "tpl-" + i);
    });
    return;
  }

  if (tab === "prog") {
    studioLayers()
      .slice()
      .sort((a, b) => (a.z || 0) - (b.z || 0))
      .forEach((l, i, arr) => {
        const idx = studioLayers().indexOf(l);
        drawLayer(ctx, l, state.selected === "layer-" + idx || state.layerIndex === idx);
      });
    return;
  }

  const box = ensureProject().pos;
  ctx.save();
  ctx.beginPath();
  ctx.rect(box.x, box.y, box.w, box.h);
  ctx.clip();
  if (ensureProject().pos.layout === "qr") {
    drawStudioText(ctx, t("payQrShort"), box.x + 4, box.y + 6, 70, 14, { size: 11, font: "PT Serif" });
    ctx.fillStyle = "#fff";
    ctx.fillRect(box.x + box.w - 40, box.y + 8, 32, 32);
    ctx.fillStyle = "#000";
    ctx.fillRect(box.x + box.w - 36, box.y + 12, 24, 24);
    ctx.fillStyle = "#fff";
    ctx.fillRect(box.x + box.w - 32, box.y + 16, 8, 8);
    drawStudioText(ctx, t("total") + " " + money(totalSum()), box.x + 4, box.y + 36, 80, 14, {
      size: 11,
      color: "#5dff7a",
      font: "PT Serif",
    });
  } else {
    const rows = [
      [t("bread") + " ×2", "179,80"],
      [t("milk") + " ×1", "109,90"],
      ["+2 " + t("item"), ""],
    ];
    rows.forEach((r, i) => {
      drawStudioText(ctx, r[0], box.x + 4, box.y + 4 + i * 11, 70, 11, { size: 10, font: "PT Serif" });
      if (r[1])
        drawStudioText(ctx, r[1], box.x + 4, box.y + 4 + i * 11, box.w - 10, 11, {
          size: 10,
          font: "PT Serif",
          align: "right",
        });
    });
    ctx.strokeStyle = "#22c55e";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(box.x + 4, box.y + box.h - 16);
    ctx.lineTo(box.x + box.w - 4, box.y + box.h - 16);
    ctx.stroke();
    drawStudioText(ctx, t("total"), box.x + 4, box.y + box.h - 14, 50, 12, {
      size: 12,
      color: "#5dff7a",
      font: "PT Serif",
    });
    drawStudioText(ctx, "436,80", box.x + 4, box.y + box.h - 14, box.w - 10, 12, {
      size: 12,
      color: "#d1ffd8",
      font: "PT Serif",
      align: "right",
    });
  }
  ctx.restore();
}

function bindStudio() {
  $("studioTabs").addEventListener("click", (e) => {
    const b = e.target.closest("[data-stab]");
    if (!b) return;
    state.studioTab = b.dataset.stab;
    if (b.dataset.stab === "pos") state.selected = "pos";
    if (b.dataset.stab === "prog") state.selected = "prog";
    if (b.dataset.stab === "test") state.selected = "screen";
    renderStudioUI();
  });
  $("tree").addEventListener("click", (e) => {
    const n = e.target.closest("[data-node]");
    if (!n) return;
    state.selected = n.dataset.node;
    if (n.dataset.node === "pos") state.studioTab = "pos";
    if (n.dataset.node === "prog" || n.dataset.node === "tpl" || n.dataset.node.startsWith("tpl-")) {
      state.studioTab = "prog";
    }
    if (n.dataset.node.startsWith("layer-")) {
      state.studioTab = "prog";
      state.layerIndex = Number(n.dataset.node.split("-")[1]);
    }
    renderStudioUI();
  });
}

window.defaultProject = defaultProject;
window.ensureProject = ensureProject;
window.renderStudioUI = renderStudioUI;
window.renderStudioPreview = renderStudioPreview;
window.bindStudio = bindStudio;
window.applyStudioToDevice = applyStudioToDevice;
