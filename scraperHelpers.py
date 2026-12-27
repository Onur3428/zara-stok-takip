"""Read stock per size from the product pages of the supported stores.

Every reader returns a dict of {requested size: True | False | None}:
True = in stock, False = confirmed out of stock, None = could not be read.
"""

import re
import time
from urllib.parse import urlparse


NO_SIZE_MARKER = "-"

_STORE_DOMAINS = {
    "zara": "zara.com",
    "bershka": "bershka.com",
    "mango": "mango.com",
}

_ONE_SIZE_LABELS = {
    "-", "bedensiz", "standart", "standard", "tek beden", "tek ebat", "one size", "onesize",
    "einheitsgrösse", "talla única", "talla unica", "taille unique", "taglia unica",
}

# Button texts are compared after _fold(), so these are lower case with a plain "i".
_WISHLIST_WORDS = ("favori", "favorit", "favour", "wishlist", "wish list", "wunschliste", "merkliste")
_SOLD_OUT_WORDS = (
    "tükendi", "haber ver", "sold out", "out of stock", "notify", "ausverkauft",
    "benachrichtig", "agotado", "épuisé", "esaurito",
)
_ADD_WORDS = (
    "ekle", "add to", "warenkorb", "einkaufstasche", "hinzufügen", "añadir", "ajouter", "aggiungi",
)


def detect_store(url):
    """Return the store a product link belongs to, or None if it is not supported."""
    host = (urlparse(url or "").hostname or "").lower()
    for store, domain in _STORE_DOMAINS.items():
        if host == domain or host.endswith("." + domain):
            return store
    return None


def _fold(text):
    return " ".join((text or "").replace("İ", "i").replace("ı", "i").casefold().split())


def is_one_size(label):
    return _fold(label) in _ONE_SIZE_LABELS


def _size_tokens(label):
    return [token for token in re.split(r"[\s()/\-]+", (label or "").upper()) if token]


def _rows_for_size(rows, size):
    """Prefer an exact label; otherwise accept combined ones such as "S (36)" or "S-M"."""
    if size == NO_SIZE_MARKER:
        if len({label for label, _ in rows}) == 1:
            return rows
        return [row for row in rows if is_one_size(row[0])]

    requested = _size_tokens(size)
    exact = [row for row in rows if _size_tokens(row[0]) == requested]
    if exact or len(requested) != 1:
        return exact
    return [row for row in rows if requested[0] in _size_tokens(row[0])]


def match_sizes(rows, sizes):
    """Map every requested size to its stock state, given (label, state) rows from a page."""
    results = {}
    for size in sizes:
        states = [state for _, state in _rows_for_size(rows, size)]
        if True in states:
            results[size] = True
        elif states and all(state is False for state in states):
            results[size] = False
        else:
            results[size] = None
    return results


def _poll(read, timeout, settle, stop_event):
    """Call read() until every size is known and has stayed the same for `settle` seconds.

    The settle time keeps a half-rendered page from being taken for the final state.
    """
    deadline = time.monotonic() + timeout
    previous, since = None, time.monotonic()
    while True:
        results = read()
        now = time.monotonic()
        if results != previous:
            previous, since = results, now
        conclusive = None not in results.values()
        if (conclusive and now - since >= settle) or now >= deadline:
            return results
        if stop_event is not None and stop_event.is_set():
            return results
        time.sleep(0.25)


def _describe(rows):
    names = {True: "stokta", False: "yok", None: "bilinmiyor"}
    return ", ".join(f"{label or '?'} ({names[state]})" for label, state in rows)


def _log_outcome(log, store, driver, rows, results):
    if rows:
        log(f"{store} bedenleri: {_describe(rows)}")
    elif None in results.values():
        log(f"{store}: beden bilgisi yüklenmedi. Sayfa başlığı: {driver.title!r}")
    if results.get(NO_SIZE_MARKER, False) is None and len(rows) > 1:
        log("Bu ürünün bedenleri var; '-' yerine bir beden seçin.")


# --- Zara -------------------------------------------------------------------

_ZARA_STATES = {
    "size-in-stock": True,
    "size-low-on-stock": True,
    "InStock": True,
    "LimitedAvailability": True,
    "size-out-of-stock": False,
    "size-coming-soon": False,
    "OutOfStock": False,
    "SoldOut": False,
}

# Read hidden size labels and structured product data without interacting with the page.
_ZARA_SIZES = """
const rows = [];
for (const button of document.querySelectorAll('.size-selector-sizes button[data-qa-action^="size-"], .size-selector-sizes-size__button')) {
    const label = button.querySelector('[data-qa-qualifier="size-selector-sizes-size-label"]');
    if (label) rows.push([label.textContent.trim(), button.getAttribute('data-qa-action')]);
}
return rows;
"""

_ZARA_PRODUCT_DATA = """
const rows = [];
const products = [];
for (const script of document.querySelectorAll('script[type="application/ld+json"]')) {
    let data;
    try { data = JSON.parse(script.textContent); } catch { continue; }
    for (const node of [data].flat()) {
        for (const p of node?.['@graph'] || [node]) {
            if (['Product', 'ProductGroup'].includes(p?.['@type'])) products.push(p);
        }
    }
}
if (products.length !== 1) return [];
const product = products[0];
const variants = [product.hasVariant || product].flat();
// With several colours listed, keep the one this link is for: "v1" identifies it in every offer URL.
const colour = url => { try { return new URL(url, location.href).searchParams.get('v1'); } catch { return null; } };
const severalColours = new Set(variants.map(v => v.color)).size > 1;
const wanted = new URLSearchParams(location.search).get('v1');
if (severalColours && !wanted) return [];
for (const variant of variants) {
    for (const offer of [variant.offers || []].flat()) {
        if (severalColours && (!offer.url || colour(offer.url) !== wanted)) continue;
        const size = offer.size ?? variant.size;
        if (Array.isArray(size) || offer['@type'] === 'AggregateOffer') continue;
        rows.push([String(size?.name ?? size ?? ''), offer.availability?.split('/').pop()]);
    }
}
return rows;
"""


def get_stock_zara(driver, sizes, log=print, stop_event=None, timeout=10):
    rows = []

    def read(script=_ZARA_SIZES):
        nonlocal rows
        rows = [(label, _ZARA_STATES.get(status)) for label, status in driver.execute_script(script)]
        return match_sizes(rows, sizes)

    results = _poll(read, timeout, 0, stop_event)
    if not rows:
        results = read(_ZARA_PRODUCT_DATA)
    _log_outcome(log, "Zara", driver, rows, results)
    return results


def check_stock_zara(driver, sizes_to_check, log=print):
    """Return the first size in stock, False if all are sold out, None if unknown."""
    results = get_stock_zara(driver, sizes_to_check, log=log)
    for size, available in results.items():
        if available:
            return size
    return None if None in results.values() else False


# --- Bershka and Mango --------------------------------------------------------

# The cookie banner does not hide the stock data, so accept it when it is there but never wait for it.
_ACCEPT_COOKIES = "document.getElementById('onetrust-accept-btn-handler')?.click();"

_READ_BUTTONS = """
return [...document.querySelectorAll(arguments[0])]
    .filter(button => button.getClientRects().length)
    .map(button => ({
        text: (button.innerText || '').trim() || button.getAttribute('aria-label') || '',
        disabled: button.disabled || button.getAttribute('aria-disabled') === 'true'
            || button.classList.contains('is-disabled'),
    }));
"""

_BERSHKA_SIZES = """
const selector = `.size-selector__list button.size-button, .size-selector__dimension button.size-button,
    .size-button-wrapper button.size-button, button[data-qa-anchor='sizeListItem'],
    [data-qa-anchor='productDetailSize'] [role='button']`;
const firstLine = element => (element.innerText || '').trim().split('\\n')[0].trim();
return [...document.querySelectorAll(selector)].map(button => {
    let label = '';
    for (const part of ['span.size-button__label', "span[class*='text__label']", 'span', 'div']) {
        label = [...button.querySelectorAll(part)].map(firstLine).find(Boolean) || '';
        if (label) break;
    }
    const disabled = button.classList.contains('size-button--disabled')
        || button.classList.contains('is-disabled')
        || button.getAttribute('aria-disabled') === 'true'
        || button.hasAttribute('disabled');
    return [label || firstLine(button), !disabled];
}).filter(([label]) => label);
"""

_BERSHKA_ADD_BUTTONS = (
    "button[data-qa-anchor='addToCart'], button[class*='add-to-cart'], "
    "button[class*='addToCart'], button[type='submit']"
)

_MANGO_SIZES = """
const selector = ['button', 'p'].flatMap(tag => [
    `#pdp-size-selector ${tag}[id^='product.sizeSelector.']`,
    `#pdp-size-selector ${tag}[id^='pdp.productInfo.sizeSelector.size']`,
]).join(', ');
return [...document.querySelectorAll(selector)].map(element => {
    const label = element.querySelector(
        "[class*='SizeLabel-module'][class*='withElipsis'], span[class*='textActionM-module'], span");
    const available = element.id.includes('.available.') || element.id.includes('sizeAvailable');
    const disabled = element.getAttribute('aria-disabled') === 'true' || element.hasAttribute('disabled');
    return [((label || element).innerText || '').trim().split('\\n')[0].trim(), available && !disabled];
}).filter(([label]) => label);
"""

_MANGO_ADD_BUTTONS = "#pdp-primary-actions button"


def _add_to_cart_state(buttons):
    """Decide the stock of a product without sizes from its buttons, going by what they say.

    A button that merely exists (search, newsletter, wishlist icon) proves nothing.
    """
    sold_out = False
    for button in buttons:
        text = _fold(button["text"])
        if any(word in text for word in _WISHLIST_WORDS):
            continue
        if any(word in text for word in _SOLD_OUT_WORDS):
            sold_out = True
        elif text == "add" or any(word in text for word in _ADD_WORDS):
            return not button["disabled"]
    return False if sold_out else None


def _get_stock(driver, sizes, store, sizes_script, add_buttons, log, stop_event, timeout, settle):
    rows = []

    def read():
        nonlocal rows
        driver.execute_script(_ACCEPT_COOKIES)
        rows = [tuple(row) for row in driver.execute_script(sizes_script)]
        results = match_sizes(rows, sizes)
        if not rows and NO_SIZE_MARKER in results:
            buttons = driver.execute_script(_READ_BUTTONS, add_buttons)
            results[NO_SIZE_MARKER] = _add_to_cart_state(buttons)
        return results

    results = _poll(read, timeout, settle, stop_event)
    _log_outcome(log, store, driver, rows, results)
    return results


def get_stock_bershka(driver, sizes, log=print, stop_event=None, timeout=20, settle=1.5):
    return _get_stock(
        driver, sizes, "Bershka", _BERSHKA_SIZES, _BERSHKA_ADD_BUTTONS, log, stop_event, timeout, settle
    )


def get_stock_mango(driver, sizes, log=print, stop_event=None, timeout=15, settle=1.5):
    return _get_stock(
        driver, sizes, "Mango", _MANGO_SIZES, _MANGO_ADD_BUTTONS, log, stop_event, timeout, settle
    )


STOCK_READERS = {
    "zara": get_stock_zara,
    "bershka": get_stock_bershka,
    "mango": get_stock_mango,
}
