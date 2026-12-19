"""Hide card inputs from screenshots; clear them on failure."""

from .client import CdpError
from .detect import call_on

_STYLE = ("-webkit-text-security:disc !important; color:transparent !important;"
          " text-shadow:none !important; caret-color:transparent !important")

_APPLY_JS = """(e, css) => { const d = e.ownerDocument; let s = d.getElementById('__sp_mask');
  if (!s) { s = d.createElement('style'); s.id = '__sp_mask'; (d.head || d.documentElement).appendChild(s); }
  s.textContent += css; return true; }"""

# Native setter so framework-controlled inputs (React etc.) see the change.
_CLEAR_JS = """e => { const set = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), 'value').set;
  set.call(e, ''); for (const t of ['input', 'change']) e.dispatchEvent(new Event(t, {bubbles: true})); return true; }"""


def apply(page, fields):
    for ref in fields.refs.values():
        css = f"{ref.selector.split(' >>> ')[-1]} {{ {_STYLE} }}\n"
        call_on(page, ref, _APPLY_JS, css)


def clear(page, fields):
    for ref in fields.refs.values():
        try:
            call_on(page, ref, _CLEAR_JS)
        except CdpError:
            pass  # frame gone: nothing left to clear


def fields_gone(page, fields):
    for ref in fields.refs.values():
        try:
            if call_on(page, ref, "e => true"):
                return False
        except CdpError:
            pass
    return True
