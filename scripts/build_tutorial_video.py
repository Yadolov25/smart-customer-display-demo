#!/usr/bin/env python3
"""
Build the Russian-language tutorial video for the Smart customer display demo.

Pipeline
--------
1. Synthesize per-chapter narration with Microsoft Edge TTS (ru-RU-SvetlanaNeural).
2. Record each chapter in headless Chrome at 1920x1080: real scrolling, real clicks,
   animated in-page spotlight callouts, custom cursor and click ripples.
3. Trim every recording to a magenta sync flash and compose it with a lower-third
   chapter card, fades and a voice track.
4. Concatenate the chapters, normalize loudness, add optional SRT subtitles.

Requirements
------------
    pip install edge-tts playwright
    python -m playwright install ffmpeg
    # Chrome / Edge installed (the script records with channel="chrome")

The site is served locally; if the URL is not reachable a static server is started.

Usage
-----
    python scripts/build_tutorial_video.py                 # full build
    python scripts/build_tutorial_video.py --cards-only    # preview title cards
    python scripts/build_tutorial_video.py --only lamp     # re-record one chapter
    python scripts/build_tutorial_video.py --force         # ignore caches
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "video"
WORK = ROOT / ".tmp" / "tutorial"
RAW_DIR = WORK / "raw"
SCENE_DIR = WORK / "scenes"
TTS_DIR = WORK / "tts"
ASSET_DIR = WORK / "assets"

FPS = 30
WIDTH, HEIGHT = 1920, 1080
LEAD = 0.50          # silence at the start of every chapter
TAIL = 0.90          # silence at the end of every chapter
VOICE = "ru-RU-SvetlanaNeural"
RATE = "-4%"
PITCH = "+0Hz"
DEFAULT_URL = os.environ.get("TUTORIAL_BASE_URL", "http://127.0.0.1:8765/")


# --------------------------------------------------------------------------------------
# tooling helpers
# --------------------------------------------------------------------------------------
def which(name: str) -> str:
    path = shutil.which(name)
    if path:
        return path
    if name in ("ffmpeg", "ffprobe"):
        local = Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
        for exe in local.glob("ffmpeg-*/ffmpeg*.exe"):
            return str(exe)
    raise RuntimeError(f"{name} not found in PATH")


FFMPEG = which("ffmpeg")
FFPROBE = which("ffprobe")


def run(cmd: list[str], quiet: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(
        cmd,
        stdout=subprocess.PIPE if quiet else None,
        stderr=subprocess.PIPE if quiet else None,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(
            "Command failed (%s):\n%s" % (result.returncode, (result.stderr or "")[-4000:])
        )
    return result


def probe_duration(path: Path) -> float:
    out = run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)])
    return float(json.loads(out.stdout)["format"]["duration"])


def probe_fps(path: Path) -> float:
    out = run(
        [FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
         "-of", "json", str(path)]
    )
    rate = json.loads(out.stdout)["streams"][0]["r_frame_rate"]
    num, den = rate.split("/")
    return float(num) / float(den)


def ensure_dirs() -> None:
    for d in (OUT_DIR, WORK, RAW_DIR, SCENE_DIR, TTS_DIR, ASSET_DIR):
        d.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------------------
# narration
# --------------------------------------------------------------------------------------
INTRO_TEXT = (
    "Здравствуйте! Это обучающее видео о прозрачном смарт-дисплее покупателя. "
    "За несколько минут мы разберём его режимы, виртуальные порты и графический редактор. "
    "Начнём с общего знакомства."
)

OVERVIEW_TEXT = (
    "Перед нами интерактивный макет устройства. Прозрачная матрица сто двадцать восемь "
    "на шестьдесят четыре пикселя устанавливается в прикассовой зоне. Один контроллер "
    "эс ти эм тридцать два поднимает три виртуальных ком порта: сигнальная лампа, "
    "дисплей чека и рекламный плеер. Каналы работают параллельно, без конфликта прерываний."
)

MODES_TEXT = (
    "Одна матрица — три режима. Порт один — сигнальная лампа: красная заливка означает стоп "
    "или ошибку, жёлтая — внимание, зелёная — касса свободна. Порт два — дисплей покупателя: "
    "две строки с товаром, количеством, ценой и итогом. Порт три — рекламный экран: баннеры "
    "и бегущая строка, пока касса находится в простое."
)

DEMO_TEXT = (
    "Теперь посмотрим на экран глазами покупателя. Незажжённые пиксели не рисуются — сквозь "
    "стекло видна плата. Запустим сценарий кассы: в простое показывается реклама, затем кассир "
    "сканирует товар, появляется чек, добавляется вторая позиция, вспыхивает вызов старшего — "
    "и снова включается реклама. В строке состояния видно, какой порт активен в каждый момент."
)

LAMP_TEXT = (
    "Панель управления повторяет протокол порта. Вкладка «Лампа»: команда эс два включает "
    "красный сигнал, эс три — мигающий красный для вызова старшего, эс ноль выключает лампу. "
    "Снимем галочку «Весь экран» и зададим область прямоугольником: координаты икс и игрек, "
    "ширина и высота. Теперь лампа подсвечивает только нужный участок матрицы."
)

RECEIPT_TEXT = (
    "Вкладка «Чек». Каждый товар добавляется новой строкой, а кнопка «Отправить» передаёт "
    "пакет на дисплей. Справа формируется джейсон: две строки — наименование с количеством "
    "и цена с итогом. Команда си эл ар очищает чек, а эск пи о эс позволяет управлять "
    "курсором и выравниванием."
)

ADS_TEXT = (
    "Вкладка «Реклама». Команда показа слайда выводит баннер из флеш памяти, запуск простоя "
    "включает рекламу, а остановка простоя возвращает чек. Бегущую строку можно "
    "отредактировать прямо здесь — и она сразу уйдёт на экран."
)

TERMINAL_TEXT = (
    "Вкладка «Протокол» — это ю эс би си ди си терминал. Выберите порт, введите команду "
    "и нажмите Enter. Контроллер ответит «ок» и сразу обновит матрицу. Так удобно проверять "
    "команды без кассового программного обеспечения."
)

STUDIO_TEXT = (
    "И последний инструмент — ЭСПЛЕД Студио Лайт, эмулятор фирменного редактора. Здесь проект "
    "экрана сто двадцать восемь на шестьдесят четыре, дерево слоёв и свойства. Вкладка "
    "«ПОС-терминал» настраивает область чека и макет, «Программа» собирает слои видео, текста "
    "и изображений, а «Тест экрана» повторяет настройки лампы и таблицу аски команд."
)

WRAP_TEXT = (
    "Язык интерфейса переключается в шапке — русский и английский. Откройте демо по ссылке "
    "на Гитхабе и попробуйте сами. Спасибо за внимание!"
)


# --------------------------------------------------------------------------------------
# scenes
# --------------------------------------------------------------------------------------
@dataclass
class Scene:
    id: str
    chapter: str
    kicker: str
    title: str
    narration: str
    kind: str = "site"                 # "site" | "card"
    overlay: bool = True
    run: Callable[["Director"], Awaitable[None]] | None = None
    setup: Callable[["Director"], Awaitable[None]] | None = None
    card: str = ""                     # html for card scenes
    hold: float = 0.0                  # extra seconds for silent cards
    url: str = "index.html"            # page for site scenes
    duration: float = 0.0
    audio: Path | None = None


# --------------------------------------------------------------------------------------
# in-page helpers: cursor, click ripple, sync flash, spotlight
# --------------------------------------------------------------------------------------
INIT_JS = r"""
(() => {
  const boot = () => {
    if (document.getElementById('__cur')) return;
    const style = document.createElement('style');
    style.textContent = `
      #__cur { position: fixed; z-index: 2147483647; width: 18px; height: 18px; margin: -9px 0 0 -9px;
        border-radius: 50%; background: rgba(255,255,255,.96);
        box-shadow: 0 0 0 7px rgba(232,181,63,.30), 0 0 22px rgba(232,181,63,.75);
        pointer-events: none; left: -100px; top: -100px; }
      #__cur::after { content:''; position:absolute; inset:5px; border-radius:50%;
        background:#17130b; opacity:.85; }
      .__ripple { position: fixed; z-index:2147483646; width: 14px; height: 14px;
        margin: -7px 0 0 -7px; border-radius:50%; border: 2px solid rgba(232,181,63,.95);
        pointer-events:none; animation: __rip .5s ease-out forwards; }
      @keyframes __rip { to { transform: scale(4.2); opacity: 0; } }
      html.__hidecur, html.__hidecur * { cursor: none !important; }
      #__spot { position: fixed; inset: 0; z-index: 2147483000; pointer-events: none; }
      #__spot .__hole { position:absolute; border:2px solid rgba(232,181,63,.95); border-radius:16px;
        box-shadow: 0 0 0 9999px rgba(6,7,10,.60), 0 0 28px rgba(232,181,63,.30);
        transition: left .35s ease, top .35s ease, width .35s ease, height .35s ease; }
      #__spot .__chip { position:absolute; padding:9px 16px; border-radius:999px;
        background:#e8b53f; color:#1a1405; font:700 15px/1.15 Manrope, Inter, sans-serif;
        letter-spacing:.01em; white-space:nowrap; box-shadow:0 8px 24px rgba(0,0,0,.45); }
    `;
    (document.head || document.documentElement).appendChild(style);
    const dot = document.createElement('div');
    dot.id = '__cur';
    document.body.appendChild(dot);
    document.documentElement.classList.add('__hidecur');
    addEventListener('mousemove', (e) => {
      dot.style.left = e.clientX + 'px'; dot.style.top = e.clientY + 'px';
    }, true);
    addEventListener('mousedown', (e) => {
      const r = document.createElement('div');
      r.className = '__ripple';
      r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px';
      document.body.appendChild(r);
      setTimeout(() => r.remove(), 520);
    }, true);
  };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else { boot(); }
})();

window.__markStart = () => {
  const d = document.createElement('div');
  d.style.cssText = 'position:fixed;inset:0;background:#ff00d4;z-index:2147483647;pointer-events:none';
  document.documentElement.appendChild(d);
  setTimeout(() => d.remove(), 700);
  if (window.__playCards) window.__playCards();
};

window.__spot = (sel, label, below) => {
  window.__spotClear();
  const el = document.querySelector(sel);
  if (!el) return;
  const wrap = document.createElement('div');
  wrap.id = '__spot';
  wrap.innerHTML = '<div class="__hole"></div><div class="__chip"></div>';
  document.body.appendChild(wrap);
  const hole = wrap.querySelector('.__hole');
  const chip = wrap.querySelector('.__chip');
  chip.textContent = label || '';
  const update = () => {
    const r = el.getBoundingClientRect();
    const pad = 10;
    hole.style.left = (r.left - pad) + 'px';
    hole.style.top = (r.top - pad) + 'px';
    hole.style.width = (r.width + pad * 2) + 'px';
    hole.style.height = (r.height + pad * 2) + 'px';
    const chipTop = below ? (r.bottom + pad + 10) : (r.top - pad - 46);
    chip.style.left = (r.left - pad) + 'px';
    chip.style.top = (chipTop > 1000 ? r.top - pad - 46 : Math.max(78, chipTop)) + 'px';
  };
  update();
  addEventListener('scroll', update, true);
  addEventListener('resize', update);
  wrap.__update = update;
  requestAnimationFrame(update);
};

window.__spotClear = () => {
  const w = document.getElementById('__spot');
  if (w) w.remove();
};

window.__scrollTo = (sel, offset, smooth) => {
  const el = document.querySelector(sel);
  if (!el) return;
  const top = el.getBoundingClientRect().top + window.scrollY - (offset || 0);
  if (smooth) {
    window.scrollTo({ top, behavior: 'smooth' });
  } else {
    const root = document.documentElement;
    const prev = root.style.scrollBehavior;
    root.style.scrollBehavior = 'auto';
    window.scrollTo({ top, behavior: 'instant' });
    root.style.scrollBehavior = prev;
  }
};
"""


# --------------------------------------------------------------------------------------
# director: paced browser actions
# --------------------------------------------------------------------------------------
class Director:
    def __init__(self, page, narration_duration: float):
        self.page = page
        self.duration = narration_duration
        self.t0 = 0.0

    def start(self) -> None:
        self.t0 = time.monotonic()

    async def at(self, frac: float, minimum_ms: int = 120) -> None:
        target = self.t0 + self.duration * frac
        delay = (target - time.monotonic()) * 1000
        if delay > 0:
            await self.page.wait_for_timeout(delay)
        elif delay < -600:
            print("    ! behind schedule by %.1fs" % (-delay / 1000))

    async def wait(self, ms: int) -> None:
        await self.page.wait_for_timeout(ms)

    async def box(self, selector: str):
        loc = self.page.locator(selector).first
        if not await loc.count():
            print("    ! missing selector:", selector)
            return None
        return await loc.bounding_box()

    async def move_to(self, selector: str, steps: int = 14, step_ms: int = 16) -> bool:
        box = await self.box(selector)
        if not box:
            return False
        x = box["x"] + box["width"] / 2
        y = box["y"] + box["height"] / 2
        start = await self.page.evaluate("() => window.__cursorPos || null")
        sx, sy = (start if start else (x, y))
        for i in range(1, steps + 1):
            t = i / steps
            await self.page.mouse.move(sx + (x - sx) * t, sy + (y - sy) * t)
            await self.page.evaluate("([x,y]) => { window.__cursorPos = [x,y]; }", [sx + (x - sx) * t, sy + (y - sy) * t])
            if step_ms:
                await self.page.wait_for_timeout(step_ms)
        return True

    async def hover(self, selector: str, settle_ms: int = 250) -> bool:
        ok = await self.move_to(selector)
        if ok:
            await self.page.wait_for_timeout(settle_ms)
        return ok

    async def click(self, selector: str, settle_ms: int = 220) -> bool:
        if not await self.hover(selector, 160):
            return False
        box = await self.box(selector)
        if not box:
            return False
        x = box["x"] + box["width"] / 2
        y = box["y"] + box["height"] / 2
        if not (0 <= x <= WIDTH and 0 <= y <= HEIGHT):
            print("    ! target outside viewport:", selector, round(x), round(y))
        await self.page.mouse.click(x, y)
        await self.page.wait_for_timeout(settle_ms)
        return True

    async def click_xy(self, x: float, y: float, settle_ms: int = 220) -> None:
        await self.page.mouse.move(x, y)
        await self.page.evaluate("([x,y]) => { window.__cursorPos = [x,y]; }", [x, y])
        await self.page.wait_for_timeout(120)
        await self.page.mouse.click(x, y)
        await self.page.wait_for_timeout(settle_ms)

    async def tab(self, name: str) -> None:
        await self.click(f'.dock-tab[data-panel="{name}"]', 320)

    async def spot(self, selector: str, label: str, below: bool = False) -> None:
        await self.page.evaluate("([s,l,b]) => window.__spot(s,l,b)", [selector, label, below])

    async def unspot(self) -> None:
        await self.page.evaluate("() => window.__spotClear()")

    async def scroll(self, selector: str, offset: int = 0, smooth: bool = True, wait_ms: int = 900) -> None:
        await self.page.evaluate("([s,o,m]) => window.__scrollTo(s,o,m)", [selector, offset, smooth])
        await self.page.wait_for_timeout(wait_ms)

    async def scroll_top(self, smooth: bool = True) -> None:
        await self.page.evaluate("(m) => window.scrollTo({top:0, behavior: m ? 'smooth' : 'auto'})", smooth)
        await self.page.wait_for_timeout(1200 if smooth else 200)

    async def type(self, selector: str, text: str, delay: int = 55, clear: bool = True) -> None:
        await self.click(selector, 120)
        if clear:
            await self.page.keyboard.press("Control+A")
        await self.page.keyboard.type(text, delay=delay)
        await self.page.wait_for_timeout(180)

    async def fill(self, selector: str, value: str) -> None:
        await self.page.fill(selector, value)
        await self.page.wait_for_timeout(120)

    async def key(self, key: str) -> None:
        await self.page.keyboard.press(key)
        await self.page.wait_for_timeout(160)

    async def select(self, selector: str, value: str) -> None:
        await self.page.select_option(selector, value)
        await self.page.wait_for_timeout(220)

    async def eval(self, expression: str, arg=None):
        return await self.page.evaluate(expression, arg)


# --------------------------------------------------------------------------------------
# scene beats
# --------------------------------------------------------------------------------------
DEMO_SCROLL = 8  # .store-stage offset: display + control dock both visible


async def setup_demo(d: Director, tab: str | None = None) -> None:
    await d.scroll(".store-stage", DEMO_SCROLL, smooth=False, wait_ms=650)
    if tab:
        await d.eval(f'document.querySelector(\'.dock-tab[data-panel="{tab}"]\').click()')
        await d.wait(300)


async def overview(d: Director) -> None:
    await d.at(0.10)
    await d.spot(".spec-strip", "128 × 64 · 3 в 1 · Epson VFD · JSON", below=True)
    await d.at(0.44)
    await d.unspot()
    await d.at(0.84)
    await d.scroll(".functions-section", 40, smooth=True, wait_ms=1100)


async def modes(d: Director) -> None:
    await d.at(0.12)
    await d.spot("#signal", "01 — сигнальная лампа")
    await d.at(0.38)
    await d.spot("#customer", "02 — дисплей покупателя")
    await d.at(0.63)
    await d.spot("#ads", "03 — рекламный экран")
    await d.at(0.86)
    await d.unspot()


async def demo(d: Director) -> None:
    await d.at(0.05)
    await d.scroll("#demo", 56, smooth=True, wait_ms=1000)
    await d.at(0.16)
    await d.scroll(".store-stage", DEMO_SCROLL, smooth=True, wait_ms=1000)
    await d.at(0.36)
    await d.click("#playDemo", 400)
    await d.at(0.68)
    await d.spot(".port-status", "Статусы портов: что активно сейчас")
    await d.at(0.9)
    await d.unspot()


async def lamp(d: Director) -> None:
    await d.at(0.22)
    await d.click('[data-cmd="S2"]', 700)
    await d.at(0.38)
    await d.click('[data-cmd="S3"]', 700)
    await d.at(0.52)
    await d.click('[data-cmd="S0"]', 500)
    await d.at(0.60)
    await d.click("#lampFull", 300)
    await d.at(0.66)
    await d.fill("#lw", "72")
    await d.fill("#lh", "14")
    await d.fill("#lx", "24")
    await d.fill("#ly", "9")
    await d.at(0.78)
    await d.click('[data-cmd="S2"]', 900)
    await d.at(0.9)
    await d.click('[data-cmd="S0"]', 300)
    await d.eval('document.getElementById("lampFull").click()')


async def receipt(d: Director) -> None:
    await d.at(0.16)
    await d.click("#addItem", 500)
    await d.at(0.34)
    await d.click("#sendPos", 900)
    await d.at(0.52)
    await d.click("#addItem", 500)
    await d.at(0.64)
    await d.click("#sendPos", 900)
    await d.at(0.76)
    await d.spot("#posJson", "JSON-пакет: две строки и итог")
    await d.at(0.93)
    await d.unspot()


async def ads(d: Director) -> None:
    await d.at(0.18)
    await d.click('[data-ad="SHOW_SLIDE:bananas"]', 900)
    await d.at(0.36)
    await d.click('[data-ad="START_IDLE"]', 700)
    await d.at(0.52)
    await d.type("#tickerInput", "СВЕЖИЕ ФРУКТЫ · СКИДКА 20% ПО КАРТЕ · ", delay=45)
    await d.at(0.76)
    await d.click('[data-ad="STOP_IDLE"]', 800)
    await d.at(0.9)
    await d.click('[data-ad="START_IDLE"]', 500)


async def terminal(d: Director) -> None:
    await d.at(0.2)
    await d.type("#cliInput", "S2", delay=110)
    await d.key("Enter")
    await d.wait(600)
    await d.at(0.44)
    await d.select("#cliPort", "2")
    await d.type("#cliInput", "CLR", delay=110)
    await d.key("Enter")
    await d.wait(500)
    await d.at(0.66)
    await d.select("#cliPort", "3")
    await d.type("#cliInput", "START_IDLE", delay=55)
    await d.key("Enter")
    await d.wait(700)
    await d.at(0.88)
    await d.select("#cliPort", "1")
    await d.type("#cliInput", "S0", delay=110)
    await d.key("Enter")


async def studio(d: Director) -> None:
    await d.at(0.16)
    await d.click('[data-layout="qr"]', 700)
    await d.at(0.28)
    await d.click("#btnApplyPos", 600)
    await d.at(0.42)
    await d.click('#studioTabs button[data-stab="prog"]', 700)
    await d.at(0.55)
    await d.click('[data-add="htext"]', 800)
    await d.at(0.7)
    await d.click('#studioTabs button[data-stab="test"]', 800)
    await d.at(0.8)
    await d.click('.studio-foot [data-cmd="S2"]', 900)
    await d.at(0.93)
    await d.click('.studio-foot [data-cmd="S0"]', 300)


async def wrap(d: Director) -> None:
    await d.at(0.08)
    await d.click('.lang-switch button[data-lang="en"]', 900)
    await d.at(0.34)
    await d.click('.lang-switch button[data-lang="ru"]', 900)
    await d.at(0.54)
    await d.scroll_top(smooth=True)
    await d.at(0.72)
    await d.spot(".nav-cta", "Живой экран — откройте демо")
    await d.at(0.92)
    await d.unspot()


# --------------------------------------------------------------------------------------
# title cards
# --------------------------------------------------------------------------------------
CARD_CSS = r"""
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1920px;height:1080px;overflow:hidden;background:#0b0a08;color:#f4f1ea;
  font-family:'Manrope','Segoe UI',sans-serif}
body{
  background:
    radial-gradient(1000px 620px at 80% 58%, rgba(212,160,23,.16), transparent 68%),
    radial-gradient(720px 520px at 4% 104%, rgba(212,160,23,.10), transparent 70%),
    #0b0a08;
}
.grid{position:absolute;inset:0;opacity:.22;
  background-image:radial-gradient(rgba(244,241,234,.16) 1px, transparent 1px);
  background-size:26px 26px;
  -webkit-mask-image:linear-gradient(90deg,transparent 42%,#000 100%);
  mask-image:linear-gradient(90deg,transparent 42%,#000 100%);}
.glow{position:absolute;right:60px;top:250px;width:900px;height:540px;border-radius:50%;
  background:radial-gradient(closest-side,rgba(232,181,63,.26),rgba(232,181,63,0));
  filter:blur(26px);animation:pulse 7s ease-in-out infinite}
@keyframes pulse{0%,100%{opacity:.75;transform:scale(1)}50%{opacity:1;transform:scale(1.04)}}
.stage{position:absolute;inset:0;padding:92px 120px}
.brand{display:flex;align-items:center;gap:14px;font:600 15px/1 'IBM Plex Mono',monospace;
  letter-spacing:.22em;color:#f4f1ea;opacity:.9}
.brand i{display:block;width:16px;height:16px;border-radius:4px;background:#e8b53f;
  box-shadow:0 0 22px rgba(232,181,63,.55)}
.left{position:absolute;left:120px;top:50%;transform:translateY(-50%);width:880px}
.eyebrow{font:600 14px/1 'IBM Plex Mono',monospace;letter-spacing:.24em;color:#e8b53f;
  text-transform:uppercase;margin-bottom:26px}
h1{font-weight:800;font-size:88px;line-height:1.0;letter-spacing:-.045em;color:#f7f4ec}
h1 em{font-style:normal;color:#e8b53f}
.sub{margin-top:28px;max-width:620px;font-size:23px;line-height:1.5;color:#c2b8a8}
.chips{display:flex;gap:12px;margin-top:38px;flex-wrap:wrap}
.chip{display:inline-flex;align-items:center;gap:10px;padding:12px 20px;border-radius:999px;
  border:1px solid rgba(244,241,234,.16);background:rgba(255,255,255,.035);
  font-size:17px;font-weight:600;color:#e9e4d8}
.dot{width:9px;height:9px;border-radius:50%;display:block}
.dot.red{background:#ff3b30;box-shadow:0 0 12px rgba(255,59,48,.9)}
.dot.white{background:#f5f7ff;box-shadow:0 0 12px rgba(245,247,255,.9)}
.dot.amber{background:#ffd000;box-shadow:0 0 12px rgba(255,208,0,.9)}
.shot-wrap{position:absolute;right:64px;top:330px;width:840px;
  filter:drop-shadow(0 40px 60px rgba(0,0,0,.55))}
.shot{display:block;width:100%;transform:rotate(-2.4deg);border-radius:18px}
.shot-cap{position:absolute;right:112px;top:700px;font:500 14px/1 'IBM Plex Mono',monospace;
  letter-spacing:.16em;color:#8f8677;text-align:right}
.foot{position:absolute;left:122px;bottom:66px;font:500 14px/1 'IBM Plex Mono',monospace;
  letter-spacing:.18em;color:#8f8677}
.foot b{color:#c2b8a8;font-weight:500}
.outro-left{position:absolute;left:120px;top:50%;transform:translateY(-50%);width:1000px}
.url{display:inline-flex;align-items:center;gap:14px;margin-top:34px;padding:18px 26px;
  border-radius:14px;border:1px solid rgba(232,181,63,.4);background:rgba(232,181,63,.08);
  font:500 24px/1 'IBM Plex Mono',monospace;color:#f0d59a}
.url i{width:8px;height:8px;border-radius:50%;background:#e8b53f;box-shadow:0 0 14px #e8b53f}
.note{position:absolute;left:122px;bottom:66px;font:500 14px/1 'IBM Plex Mono',monospace;
  letter-spacing:.18em;color:#6f6759}
.right-list{position:absolute;right:130px;top:50%;transform:translateY(-50%);width:560px;
  display:flex;flex-direction:column;gap:18px}
.row{display:flex;align-items:center;gap:18px;padding:20px 24px;border-radius:16px;
  border:1px solid rgba(244,241,234,.1);background:rgba(255,255,255,.03)}
.row b{font:500 13px/1 'IBM Plex Mono',monospace;color:#8f8677;letter-spacing:.12em}
.row span{font-size:20px;font-weight:600}
.row .dot{margin-left:auto}
.play .eyebrow,.play h1,.play .sub,.play .chips,.play .shot-wrap,.play .url,.play .right-list{
  opacity:0;transform:translateY(26px);
  transition:opacity .75s ease,transform .95s cubic-bezier(.2,.8,.2,1)}
.play .eyebrow{opacity:1;transform:none;transition-delay:.05s}
.play h1{opacity:1;transform:none;transition-delay:.22s}
.play .sub{opacity:1;transform:none;transition-delay:.5s}
.play .chips{opacity:1;transform:none;transition-delay:.72s}
.play .shot-wrap{opacity:1;transform:none;transition-delay:.35s;transition-duration:1.3s}
.play .url{opacity:1;transform:none;transition-delay:.3s}
.play .right-list{opacity:1;transform:none;transition-delay:.5s}
"""

INTRO_HTML = r"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;600;700;800&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<style>__CSS__</style></head>
<body>
<div class="grid"></div><div class="glow"></div>
<div class="stage">
  <div class="brand"><i></i> SMART DISPLAY</div>
  <div class="left">
    <div class="eyebrow">Обучающий обзор · 10 глав</div>
    <h1>Прозрачный<br>экран на кассе</h1>
    <p class="sub">Три режима, три виртуальных порта и графический редактор — в одном устройстве.</p>
    <div class="chips">
      <span class="chip"><i class="dot red"></i>Сигнальная лампа</span>
      <span class="chip"><i class="dot white"></i>Дисплей чека</span>
      <span class="chip"><i class="dot amber"></i>Реклама</span>
    </div>
  </div>
  <div class="shot-wrap"><img class="shot" src="__DEVICE__" alt=""></div>
  <div class="shot-cap">128 × 64 · прозрачная матрица</div>
  <div class="foot"><b>INTERACTIVE DEMO</b> · ESPLED Studio Lite</div>
</div>
<script>window.__playCards = () => document.body.classList.add('play');</script>
</body></html>"""

OUTRO_HTML = r"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;600;700;800&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<style>__CSS__</style></head>
<body>
<div class="grid"></div><div class="glow" style="right:auto;left:760px;top:520px;width:800px"></div>
<div class="stage">
  <div class="brand"><i></i> SMART DISPLAY</div>
  <div class="outro-left">
    <div class="eyebrow">Спасибо за внимание</div>
    <h1>Попробуйте<br>демо сами</h1>
    <p class="sub">Интерактивный макет: прозрачный экран и эмулятор ESPLED Studio Lite.</p>
    <div class="url"><i></i>yadolov25.github.io/smart-customer-display-demo</div>
  </div>
  <div class="right-list">
    <div class="row"><b>01</b><span>Сигнальная лампа</span><i class="dot red"></i></div>
    <div class="row"><b>02</b><span>Дисплей чека</span><i class="dot white"></i></div>
    <div class="row"><b>03</b><span>Реклама в простое</span><i class="dot amber"></i></div>
  </div>
  <div class="note">ДЕМОНСТРАЦИЯ · НЕ ПРОШИВКА КОНТРОЛЛЕРА</div>
</div>
<script>window.__playCards = () => document.body.classList.add('play');</script>
</body></html>"""


def intro_html(device_uri: str) -> str:
    return INTRO_HTML.replace("__CSS__", CARD_CSS).replace("__DEVICE__", device_uri)


def outro_html() -> str:
    return OUTRO_HTML.replace("__CSS__", CARD_CSS)


LOWER_THIRD_CSS = r"""
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1920px;height:1080px;background:transparent;overflow:hidden;
  font-family:'Manrope','Segoe UI',sans-serif}
.lt{position:absolute;left:72px;bottom:64px;display:flex;align-items:stretch;gap:22px;
  padding:22px 34px 22px 24px;border-radius:18px;background:rgba(12,11,9,.88);
  border:1px solid rgba(244,241,234,.12);box-shadow:0 24px 60px rgba(0,0,0,.45)}
.bar{width:5px;border-radius:3px;background:#e8b53f;box-shadow:0 0 18px rgba(232,181,63,.5)}
.k{font:600 13px/1 'IBM Plex Mono',monospace;letter-spacing:.22em;color:#e8b53f;
  text-transform:uppercase;margin-bottom:12px}
.t{font-size:37px;font-weight:700;letter-spacing:-.02em;color:#f7f4ec}
"""


def lower_third_html(kicker: str, title: str) -> str:
    return f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@600;700;800&family=IBM+Plex+Mono:wght@500;600&display=swap" rel="stylesheet">
<style>{LOWER_THIRD_CSS}</style></head><body>
<div class="lt"><div class="bar"></div><div><div class="k">{kicker}</div><div class="t">{title}</div></div></div>
</body></html>"""


# --------------------------------------------------------------------------------------
# scene registry
# --------------------------------------------------------------------------------------
SCENES: list[Scene] = [
    Scene("intro", "00", "ВВЕДЕНИЕ", "Прозрачный экран на кассе", INTRO_TEXT, kind="card", overlay=False),
    Scene("overview", "01", "ЗНАКОМСТВО", "Что это за устройство", OVERVIEW_TEXT, run=overview),
    Scene("modes", "02", "РЕЖИМЫ", "Три режима на одной матрице", MODES_TEXT, run=modes,
          setup=lambda d: d.scroll(".functions-section", 40, smooth=False, wait_ms=600)),
    Scene("demo", "03", "ДЕМОНСТРАЦИЯ", "Вид со стороны покупателя", DEMO_TEXT, run=demo, url="demo.html"),
    Scene("lamp", "04", "ПОРТ 1", "Сигнальная лампа", LAMP_TEXT, run=lamp,
          setup=lambda d: setup_demo(d, "com1"), url="demo.html"),
    Scene("receipt", "05", "ПОРТ 2", "Дисплей чека", RECEIPT_TEXT, run=receipt,
          setup=lambda d: setup_demo(d, "com2"), url="demo.html"),
    Scene("ads", "06", "ПОРТ 3", "Реклама в простое", ADS_TEXT, run=ads,
          setup=lambda d: setup_demo(d, "com3"), url="demo.html"),
    Scene("terminal", "07", "ПРОТОКОЛ", "USB CDC-терминал", TERMINAL_TEXT, run=terminal,
          setup=lambda d: setup_demo(d, "cli"), url="demo.html"),
    Scene("studio", "08", "РЕДАКТОР", "ESPLED Studio Lite", STUDIO_TEXT, run=studio,
          setup=lambda d: d.scroll("#studio", 56, smooth=False, wait_ms=650), url="studio.html"),
    Scene("wrap", "09", "ФИНАЛ", "Язык и живое демо", WRAP_TEXT, run=wrap,
          setup=lambda d: d.scroll("#top", 0, smooth=False, wait_ms=300)),
    Scene("outro", "", "", "Попробуйте демо сами", "", kind="card", overlay=False, hold=5.6),
]

SCENES_BY_ID = {s.id: s for s in SCENES}


# --------------------------------------------------------------------------------------
# asset rendering
# --------------------------------------------------------------------------------------
async def render_cards_and_assets(browser) -> None:
    """Title cards, lower thirds, thumbnail and the device hero shot."""
    ctx = await browser.new_context(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
    page = await ctx.new_page()
    await page.add_init_script(INIT_JS)

    # device shot from the live site (2x for crispness)
    shot_ctx = await browser.new_context(
        viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=2
    )
    shot_page = await shot_ctx.new_page()
    await shot_page.goto(urljoin(DEFAULT_URL, "demo.html"), wait_until="networkidle")
    await shot_page.wait_for_timeout(1200)
    await shot_page.locator("#demo").scroll_into_view_if_needed()
    await shot_page.wait_for_timeout(900)
    await shot_page.locator(".device").screenshot(path=str(ASSET_DIR / "device.png"))
    await shot_ctx.close()
    device_uri = "data:image/png;base64," + base64.b64encode(
        (ASSET_DIR / "device.png").read_bytes()
    ).decode("ascii")

    # intro / outro cards
    for scene in SCENES:
        if scene.kind != "card":
            continue
        html = intro_html(device_uri) if scene.id == "intro" else outro_html()
        await page.set_content(html, wait_until="load")
        await page.wait_for_function("document.fonts.status === 'loaded'", timeout=30000)
        await page.wait_for_timeout(500)
        await page.evaluate("() => window.__playCards && window.__playCards()")
        await page.wait_for_timeout(2600)
        scene.card = html
        await page.screenshot(path=str(ASSET_DIR / f"card-{scene.id}.png"))
        if scene.id == "intro":
            await page.screenshot(path=str(OUT_DIR / "thumbnail.jpg"), type="jpeg", quality=92)

    # lower thirds (transparent)
    for scene in SCENES:
        if not scene.overlay:
            continue
        html = lower_third_html(f"Глава {scene.chapter} · {scene.kicker}", scene.title)
        await page.set_content(html, wait_until="load")
        await page.wait_for_function("document.fonts.status === 'loaded'", timeout=30000)
        await page.wait_for_timeout(250)
        await page.screenshot(
            path=str(ASSET_DIR / f"lower-{scene.id}.png"), omit_background=True
        )
    await ctx.close()


# --------------------------------------------------------------------------------------
# TTS
# --------------------------------------------------------------------------------------
async def synthesize_narration(scene: Scene, force: bool = False) -> float:
    import edge_tts

    if not scene.narration:
        scene.audio = None
        return 0.0
    digest = hashlib.sha1(f"{VOICE}|{RATE}|{PITCH}|{scene.narration}".encode()).hexdigest()[:10]
    mp3 = TTS_DIR / f"{scene.id}-{digest}.mp3"
    if force or not mp3.exists():
        print("  tts  %-8s -> %s" % (scene.id, mp3.name), flush=True)
        tmp = mp3.with_suffix(".part.mp3")
        last_error: Exception | None = None
        for attempt in range(1, 4):
            try:
                communicate = edge_tts.Communicate(scene.narration, VOICE, rate=RATE, pitch=PITCH)
                await asyncio.wait_for(communicate.save(str(tmp)), timeout=90)
                tmp.replace(mp3)
                last_error = None
                break
            except Exception as exc:  # noqa: BLE001 - network hiccups are expected
                last_error = exc
                tmp.unlink(missing_ok=True)
                print("    ! tts attempt %d failed: %s" % (attempt, exc), flush=True)
                await asyncio.sleep(2 * attempt)
        if last_error is not None:
            raise RuntimeError(f"TTS failed for {scene.id}: {last_error}")
    scene.audio = mp3
    return probe_duration(mp3)


# --------------------------------------------------------------------------------------
# recording
# --------------------------------------------------------------------------------------
def detect_sync_flash(webm: Path) -> float:
    """Return the timestamp right after the full-screen magenta sync flash."""
    fps = probe_fps(webm)
    proc = subprocess.run(
        [FFMPEG, "-v", "error", "-i", str(webm), "-vf", "scale=8:8",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    raw = proc.stdout
    frame_bytes = 8 * 8 * 3
    frames = [raw[i * frame_bytes:(i + 1) * frame_bytes] for i in range(len(raw) // frame_bytes)]
    magenta = [
        i for i, f in enumerate(frames)
        if f[0] > 185 and f[2] > 150 and f[1] < 85
    ]
    if not magenta:
        print("    ! sync flash not found")
        return 0.0
    return (magenta[-1] + 1) / fps


async def record_scene(
    browser, scene: Scene, scene_duration: float, force: bool = False, attempt: int = 1
) -> Path:
    raw_path = RAW_DIR / f"{scene.id}.webm"
    out_path = SCENE_DIR / f"{scene.id}.mp4"
    if raw_path.exists():
        raw_path.unlink()
    audio_mtime = scene.audio.stat().st_mtime if scene.audio else 0.0
    if out_path.exists() and not force and out_path.stat().st_mtime >= audio_mtime:
        print("  keep %-8s %.1fs" % (scene.id, scene_duration))
        return out_path

    record_dir = RAW_DIR / scene.id
    if record_dir.exists():
        shutil.rmtree(record_dir)
    record_dir.mkdir(parents=True)

    ctx = await browser.new_context(
        viewport={"width": WIDTH, "height": HEIGHT},
        record_video_dir=str(record_dir),
        record_video_size={"width": WIDTH, "height": HEIGHT},
    )
    page = await ctx.new_page()
    await page.add_init_script(INIT_JS)

    if scene.kind == "site":
        await page.goto(urljoin(DEFAULT_URL, scene.url), wait_until="networkidle", timeout=120000)
        await page.wait_for_function("document.fonts.status === 'loaded'", timeout=30000)
        await page.wait_for_timeout(700)
    else:
        await page.set_content(scene.card, wait_until="load")
        await page.add_script_tag(content=INIT_JS)
        await page.wait_for_function("document.fonts.status === 'loaded'", timeout=30000)
        await page.wait_for_timeout(500)

    d = Director(page, scene.audio and probe_duration(scene.audio) or 0.0)
    if scene.setup:
        await scene.setup(d)
    await page.wait_for_timeout(250)

    await page.evaluate("() => window.__markStart()")
    await page.wait_for_timeout(760)   # let the sync flash leave the frame
    d.start()
    if scene.run:
        await scene.run(d)

    # keep recording a touch past the target length
    remaining = scene_duration + 0.35 - (time.monotonic() - d.t0)
    if remaining > 0:
        await page.wait_for_timeout(remaining * 1000)
    await ctx.close()

    webms = sorted(record_dir.glob("*.webm"))
    if not webms:
        raise RuntimeError(f"no recording for {scene.id}")
    webms[0].replace(raw_path)
    shutil.rmtree(record_dir, ignore_errors=True)

    trim = detect_sync_flash(raw_path)
    if trim < 0.2:
        out_path.unlink(missing_ok=True)
        if attempt < 3:
            print("    ! retry %d for %s (sync flash missing)" % (attempt, scene.id))
            return await record_scene(
                browser, scene, scene_duration, force=True, attempt=attempt + 1
            )
        raise RuntimeError("sync flash missing for %s" % scene.id)
    print("  rec  %-8s trim=%.2fs  target=%.1fs" % (scene.id, trim, scene_duration))

    overlay = ASSET_DIR / f"lower-{scene.id}.png"
    filters = [
        f"[0:v]trim=start={trim:.3f}:duration={scene_duration:.3f},setpts=PTS-STARTPTS,"
        f"fps={FPS},scale={WIDTH}:{HEIGHT},setsar=1,format=yuv420p[v0]",
        f"[v0]fade=t=in:st=0:d=0.35,fade=t=out:st={max(0.0, scene_duration - 0.45):.3f}:d=0.45[v1]",
    ]
    cmd = [FFMPEG, "-y", "-i", str(raw_path)]
    if scene.overlay and overlay.exists():
        cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{scene_duration:.3f}", "-i", str(overlay)]
        filters.append(
            "[1:v]format=rgba,"
            "fade=t=in:st=0.45:d=0.40:alpha=1,"
            "fade=t=out:st=3.05:d=0.40:alpha=1[ov]"
        )
        filters.append("[v1][ov]overlay=0:0:shortest=1,format=yuv420p[v]")
    else:
        filters.append("[v1]null[v]")
    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", "[v]", "-t", f"{scene_duration:.3f}", "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-pix_fmt", "yuv420p", "-r", str(FPS), "-movflags", "+faststart",
        str(out_path),
    ]
    run(cmd)
    raw_path.unlink(missing_ok=True)
    return out_path


def scene_audio(scene: Scene, scene_duration: float) -> Path:
    wav = SCENE_DIR / f"{scene.id}.wav"
    if wav.exists() and scene.audio and wav.stat().st_mtime >= scene.audio.stat().st_mtime:
        return wav
    delay = int(LEAD * 1000)
    cmd = [FFMPEG, "-y"]
    if scene.audio:
        cmd += ["-i", str(scene.audio)]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono"]
    if scene.audio:
        af = f"adelay={delay}|{delay},apad"
    else:
        af = "apad"
    cmd += ["-af", af, "-t", f"{scene_duration:.3f}", "-ar", "48000", "-ac", "1",
            "-c:a", "pcm_s16le", str(wav)]
    run(cmd)
    return wav


# --------------------------------------------------------------------------------------
# subtitles
# --------------------------------------------------------------------------------------
def srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def split_cues(text: str, limit: int = 84) -> list[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text) if s.strip()]
    cues: list[str] = []
    for sentence in sentences:
        if len(sentence) <= limit:
            cues.append(sentence)
            continue
        words = sentence.split()
        total = len(sentence)
        parts_count = max(2, math.ceil(total / limit))
        ends: list[int] = []
        pos = 0
        for index, word in enumerate(words):
            pos += len(word) + (0 if index == 0 else 1)
            ends.append(pos)
        cuts: list[int] = []
        previous = 0
        for k in range(1, parts_count):
            target = total * k / parts_count
            low = previous + 1
            high = len(words) - (parts_count - k)
            best = min(range(low, high + 1), key=lambda j: abs(ends[j - 1] - target))
            cuts.append(best)
            previous = best
        start = 0
        for cut in cuts + [len(words)]:
            cues.append(" ".join(words[start:cut]))
            start = cut
    return cues


# Clean written forms for the subtitle track (the voice-over uses phonetic spellings).
CAPTIONS = {
    "overview": (
        "Перед нами интерактивный макет устройства. Прозрачная матрица 128 × 64 пикселя "
        "устанавливается в прикассовой зоне. Один контроллер STM32 поднимает три виртуальных "
        "COM-порта: сигнальная лампа, дисплей чека и рекламный плеер. Каналы работают "
        "параллельно, без конфликта прерываний."
    ),
    "lamp": (
        "Панель управления повторяет протокол порта. Вкладка «Лампа»: команда S2 включает "
        "красный сигнал, S3 — мигающий красный для вызова старшего, S0 выключает лампу. "
        "Снимем галочку «Весь экран» и зададим область прямоугольником: координаты X и Y, "
        "ширина и высота. Теперь лампа подсвечивает только нужный участок матрицы."
    ),
    "receipt": (
        "Вкладка «Чек». Каждый товар добавляется новой строкой, а кнопка «Отправить» передаёт "
        "пакет на дисплей. Справа формируется JSON: две строки — наименование с количеством "
        "и цена с итогом. Команда CLR очищает чек, а ESC/POS позволяет управлять курсором "
        "и выравниванием."
    ),
    "terminal": (
        "Вкладка «Протокол» — это USB CDC-терминал. Выберите порт, введите команду и нажмите "
        "Enter. Контроллер ответит «ок» и сразу обновит матрицу. Так удобно проверять команды "
        "без кассового программного обеспечения."
    ),
    "studio": (
        "И последний инструмент — ESPLED Studio Lite, эмулятор фирменного редактора. Здесь "
        "проект экрана 128 × 64, дерево слоёв и свойства. Вкладка «POS-терминал» настраивает "
        "область чека и макет, «Программа» собирает слои видео, текста и изображений, "
        "а «Тест экрана» повторяет настройки лампы и таблицу ASCII-команд."
    ),
    "wrap": (
        "Язык интерфейса переключается в шапке — русский и английский. Откройте демо по ссылке "
        "на GitHub и попробуйте сами. Спасибо за внимание!"
    ),
}


def write_srt(scenes: list[Scene], total: float) -> Path:
    path = OUT_DIR / "subtitles-ru.srt"
    entries: list[tuple[float, float, str]] = []
    start = 0.0
    for scene in scenes:
        dur = scene.duration
        text = CAPTIONS.get(scene.id, scene.narration)
        if text:
            cues = split_cues(text)
            speech_start = start + LEAD
            speech_end = start + LEAD + max(1.0, (dur - LEAD - TAIL) * 0.985)
            weights = [len(c) for c in cues]
            total_w = sum(weights) or 1
            cursor = speech_start
            for cue, weight in zip(cues, weights):
                span = (speech_end - speech_start) * weight / total_w
                entries.append((cursor, cursor + span, cue))
                cursor += span
        start += dur
    lines = []
    for i, (begin, end, cue) in enumerate(entries, 1):
        lines.append(str(i))
        lines.append(f"{srt_time(begin)} --> {srt_time(min(end, total))}")
        lines.append(cue)
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


# --------------------------------------------------------------------------------------
# server helper
# --------------------------------------------------------------------------------------
def url_reachable(url: str) -> bool:
    import http.client
    from urllib.parse import urlparse

    parsed = urlparse(url)
    try:
        conn = http.client.HTTPConnection(parsed.hostname, parsed.port or 80, timeout=2)
        conn.request("GET", parsed.path or "/")
        response = conn.getresponse()
        response.read()
        conn.close()
        return response.status == 200
    except Exception:
        return False


def ensure_site() -> subprocess.Popen | None:
    if url_reachable(DEFAULT_URL):
        return None
    example = DEFAULT_URL.split("/")[2]
    host, _, port = example.rpartition(":")
    proc = subprocess.Popen(
        [sys.executable, "-m", "http.server", port or "8765", "--bind", host or "127.0.0.1"],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    for _ in range(40):
        time.sleep(0.25)
        if url_reachable(DEFAULT_URL):
            print("  site  serving %s (pid %s)" % (DEFAULT_URL, proc.pid))
            return proc
    proc.terminate()
    raise RuntimeError("could not start local web server for " + DEFAULT_URL)


# --------------------------------------------------------------------------------------
# main build
# --------------------------------------------------------------------------------------
async def build(args) -> None:
    ensure_dirs()
    server = ensure_site()
    try:
        from playwright.async_api import async_playwright

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(channel="chrome")
            try:
                if args.cards_only:
                    await render_cards_and_assets(browser)
                    print("cards written to", ASSET_DIR)
                    return

                print("Rendering title cards, callouts and hero shot...")
                await render_cards_and_assets(browser)

                print("Synthesizing narration (%s)..." % VOICE)
                for scene in SCENES:
                    scene.duration = await synthesize_narration(scene, force=args.force)
                    scene.duration = math.ceil(
                        (scene.duration + LEAD + TAIL + scene.hold) * FPS
                    ) / FPS
                    if scene.audio:
                        print("  %-8s voice %.1fs  scene %.1fs" % (scene.id, probe_duration(scene.audio), scene.duration))

                selected = set(args.only.split(",")) if args.only else (
                    {args.preview} if args.preview else {s.id for s in SCENES}
                )
                print("Recording %d chapter(s)..." % len(selected))
                for scene in SCENES:
                    if scene.id not in selected:
                        continue
                    print(" -", scene.id)
                    await record_scene(browser, scene, scene.duration, force=args.force)
            finally:
                await browser.close()

        # audio tracks per scene
        audio_parts = []
        for scene in SCENES:
            audio_parts.append(scene_audio(scene, scene.duration))

        if args.preview:
            scene = SCENES_BY_ID[args.preview]
            preview = OUT_DIR / f"preview-{scene.id}.mp4"
            run([FFMPEG, "-y", "-i", str(SCENE_DIR / f"{scene.id}.mp4"),
                 "-i", str(SCENE_DIR / f"{scene.id}.wav"),
                 "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                 "-c:a", "aac", "-b:a", "192k", "-t", f"{scene.duration:.3f}",
                 "-movflags", "+faststart", str(preview)])
            print("Preview:", preview)
            return

        # concatenate video
        print("Concatenating...")
        video_list = WORK / "video_list.txt"
        video_list.write_text(
            "".join(f"file '{ (SCENE_DIR / (s.id + '.mp4')).as_posix() }'\n" for s in SCENES),
            encoding="utf-8",
        )
        concatenated = WORK / "video-without-audio.mp4"
        run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(video_list),
             "-c", "copy", str(concatenated)])

        audio_list = WORK / "audio_list.txt"
        audio_list.write_text(
            "".join(f"file '{p.as_posix()}'\n" for p in audio_parts), encoding="utf-8"
        )
        narration_wav = WORK / "narration.wav"
        run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(audio_list),
             "-c", "copy", str(narration_wav)])

        total = sum(s.duration for s in SCENES)
        final = OUT_DIR / "smart-display-tutorial.mp4"
        print("Muxing final video (%.1fs)..." % total)
        run([
            FFMPEG, "-y", "-i", str(concatenated), "-i", str(narration_wav),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy",
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-ar", "48000", "-c:a", "aac", "-b:a", "192k",
            "-t", f"{total:.3f}", "-movflags", "+faststart",
            "-metadata", "title=Smart-дисплей покупателя — обучающее видео",
            "-metadata", "comment=Интерактивный макет прозрачного дисплея: три порта и ESPLED Studio Lite",
            str(final),
        ])

        # standalone voice-over mp3
        run([FFMPEG, "-y", "-i", str(narration_wav), "-c:a", "libmp3lame", "-b:a", "160k",
             str(OUT_DIR / "narration.mp3")])

        srt = write_srt([s for s in SCENES if s.duration], total)
        print("Done:", final)
        print("Duration: %.1f s   Size: %.1f MB" % (probe_duration(final), final.stat().st_size / 1024 / 1024))
        print("Subtitles:", srt)
    finally:
        if server:
            server.terminate()


def parse_args():
    parser = argparse.ArgumentParser(description="Build the Smart display tutorial video")
    parser.add_argument("--only", help="comma separated scene ids to re-record", default="")
    parser.add_argument("--force", action="store_true", help="re-synthesize and re-record everything")
    parser.add_argument("--force-cards", action="store_true", help="re-render title cards")
    parser.add_argument("--cards-only", action="store_true", help="only render cards and assets")
    parser.add_argument("--preview", help="build a single chapter to docs/video/preview-<id>.mp4")
    return parser.parse_args()


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    asyncio.run(build(parse_args()))
