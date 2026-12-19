"""Trusted, human-like mouse and keyboard input. All Input.* goes to the top page session."""
import random
import time

from .client import FillError
from .detect import CARD_KINDS, call_on, element_box

_SPECIAL = {" ": ("Space", 32), "/": ("Slash", 191), "-": ("Minus", 189), ".": ("Period", 190)}

# Picks the <select> option whose value or text number equals `want` (or its last two digits).
_SELECT_JS = """(e, want) => {
  const w = +want, num = s => +((s.match(/\\d+/) || ['x'])[0]);
  const o = [...e.options].find(o => [o.value, o.text].some(s => num(s) === w || num(s) === w % 100));
  if (!o) return false;
  e.value = o.value;
  for (const t of ['input', 'change']) e.dispatchEvent(new Event(t, {bubbles: true}));
  return true; }"""


def _mouse(page, type_, x, y, **kw):
    page.send("Input.dispatchMouseEvent", {"type": type_, "x": x, "y": y, **kw}, page.session)


def click(page, ref):
    x, y, w, h = element_box(page, ref)
    tx, ty = x + w * random.uniform(0.25, 0.75), y + h * random.uniform(0.3, 0.7)
    (sx, sy), steps = page.pointer, random.randint(8, 20)
    # quadratic Bezier with a random control point, smoothstep easing, ±1px jitter
    cx, cy = (sx + tx) / 2 + random.uniform(-80, 80), (sy + ty) / 2 + random.uniform(-60, 60)
    for i in range(1, steps + 1):
        t = i / steps
        t = t * t * (3 - 2 * t)
        px = (1 - t) ** 2 * sx + 2 * (1 - t) * t * cx + t * t * tx
        py = (1 - t) ** 2 * sy + 2 * (1 - t) * t * cy + t * t * ty
        if i < steps:
            px, py = px + random.uniform(-1, 1), py + random.uniform(-1, 1)
        _mouse(page, "mouseMoved", px, py)
        time.sleep(random.uniform(0.008, 0.025))
    page.pointer = (tx, ty)
    time.sleep(random.uniform(0.05, 0.15))
    _mouse(page, "mousePressed", tx, ty, button="left", buttons=1, clickCount=1)
    time.sleep(random.uniform(0.04, 0.12))
    _mouse(page, "mouseReleased", tx, ty, button="left", buttons=0, clickCount=1)


def _key_params(ch):
    if ch.isdigit():
        return {"key": ch, "code": f"Digit{ch}", "windowsVirtualKeyCode": ord(ch)}
    if ch.isascii() and ch.isalpha():
        return {"key": ch, "code": f"Key{ch.upper()}", "windowsVirtualKeyCode": ord(ch.upper())}
    code, vk = _SPECIAL.get(ch, ("", 0))
    return {"key": ch, "code": code, "windowsVirtualKeyCode": vk}


def _press(page, key, code, vk):
    params = {"key": key, "code": code, "windowsVirtualKeyCode": vk}
    page.send("Input.dispatchKeyEvent", {"type": "rawKeyDown", **params}, page.session)
    page.send("Input.dispatchKeyEvent", {"type": "keyUp", **params}, page.session)


def _select_all(page):
    """Ctrl+A, so typing replaces a value the field already holds (e.g. a name the agent filled)."""
    params = {"key": "a", "code": "KeyA", "windowsVirtualKeyCode": 65, "modifiers": 2}
    page.send("Input.dispatchKeyEvent", {"type": "rawKeyDown", "commands": ["selectAll"], **params}, page.session)
    page.send("Input.dispatchKeyEvent", {"type": "keyUp", **params}, page.session)
    time.sleep(random.uniform(0.06, 0.15))


def type_text(page, text, delay_ms=(60, 180)):
    digits = 0
    for i, ch in enumerate(text):
        params = _key_params(ch)
        page.send("Input.dispatchKeyEvent", {"type": "keyDown", "text": ch, **params}, page.session)
        time.sleep(random.uniform(0.02, 0.05))
        page.send("Input.dispatchKeyEvent", {"type": "keyUp", **params}, page.session)
        if i == len(text) - 1:
            break
        pause = random.uniform(*delay_ms) / 1000
        digits += ch.isdigit()
        if ch.isdigit() and digits % 4 == 0:
            pause += random.uniform(0.15, 0.35)
        if random.random() < 0.05:
            pause += random.uniform(0.3, 0.8)
        time.sleep(pause)


def fill(page, fields, values, delay_ms=(60, 180)):
    """Click and type each detected field present in `values` (keys = kinds). Raises FillError(kind)."""
    for kind in CARD_KINDS:
        ref = fields.refs.get(kind)
        if not ref or kind not in values:
            continue
        value = values[kind]
        click(page, ref)
        if ref.tag == "select":
            _press(page, "Escape", "Escape", 27)  # close the native popup, then pick the option
            ok = call_on(page, ref, _SELECT_JS, "".join(filter(str.isdigit, value)))
        else:
            _select_all(page)
            type_text(page, value, delay_ms)
            got = call_on(page, ref, "e => [(e.value.match(/\\d/g) || []).length, e.value.trim().length]")
            ok = got and (got[1] == len(value.strip()) if kind == "name" else got[0] == sum(map(str.isdigit, value)))
        if not ok:
            raise FillError(kind)
        time.sleep(random.uniform(0.2, 0.6))
