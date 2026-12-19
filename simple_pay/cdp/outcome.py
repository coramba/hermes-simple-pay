"""Post-submit watcher: succeeded / failed / awaiting_3ds / unknown."""
import re
import time

from .client import CdpError

_3DS_URL = re.compile(r"\bacs\b|3ds|3d.?secure|three.?d|challenge|securecode", re.I)
_3DS_TEXT = re.compile(r"3-?d ?secure|verified by visa|id check|securecode|(bank|banking) app", re.I)
_OK_URL = re.compile(r"success|confirmation|thank|order-received|danke|merci|gracias", re.I)
_OK_TEXT = re.compile(
    r"thank you|thanks for your|order (is )?(confirmed|received|placed)|payment (was )?(successful|received|complete)"
    r"|vielen dank|danke für|bestellung (ist )?(eingegangen|bestätigt)|zahlung erfolgreich"
    r"|спасибо|заказ (оформлен|принят|подтвержд)|оплата (прошла|успешн)|дякуємо|замовлення (оформлено|прийнято)"
    r"|hvala za|naročilo (je )?(oddano|potrjeno)|ďakujeme|objednávka (bola )?(prijatá|potvrdená)"
    r"|merci pour|commande confirmée|gracias por|pedido confirmado|grazie per|ordine confermato|dziękujemy"
    r"|(order|bestell|заказ|замовлення|naročil|objednávk|commande|pedido|ordine|zamówieni)\w*\s*"
    r"(no\.?|nr\.?|number|nummer|номер|№|#|:)\s*[:#]?\s*[A-Z0-9][A-Z0-9-]{3,}", re.I)
_FAIL_TEXT = re.compile(
    r"declined|was denied|payment failed|card was not|insufficient funds|try another card|transaction failed"
    r"|abgelehnt|fehlgeschlagen|отклон|не удалось|ошибка оплаты|відхил|не вдалося|zavrnjen|neuspe|zamietnut|neúspeš"
    r"|refusée|échou|rechazad|rifiutat|non riuscit|odrzucon|nieudan", re.I)


def classify(urls, text):
    """urls[0] is the top page URL; the rest are frame URLs/src."""
    if _3DS_URL.search(" ".join(u for u in urls if "captcha" not in u)) or _3DS_TEXT.search(text):
        return "awaiting_3ds"
    if _FAIL_TEXT.search(text):
        return "failed"
    if _OK_URL.search(urls[0]) or _OK_TEXT.search(text):
        return "succeeded"
    return "unknown"


_SNAPSHOT_JS = """[location.href, document.body ? document.body.innerText.slice(0, 50000) : '',
  [...document.querySelectorAll('iframe')].map(f => f.src + ' ' + f.name)]"""


def _snapshot(page):
    urls, texts = [], []
    for sid in page.frames():
        try:
            href, text, srcs = page.evaluate(sid, _SNAPSHOT_JS)
        except (CdpError, TypeError):
            continue  # navigating or detached
        urls += [href, *srcs]
        texts.append(text)
    return urls or [""], "\n".join(texts)


def watch(page, timeout_s, poll_s=0.5, wait_3ds=False):
    """Poll until a final status. awaiting_3ds returns at once unless wait_3ds (then it is final only on timeout)."""
    deadline = time.monotonic() + timeout_s
    while True:
        status = classify(*_snapshot(page))
        if status in ("succeeded", "failed") or (status == "awaiting_3ds" and not wait_3ds):
            return status
        if time.monotonic() >= deadline:
            return status
        time.sleep(poll_s)
