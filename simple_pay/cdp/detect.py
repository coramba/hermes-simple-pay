"""Card-field, submit-button and page-total discovery across all frame sessions."""
import json
import re
import time
from dataclasses import dataclass
from decimal import Decimal

from .client import CdpError, FieldsNotFound

# Resolves "css >>> css" (same-origin iframe chain) to {e, x, y}: element + offset of its document.
_RESOLVE = """const R = sel => { let d = document, e = null, x = 0, y = 0;
  for (const p of sel.split(' >>> ')) {
    if (e) { const r = e.getBoundingClientRect(); x += r.left + e.clientLeft; y += r.top + e.clientTop;
             d = e.contentDocument; if (!d) return null; }
    e = d.querySelector(p); if (!e) return null;
  }
  return {e, x, y}; };"""

_PAY = r"/pay|bezahl|zahlen|kaufen|оплат|сплат|купить|plač|zaplat|pagar|paga|płac|zapłać|buy|order|purchase|checkout|submit|confirm|bestätig|подтверд|donat|spende|пожертв|пожертву|darova|daruj|donner|donar|dona/i"

_DETECT_JS = """(hints, submitHint) => {
  const RX = {
    number: /card.?(num|no\\b)|cc.?num|cardnumber|kartennummer|номер.{0,12}карт|[čc][ií]slo.{0,8}kart|[šs]tevilka.{0,8}kartic|num[ée]ro.{0,8}carte|n[úu]mero.{0,8}(tarjeta|carta)|numer.{0,8}karty|\\bpan\\b/i,
    cvc: /cvc|cvv|csc|cvn|security.?code|card.?code|prüf|sicherheits|код.{0,12}(безопас|карт)|kontroln|varnostn|bezpečnost|cryptogram|c[óo]digo de seguridad|codice di sicurezza|kod.{0,4}(bezpiecz|cvc)/i,
    exp: /mm\\s*\\/\\s*(yy|jj|гг|рр|rr|aa)|expir|\\bexp\\b|exp.?date|ablauf|gültig|valid|срок|термін|дійсн|platnost|veljavn|caducidad|vencimiento|scadenza|ważn/i,
    exp_month: /month|monat|месяц|місяць|mesec|mesiac|\\bmois|\\bmes\\b|\\bmese|miesi|\\bmm\\b/i,
    exp_year: /year|jahr|год(?!ен)|рік|\\bleto\\b|\\brok\\b|ann[ée]e|\\baño|\\banno|\\byy(yy)?\\b|\\bjj(jj)?\\b/i,
    name: /name.?on.?card|holder|cc.?name|inhaber|владел|власник|imetnik|držiteľ|titulaire|titular|intestatario|właściciel/i,
  };
  const AC = {'cc-number': 'number', 'cc-exp': 'exp', 'cc-exp-month': 'exp_month', 'cc-exp-year': 'exp_year', 'cc-csc': 'cvc', 'cc-name': 'name'};
  const PAY = """ + _PAY + """;
  const psp = /stripe|adyen|braintree|checkout\\.com|mollie|worldpay|paypal/i.test(location.hostname + ' ' + window.name) ? 5 : 0;
  const top = window === window.top ? 5 : 0;
  const vis = e => { const r = e.getBoundingClientRect(), s = e.ownerDocument.defaultView.getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.opacity !== '0' && !e.disabled
      && e.tabIndex >= 0 && e.getAttribute('aria-hidden') !== 'true'; };  // skips autofill decoys (Adyen acDtField)
  const css = e => { const parts = [];
    for (; e && e !== e.ownerDocument.documentElement; e = e.parentElement) {
      if (e.id && e.ownerDocument.querySelectorAll('#' + CSS.escape(e.id)).length === 1) { parts.unshift('#' + CSS.escape(e.id)); break; }
      let i = 1; for (let s = e.previousElementSibling; s; s = s.previousElementSibling) if (s.tagName === e.tagName) i++;
      parts.unshift(e.tagName.toLowerCase() + ':nth-of-type(' + i + ')');
    }
    return parts.join(' > '); };
  const label = e => [e.name, e.id, e.placeholder, e.getAttribute('aria-label'), e.title,
    ...[...(e.labels || [])].map(l => l.innerText),
    ...(e.getAttribute('aria-labelledby') || '').split(/\\s+/).map(id => id && e.ownerDocument.getElementById(id)?.innerText)
  ].filter(Boolean).join(' ');
  const out = [];
  const walk = (doc, prefix) => {
    const add = (kind, score, e) => out.push({kind, score: score + psp, selector: prefix + css(e), tag: e.tagName.toLowerCase()});
    for (const e of doc.querySelectorAll('input, select')) {
      if (/hidden|submit|button|checkbox|radio|image|file|reset/.test(e.type) || !vis(e)) continue;
      const t = label(e), sel = e.tagName === 'SELECT', n = out.length;
      for (const tok of (e.getAttribute('autocomplete') || '').toLowerCase().split(/\\s+/)) if (AC[tok]) add(AC[tok], 100, e);
      if (!sel && RX.number.test(t)) add('number', 50, e);
      if (!sel && RX.cvc.test(t)) add('cvc', 50, e);
      if (!sel && RX.name.test(t)) add('name', 40, e);
      if (/mm\\s*\\/\\s*\\w/i.test(t) && !sel) add('exp', 45, e);
      else if (RX.exp_month.test(t)) add('exp_month', 45, e);
      else if (RX.exp_year.test(t)) add('exp_year', 45, e);
      else if (!sel && RX.exp.test(t)) add('exp', 45, e);
      const ml = e.maxLength;
      if (out.length === n && !sel && (e.inputMode === 'numeric' || e.type === 'tel') && ml > 0)
        if (ml >= 13 && ml <= 23) add('number', 10, e); else if (ml <= 4 && ml >= 3) add('cvc', 10, e); else if (ml <= 7 && ml >= 5) add('exp', 10, e);
    }
    for (const [kind, q] of Object.entries(hints)) {
      try { const e = doc.querySelector(q); if (e && vis(e)) add(kind, 1000, e); } catch (_) {}
    }
    let hinted = null; try { hinted = submitHint && doc.querySelector(submitHint); } catch (_) {}
    for (const e of doc.querySelectorAll('button, input[type=submit], input[type=button], [role=button]')) {
      if (!vis(e)) continue;
      const t = (e.innerText || e.value || e.getAttribute('aria-label') || '').trim();
      let s = e === hinted ? 1000 : submitHint && t.toLowerCase().includes(submitHint.toLowerCase()) ? 500 : PAY.test(t) ? 30 : 0;
      if (s) add('submit', s + (e.type === 'submit' ? 10 : 0) + top, e);
    }
    for (const f of doc.querySelectorAll('iframe')) {
      let d = null; try { d = f.contentDocument; } catch (_) {}
      if (d) walk(d, prefix + css(f) + ' >>> ');
    }
  };
  walk(document, '');
  return {origin: location.origin, items: out};
}"""

_TOTAL_JS = """() => {
  const PAY = """ + _PAY + """, TOT = /total|summe|gesamt|betrag|итого|всего|сумма|сума|разом|skupaj|spolu|celkom|montant|importe|totale|razem|amount/i;
  const txt = e => (e.innerText || e.value || '').trim().slice(0, 200), out = [];
  for (const e of document.querySelectorAll('button, input[type=submit], [role=button]')) if (PAY.test(txt(e))) out.push(txt(e));
  for (const e of document.querySelectorAll('[id*=total i], [class*=total i], [id*=amount i], [class*=amount i], [data-total], [data-amount]')) out.push(txt(e));
  for (const e of document.querySelectorAll('body *'))
    if ([...e.childNodes].some(n => n.nodeType === 3 && TOT.test(n.data))) out.push(txt(e), txt(e.parentElement));
  return out;
}"""

CARD_KINDS = ("number", "exp", "exp_month", "exp_year", "cvc", "name")


@dataclass(frozen=True)
class FieldRef:
    kind: str
    session_id: str
    frame_origin: str
    selector: str  # unique CSS path; same-origin iframe hops joined by " >>> "
    tag: str = "input"


@dataclass
class Fields:
    refs: dict  # kind -> FieldRef
    submit: FieldRef | None = None

    def signature(self):
        return tuple(sorted((k, r.frame_origin) for k, r in self.refs.items()))


def call_on(page, ref, fn, *args):
    """Run JS `fn(element, *args)` on the element `ref` points to; None if it is gone."""
    expr = f"(() => {{ {_RESOLVE} const h = R({json.dumps(ref.selector)}); return h ? ({fn})(h.e, ...{json.dumps(args)}) : null; }})()"
    return page.evaluate(ref.session_id, expr)


def find_fields(page, field_hints=None, submit_hint=None, wait=0.0):
    """The card fields in the page and its iframes. With `wait`, keep looking that many seconds while some are
    missing: payment providers often build their card iframes after the page has loaded, or rebuild them after
    another field was edited."""
    deadline = time.monotonic() + wait
    while True:
        try:
            return _find_fields(page, field_hints, submit_hint)
        except FieldsNotFound:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.5)


def _find_fields(page, field_hints, submit_hint):
    cands, searched = [], []
    for sid in page.frames():
        try:
            r = page.evaluate(sid, f"({_DETECT_JS})({json.dumps(field_hints or {})}, {json.dumps(submit_hint)})")
        except CdpError:
            searched.append("(unreadable)")
            continue  # frame navigating or detached
        searched.append(r["origin"])
        cands += [(it["score"], FieldRef(it["kind"], sid, r["origin"], it["selector"], it["tag"])) for it in r["items"]]
    cands.sort(key=lambda c: -c[0])
    refs, used, submit = {}, set(), None
    for _, ref in cands:
        if ref.kind == "submit":
            submit = submit or ref
        elif ref.kind not in refs and (ref.session_id, ref.selector) not in used:
            refs[ref.kind] = ref
            used.add((ref.session_id, ref.selector))
    if "exp_month" in refs and "exp_year" in refs:
        refs.pop("exp", None)
    else:
        refs.pop("exp_month", None)
        refs.pop("exp_year", None)
    missing = [k for k in ("number", "exp", "cvc") if k not in refs and not (k == "exp" and "exp_month" in refs)]
    if missing:
        raise FieldsNotFound(missing, searched)
    return Fields(refs, submit)


def element_box(page, ref):
    """Scroll the element into view; return (x, y, w, h) in top-page viewport coordinates."""
    box = call_on(page, ref, f"""e => {{ e.scrollIntoView({{block: 'center', behavior: 'instant'}});
        {_RESOLVE} const h = R({json.dumps(ref.selector)}), r = h.e.getBoundingClientRect();
        return [h.x + r.left, h.y + r.top, r.width, r.height]; }}""")
    if not box:
        raise CdpError(f"{ref.kind} field is gone")
    x, y, w, h = box
    session = ref.session_id
    while session != page.session:  # add OOPIF owner offsets up the chain
        parent = page.parents[session]
        frame_id = page.send("Page.getFrameTree", session=session)["frameTree"]["frame"]["id"]
        node = page.send("DOM.getFrameOwner", {"frameId": frame_id}, parent)["backendNodeId"]
        quad = page.send("DOM.getBoxModel", {"backendNodeId": node}, parent)["model"]["content"]
        x, y, session = x + quad[0], y + quad[1], parent
    return x, y, w, h


_CODES = "EUR|USD|GBP|CHF|PLN|CZK|RUB|UAH|SEK|NOK|DKK|HUF|RON|BGN|JPY|CAD|AUD"
_SYMBOLS = {"€": "EUR", "$": "USD", "£": "GBP", "¥": "JPY", "₽": "RUB", "₴": "UAH", "zł": "PLN", "kč": "CZK"}
_CUR = rf"(?:\b(?:{_CODES})\b|[€$£¥₽₴]|zł|Kč)"
_NUM = r"(?:\d{1,3}(?:[   .,']\d{3})*(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)(?!\d)"
_MONEY = re.compile(rf"(?P<c1>{_CUR})\s*(?P<n1>{_NUM})|(?P<n2>{_NUM})\s*(?P<c2>{_CUR})")
_BARE = re.compile(r"\d[\d   .,']*[.,]\d{2}(?!\d)")


def _to_decimal(num):
    s = re.sub(r"[\s'  ]", "", num)
    m = re.fullmatch(r"(.*?)[.,](\d{1,2})", s)
    whole, frac = (m[1], m[2]) if m else (s, "0")
    return Decimal(f"{re.sub(r'[.,]', '', whole)}.{frac}")


def parse_money(text):
    """'12,50 €' / '€12.50' / 'EUR 1 234,56' / '$1,234.56' -> (Decimal, currency|None), or None."""
    if m := _MONEY.search(text):
        cur = m["c1"] or m["c2"]
        return _to_decimal(m["n1"] or m["n2"]), _SYMBOLS.get(cur.lower(), cur.upper())
    if m := _BARE.search(text):
        return _to_decimal(m[0]), None
    return None


def page_total(page):
    for text in page.evaluate(page.session, f"({_TOTAL_JS})()") or []:
        if money := parse_money(text):
            return money
    return None
