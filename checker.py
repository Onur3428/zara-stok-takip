import json
import os
import random
import shutil
import subprocess
import sys
import time
import ctypes
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv
from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

from scraperHelpers import NO_SIZE_MARKER, STOCK_READERS, detect_store, is_one_size


APP_NAME = "ZaraStockChecker"
PAGE_LOAD_TIMEOUT_SECONDS = 30
UNREADABLE_ROUNDS_BEFORE_WARNING = 3


def get_resource_path(relative_path):
    """Path of a file shipped with the app (read-only in the desktop build)."""
    if getattr(sys, "frozen", False):
        base_path = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    else:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)


def get_user_path(filename):
    """Path of a file the user owns: next to the code, or in the user's app data folder in the build."""
    if not getattr(sys, "frozen", False):
        return get_resource_path(filename)
    if sys.platform == "win32":
        base_path = os.getenv("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base_path = os.path.expanduser("~/Library/Application Support")
    else:
        base_path = os.getenv("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base_path, APP_NAME, filename)


def validate_interval(sleep_min_seconds, sleep_max_seconds):
    try:
        sleep_min, sleep_max = int(sleep_min_seconds), int(sleep_max_seconds)
    except (TypeError, ValueError):
        raise ValueError("Bekleme süreleri sayı olmalı.") from None
    if not 0 < sleep_min <= sleep_max:
        raise ValueError("En az süre 0'dan büyük olmalı ve en çok süreyi geçmemeli.")
    return sleep_min, sleep_max


def load_config(config_path="config.json"):
    with open(get_user_path(config_path), "r", encoding="utf-8") as config_file:
        config = json.load(config_file)

    if not isinstance(config, dict):
        raise ValueError(f"{config_path} bir JSON nesnesi olmalı.")
    required_keys = ["urls", "sleep_min_seconds", "sleep_max_seconds"]
    missing_keys = [key for key in required_keys if key not in config]
    if missing_keys:
        raise ValueError(f"{config_path} içinde eksik alanlar: {', '.join(missing_keys)}")
    if not isinstance(config["urls"], list) or not all(isinstance(i, dict) for i in config["urls"]):
        raise ValueError(f"{config_path} içindeki 'urls' bir ürün listesi olmalı.")
    validate_interval(config["sleep_min_seconds"], config["sleep_max_seconds"])

    return config


def _write_json(data, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # Write next to the file and swap, so a crash cannot leave a half-written file behind.
    temporary_path = f"{path}.tmp"
    with open(temporary_path, "w", encoding="utf-8") as json_file:
        json.dump(data, json_file, ensure_ascii=False, indent=4)
        json_file.write("\n")
    os.replace(temporary_path, path)


def save_config(config, config_path="config.json"):
    _write_json(config, get_user_path(config_path))


def normalize_url(url):
    url = (url or "").strip()
    if url and "://" not in url:
        url = f"https://{url}"
    return url


def normalize_size(size):
    normalized = str(size).strip()
    if is_one_size(normalized):
        return NO_SIZE_MARKER
    return normalized.upper()


def resolve_item_sizes(item, fallback_sizes=None):
    sizes = item.get("sizes") or fallback_sizes or []
    if isinstance(sizes, str):
        sizes = sizes.split(",")
    elif not isinstance(sizes, (list, tuple)):
        sizes = [sizes]
    normalized = [normalize_size(size) for size in sizes if str(size).strip()]
    return list(dict.fromkeys(normalized))


def play_sound(sound_file, log):
    sound_path = get_resource_path(sound_file)
    if not os.path.exists(sound_path):
        log(f"Ses hatası: {sound_file} bulunamadı.")
        return

    try:
        if sys.platform == "win32":
            _play_sound_windows(sound_path, log)
            return

        players = [["afplay"], ["ffplay", "-nodisp", "-autoexit"], ["mpg123", "-q"]]
        for player in players:
            if shutil.which(player[0]):
                subprocess.Popen(
                    [*player, sound_path],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
        log("Ses çalınamadı: afplay, ffplay veya mpg123 bulunamadı.")
    except Exception as exc:
        log(f"Ses hatası: {exc}")


def _play_sound_windows(sound_path, log):
    alias = "zara_stock_alert"
    winmm = ctypes.windll.winmm
    winmm.mciSendStringW(f'close {alias}', None, 0, None)
    open_result = winmm.mciSendStringW(
        f'open "{sound_path}" type mpegvideo alias {alias}', None, 0, None
    )
    if open_result:
        log(f"Ses hatası: Windows ses dosyasını açamadı (kod {open_result}).")
        return

    play_result = winmm.mciSendStringW(f'play {alias} from 0', None, 0, None)
    if play_result:
        log(f"Ses hatası: Windows ses dosyasını çalamadı (kod {play_result}).")


def send_telegram_message(message, bot_api, chat_id, log):
    """Return True once Telegram has accepted the message."""
    url = f"https://api.telegram.org/bot{bot_api}/sendMessage"
    payload = {"chat_id": chat_id, "text": message}
    try:
        response = requests.post(url, data=payload, timeout=10)
    except requests.exceptions.RequestException as exc:
        # The exception text holds the URL, and with it the bot token: never log it.
        log(f"Telegram mesajı gönderilemedi: {type(exc).__name__}")
        return False

    if response.ok:
        log("Telegram mesajı gönderildi.")
        return True
    try:
        reason = response.json().get("description", "")
    except (ValueError, AttributeError):
        reason = ""
    log(f"Telegram mesajı gönderilemedi: HTTP {response.status_code} {reason}".rstrip())
    return False


class StockNotifier:
    """Announce a size once when it comes into stock, and again only after it has sold out."""

    def __init__(self, bot_api, chat_id, sound_enabled, log):
        self._bot_api = bot_api
        self._chat_id = chat_id
        self._sound_enabled = sound_enabled
        self._log = log
        self._announced = set()
        self._unsent = set()
        self._unreadable_rounds = {}
        self._warned = set()
        self.latest = {}

    def load(self, path):
        """Continue from what an earlier process announced."""
        try:
            with open(path, "r", encoding="utf-8") as state_file:
                state = json.load(state_file)
            self._announced = {(url, size) for url, size in state["announced"]}
            self._unsent = {(url, size) for url, size in state["unsent"]}
            self._warned = {(url, size) for url, size in state["warned"]}
            self._unreadable_rounds = {(url, size): n for url, size, n in state["unreadable_rounds"]}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self._log(f"Önceki durum okunamadı, sıfırdan başlanıyor: {type(exc).__name__}")

    def save(self, path):
        _write_json(
            {
                "announced": sorted(self._announced),
                "unsent": sorted(self._unsent),
                "warned": sorted(self._warned),
                "unreadable_rounds": [[*key, n] for key, n in self._unreadable_rounds.items()],
            },
            path,
        )

    def forget_missing(self, keys):
        self._announced &= keys
        self._unsent &= keys
        self._warned &= keys
        self._unreadable_rounds = {k: n for k, n in self._unreadable_rounds.items() if k in keys}

    def _warn_if_unreadable(self, key, label):
        """Say so once when a size stays unreadable: silence would look like "not in stock"."""
        rounds = self._unreadable_rounds[key] = self._unreadable_rounds.get(key, 0) + 1
        if rounds < UNREADABLE_ROUNDS_BEFORE_WARNING or key in self._warned:
            return
        if not self._bot_api or not self._chat_id:
            return
        message = (
            f"⚠️ {label}: stok bilgisi {rounds} kontroldür okunamıyor. "
            f"Site botu engelliyor olabilir, bu ürünü takip edemiyorum.\nLink: {key[0]}"
        )
        if send_telegram_message(message, self._bot_api, self._chat_id, self._log):
            self._warned.add(key)

    def send_report(self):
        """Send the state of every item, so the user can see on the phone that the bot works."""
        names = {True: "stokta ✅", False: "stokta yok", None: "okunamadı ⚠️"}
        lines = [f"{size}: {names[state]}\n{url}" for (url, size), state in self.latest.items()]
        message = "🤖 Bot çalışıyor. Son kontrol:\n\n" + "\n\n".join(lines or ["Ürün kontrol edilemedi ⚠️"])
        return send_telegram_message(message[:4000], self._bot_api, self._chat_id, self._log)

    def update(self, url, size, available):
        key = (url, size)
        label = "Bedensiz ürün" if size == NO_SIZE_MARKER else f"{size} beden"
        self.latest[key] = available
        if available is None:
            self._log(f"{label}: stok bilgisi okunamadı.")
            self._warn_if_unreadable(key, label)
            return
        self._unreadable_rounds.pop(key, None)
        self._warned.discard(key)
        if not available:
            self._log(f"{label}: stokta yok.")
            self._announced.discard(key)
            self._unsent.discard(key)
            return

        message = f"🛍️ {label} stokta!!!!\nLink: {url}"
        if key in self._announced:
            self._log(f"{label}: hâlâ stokta (daha önce bildirildi).")
        else:
            self._announced.add(key)
            self._log(f"UYARI: {message}")
            if self._sound_enabled:
                play_sound("Crystal.mp3", self._log)
            if self._bot_api and self._chat_id:
                self._unsent.add(key)

        # A message that failed to go out is tried again on every round.
        if key in self._unsent and send_telegram_message(
            message, self._bot_api, self._chat_id, self._log
        ):
            self._unsent.discard(key)


def _is_stopped(stop_event):
    return stop_event is not None and stop_event.is_set()


def _sleep_with_stop(total_seconds, stop_event):
    if stop_event is None:
        time.sleep(total_seconds)
        return True
    return not stop_event.wait(total_seconds)


def _short_error(exc):
    text = (getattr(exc, "msg", None) or str(exc)).strip()
    first_line = text.splitlines()[0] if text else ""
    return f"{type(exc).__name__}: {first_line}"


def _needs_no_sandbox():
    # Chrome refuses to start its sandbox as root on Linux (e.g. in Docker). Keep it on otherwise.
    if os.getenv("CHROME_NO_SANDBOX"):
        return True
    return sys.platform.startswith("linux") and os.geteuid() == 0


def _create_driver():
    chrome_options = Options()
    chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--disable-software-rasterizer")
    chrome_options.add_argument("--disable-logging")
    chrome_options.add_argument("--log-level=3")
    if _needs_no_sandbox():
        chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-logging"])
    chrome_options.add_argument(
        "--user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )

    service = Service(ChromeDriverManager().install(), log_output=subprocess.DEVNULL)
    if sys.platform == "win32":
        service.creation_flags = subprocess.CREATE_NO_WINDOW
    driver = webdriver.Chrome(service=service, options=chrome_options)
    driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT_SECONDS)
    return driver


def _check_item(driver, item, fallback_sizes, notifier, log, stop_event):
    url = normalize_url(item.get("url"))
    if not url:
        log("Linki olmayan ürün atlandı.")
        return

    log("--------------------------------")
    log(f"Kontrol ediliyor: {url}")

    # The link decides the store; the "store" field only matters for links we do not recognise.
    store = detect_store(url) or item.get("store")
    read_stock = STOCK_READERS.get(store)
    if read_stock is None:
        log(f"Desteklenmeyen mağaza: {urlparse(url).hostname}")
        return
    sizes = resolve_item_sizes(item, fallback_sizes)
    if not sizes:
        log("Bu ürün için beden yazılmamış, atlandı.")
        return

    results = dict.fromkeys(sizes)
    try:
        try:
            driver.get(url)
        except TimeoutException:
            log("Sayfa zamanında tamamlanmadı, yüklenen kısmı okunuyor.")
        results = read_stock(driver, sizes, log=log, stop_event=stop_event)
    except Exception as exc:
        log(f"Sayfa açılamadı: {_short_error(exc)}")
    if _is_stopped(stop_event):
        return
    for size, available in results.items():
        notifier.update(url, size, available)


def _check_all(items, fallback_sizes, notifier, log, stop_event):
    driver = _create_driver()
    try:
        for item in items:
            if _is_stopped(stop_event):
                return
            try:
                _check_item(driver, item, fallback_sizes, notifier, log, stop_event)
            except Exception as exc:
                log(f"Ürün kontrol edilemedi ({item.get('url')}): {_short_error(exc)}")
    finally:
        log("Tarayıcı kapanıyor...")
        driver.quit()


def _item_keys(items, fallback_sizes):
    return {
        (normalize_url(item.get("url")), size)
        for item in items
        for size in resolve_item_sizes(item, fallback_sizes)
    }


def _load_telegram_settings(bot_api=None, chat_id=None):
    if not bot_api or not chat_id:
        load_dotenv(get_user_path(".env"))
        bot_api = bot_api or os.getenv("BOT_API")
        chat_id = chat_id or os.getenv("CHAT_ID")
    return bot_api, chat_id


def run_once(state_path, report=False, log=print, config_path="config.json"):
    """Check every item a single time, for schedulers that start a new process per round.

    What was announced is kept in `state_path`. Errors are raised, so the scheduler sees them.
    """
    config = load_config(config_path)
    if not config["urls"]:
        raise ValueError(f"{config_path} içinde ürün yok.")
    bot_api, chat_id = _load_telegram_settings()

    state_path = os.path.abspath(state_path)
    sizes = config.get("sizes_to_check")
    notifier = StockNotifier(bot_api, chat_id, False, log)
    if not bot_api or not chat_id:
        # Still show the stock in the log, but save nothing: nobody has been told about it.
        _check_all(config["urls"], sizes, notifier, log, None)
        raise ValueError("BOT_API ve CHAT_ID tanımlı değil, Telegram mesajı gönderilemedi.")

    notifier.load(state_path)
    notifier.forget_missing(_item_keys(config["urls"], sizes))
    try:
        _check_all(config["urls"], sizes, notifier, log, None)
    finally:
        notifier.save(state_path)
        reported = notifier.send_report() if report else True
    if not reported:
        raise ValueError("Telegram test mesajı gönderilemedi; BOT_API ve CHAT_ID değerlerini kontrol edin.")


def run_checker(
    stop_event=None,
    log=print,
    items=None,
    sizes=None,
    sleep_min_seconds=None,
    sleep_max_seconds=None,
    bot_api=None,
    chat_id=None,
    play_sound_on_found=True,
    config_path="config.json",
):
    """Check the items in rounds until stopped.

    `items` may be a list, or a function returning the current list so that
    changes made while running are picked up on the next round.
    """
    if items is None or sleep_min_seconds is None or sleep_max_seconds is None:
        config = load_config(config_path)
        items = config["urls"] if items is None else items
        sizes = config.get("sizes_to_check") if sizes is None else sizes
        if sleep_min_seconds is None:
            sleep_min_seconds = config["sleep_min_seconds"]
        if sleep_max_seconds is None:
            sleep_max_seconds = config["sleep_max_seconds"]
    sleep_min_seconds, sleep_max_seconds = validate_interval(sleep_min_seconds, sleep_max_seconds)

    bot_api, chat_id = _load_telegram_settings(bot_api, chat_id)
    if not bot_api or not chat_id:
        log("BOT_API veya CHAT_ID bulunamadı, Telegram mesajı gönderilmeyecek.")

    notifier = StockNotifier(bot_api, chat_id, play_sound_on_found, log)

    while not _is_stopped(stop_event):
        current_items = items() if callable(items) else items
        if not current_items:
            log("Kontrol edilecek ürün yok.")
            return
        notifier.forget_missing(_item_keys(current_items, sizes))

        try:
            _check_all(current_items, sizes, notifier, log, stop_event)
        except Exception as exc:
            log(f"Bu tur tamamlanamadı, sonraki turda yeniden denenecek: {_short_error(exc)}")

        if _is_stopped(stop_event):
            break
        sleep_time = random.randint(sleep_min_seconds, sleep_max_seconds)
        log(f"{sleep_time // 60} dakika {sleep_time % 60} saniye bekleniyor...")
        if not _sleep_with_stop(sleep_time, stop_event):
            break

    log("Durduruldu.")
