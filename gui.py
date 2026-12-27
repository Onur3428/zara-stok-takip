import queue
import threading
import tkinter as tk
from tkinter import ttk

from checker import (
    load_config,
    normalize_size,
    normalize_url,
    resolve_item_sizes,
    run_checker,
    save_config,
    validate_interval,
)
from scraperHelpers import detect_store

MAX_LOG_LINES = 2000


class ZaraStockCheckerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Stok Takip")
        self.geometry("1020x900")
        self.minsize(980, 740)
        self.resizable(True, True)
        self._colors = {
            "bg": "#fbe1e8",
            "card": "#ffffff",
            "primary": "#a93d3d",
            "primary_hover": "#c45151",
            "text": "#2b1a1a",
            "muted": "#6a4b4b",
            "input_bg": "#fff7f9",
            "border": "#f2b5c4",
        }
        self.configure(bg=self._colors["bg"])

        self._log_queue = queue.Queue()
        self._stop_event = threading.Event()
        self._worker_thread = None
        self._config = {}
        self._can_save = True
        self._items = []
        self._sizes = ["-", "XS", "S", "M", "L", "XL", "36", "37", "38", "39", "40"]
        self._sleep_min_var = tk.StringVar(value="500")
        self._sleep_max_var = tk.StringVar(value="800")
        self._bot_api_var = tk.StringVar()
        self._chat_id_var = tk.StringVar()
        self._play_sound_var = tk.BooleanVar(value=True)
        self._bot_api_show = False
        self._chat_id_show = False

        self._build_styles()
        self._build_ui()
        self._load_settings()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._drain_queue)

    def _build_styles(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("App.TFrame", background=self._colors["bg"])
        style.configure(
            "App.TLabel",
            background=self._colors["bg"],
            foreground=self._colors["text"],
            font=("Avenir Next", 11),
        )
        style.configure("Card.TFrame", background=self._colors["card"])
        style.configure(
            "Card.TLabel",
            background=self._colors["card"],
            foreground=self._colors["text"],
            font=("Avenir Next", 11),
        )
        style.configure(
            "Title.TLabel",
            background=self._colors["bg"],
            foreground=self._colors["text"],
            font=("Avenir Next", 22, "bold"),
        )
        style.configure(
            "Primary.TButton",
            background=self._colors["primary"],
            foreground="white",
            padding=(14, 8),
            borderwidth=0,
        )
        style.map(
            "Primary.TButton",
            background=[("active", self._colors["primary_hover"])],
            foreground=[("active", "white")],
        )
        style.configure(
            "Secondary.TButton",
            background=self._colors["card"],
            foreground=self._colors["text"],
            padding=(14, 8),
            borderwidth=1,
        )
        style.map(
            "Secondary.TButton",
            background=[("active", self._colors["input_bg"])],
            foreground=[("active", self._colors["text"])],
        )
        style.configure(
            "App.TEntry",
            fieldbackground=self._colors["input_bg"],
            foreground=self._colors["text"],
        )
        style.configure(
            "App.TCombobox",
            fieldbackground=self._colors["input_bg"],
            foreground=self._colors["text"],
        )
        style.configure(
            "App.TLabelframe",
            background=self._colors["bg"],
            foreground=self._colors["muted"],
            font=("Avenir Next", 11, "bold"),
        )
        style.configure(
            "App.TLabelframe.Label",
            background=self._colors["bg"],
            foreground=self._colors["muted"],
            font=("Avenir Next", 11, "bold"),
        )
        style.configure(
            "Card.TLabelframe",
            background=self._colors["card"],
            foreground=self._colors["muted"],
            font=("Avenir Next", 11, "bold"),
        )
        style.configure(
            "Card.TLabelframe.Label",
            background=self._colors["card"],
            foreground=self._colors["muted"],
            font=("Avenir Next", 11, "bold"),
        )

    def _build_ui(self):
        header = ttk.Frame(self, style="App.TFrame")
        header.pack(fill="x", padx=26, pady=(20, 12))

        title = ttk.Label(header, text="Stok Takip", style="Title.TLabel")
        title.pack(side="left")

        self._status_var = tk.StringVar(value="Hazır")
        self._status_badge = tk.Label(
            header,
            textvariable=self._status_var,
            bg=self._colors["muted"],
            fg="white",
            padx=12,
            pady=6,
            font=("Avenir Next", 10, "bold"),
        )
        self._status_badge.pack(side="right")

        controls = ttk.Frame(self, style="App.TFrame")
        controls.pack(side="bottom", fill="x", padx=26, pady=(0, 20))

        self._start_button = ttk.Button(
            controls, text="Başlat", style="Primary.TButton", command=self._start
        )
        self._start_button.pack(side="left")

        self._stop_button = ttk.Button(
            controls, text="Durdur", style="Secondary.TButton", command=self._stop, state="disabled"
        )
        self._stop_button.pack(side="left", padx=8)

        top_row = ttk.Frame(self, style="App.TFrame")
        top_row.pack(fill="both", padx=26, pady=(0, 16), expand=True)
        top_row.columnconfigure(0, weight=1, uniform="two_col")
        top_row.columnconfigure(1, weight=2, uniform="two_col")
        top_row.rowconfigure(0, weight=1)

        sizes_frame = tk.Frame(
            top_row,
            bg=self._colors["card"],
            highlightbackground=self._colors["border"],
            highlightthickness=1,
        )
        sizes_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        sizes_section = ttk.Frame(sizes_frame, style="Card.TFrame")
        sizes_section.pack(fill="both", expand=True, padx=16, pady=12)
        sizes_section.columnconfigure(0, weight=1)
        ttk.Label(sizes_section, text="Beden seçenekleri", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 8)
        )

        ttk.Label(sizes_section, text="Özel beden", style="Card.TLabel").grid(
            row=1, column=0, sticky="w"
        )
        custom_size_row = ttk.Frame(sizes_section, style="Card.TFrame")
        custom_size_row.grid(row=2, column=0, sticky="ew", pady=(4, 12))
        custom_size_row.columnconfigure(0, weight=1)
        self._custom_size_var = tk.StringVar()
        self._custom_size_entry = ttk.Entry(
            custom_size_row, textvariable=self._custom_size_var, width=14, style="App.TEntry"
        )
        self._custom_size_entry.grid(row=0, column=0, sticky="ew")
        self._add_size_button = ttk.Button(
            custom_size_row, text="Ekle", style="Secondary.TButton", command=self._add_custom_size
        )
        self._add_size_button.grid(row=0, column=1, padx=(8, 0))

        ttk.Label(sizes_section, text="Seçilebilir bedenler", style="Card.TLabel").grid(
            row=3, column=0, sticky="w"
        )
        self._sizes_list = tk.Listbox(
            sizes_section,
            height=6,
            bg=self._colors["input_bg"],
            fg=self._colors["text"],
            selectbackground=self._colors["primary"],
            selectforeground="white",
            highlightthickness=1,
            highlightbackground=self._colors["border"],
            relief="flat",
        )
        self._sizes_list.grid(row=4, column=0, sticky="ew")

        item_frame = tk.Frame(
            top_row,
            bg=self._colors["card"],
            highlightbackground=self._colors["border"],
            highlightthickness=1,
        )
        item_frame.grid(row=0, column=1, sticky="nsew")
        item_section = ttk.Frame(item_frame, style="Card.TFrame")
        item_section.pack(fill="both", expand=True, padx=16, pady=12)
        item_section.columnconfigure(2, weight=1)
        ttk.Label(item_section, text="Aranacak ürün", style="Card.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 8)
        )

        ttk.Label(item_section, text="Mağaza", style="Card.TLabel").grid(row=1, column=0, sticky="w")
        self._store_var = tk.StringVar(value="linkten bulunur")
        ttk.Label(item_section, textvariable=self._store_var, width=15, style="Card.TLabel").grid(
            row=2, column=0, padx=(0, 16), pady=(4, 12), sticky="w"
        )

        ttk.Label(item_section, text="Beden (bedensiz: -)", style="Card.TLabel").grid(row=1, column=1, sticky="w")
        self._size_var = tk.StringVar(value=self._sizes[0])
        self._size_combo = ttk.Combobox(
            item_section,
            textvariable=self._size_var,
            values=self._sizes,
            width=12,
            state="readonly",
            style="App.TCombobox",
        )
        self._size_combo.grid(row=2, column=1, padx=(0, 12), pady=(4, 12), sticky="w")

        ttk.Label(item_section, text="Ürün linki", style="Card.TLabel").grid(
            row=3, column=0, sticky="w", pady=(6, 0)
        )
        self._url_var = tk.StringVar()
        self._url_var.trace_add("write", self._show_detected_store)
        self._url_entry = ttk.Entry(item_section, textvariable=self._url_var, style="App.TEntry")
        self._url_entry.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(4, 0))

        self._add_item_button = ttk.Button(
            item_section, text="Ürünü ekle", style="Primary.TButton", command=self._add_item
        )
        self._add_item_button.grid(row=5, column=2, pady=(10, 0), sticky="e")

        items_row = ttk.Frame(self, style="App.TFrame")
        items_row.pack(fill="both", padx=26, pady=(0, 16), expand=True)
        items_row.columnconfigure(0, weight=1, uniform="two_col")
        items_row.columnconfigure(1, weight=2, uniform="two_col")
        items_row.rowconfigure(0, weight=1)

        timing_frame = tk.Frame(
            items_row,
            bg=self._colors["card"],
            highlightbackground=self._colors["border"],
            highlightthickness=1,
        )
        timing_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        timing_inner = ttk.Frame(timing_frame, style="Card.TFrame")
        timing_inner.pack(fill="both", expand=True, padx=16, pady=12)
        timing_inner.columnconfigure(1, weight=1)

        ttk.Label(timing_inner, text="Kontrol aralığı (saniye)", style="Card.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8)
        )
        ttk.Label(timing_inner, text="En az", style="Card.TLabel").grid(row=1, column=0, sticky="w")
        self._sleep_min_entry = ttk.Entry(
            timing_inner, textvariable=self._sleep_min_var, width=10, style="App.TEntry"
        )
        self._sleep_min_entry.grid(row=2, column=0, sticky="w", pady=(4, 16), padx=(0, 12))

        ttk.Label(timing_inner, text="En çok", style="Card.TLabel").grid(row=1, column=1, sticky="w")
        self._sleep_max_entry = ttk.Entry(
            timing_inner, textvariable=self._sleep_max_var, width=10, style="App.TEntry"
        )
        self._sleep_max_entry.grid(row=2, column=1, sticky="w", pady=(4, 16))

        list_frame = tk.Frame(
            items_row,
            bg=self._colors["card"],
            highlightbackground=self._colors["border"],
            highlightthickness=1,
        )
        list_frame.grid(row=0, column=1, sticky="nsew")
        list_inner = ttk.Frame(list_frame, style="Card.TFrame")
        list_inner.pack(fill="both", expand=True, padx=16, pady=12)

        title_row = ttk.Frame(list_inner, style="Card.TFrame")
        title_row.pack(fill="x", pady=(0, 8))
        ttk.Label(title_row, text="Ürünler", style="Card.TLabel").pack(side="left")

        self._items_list = tk.Listbox(
            list_inner,
            height=6,
            bg=self._colors["input_bg"],
            fg=self._colors["text"],
            selectbackground=self._colors["primary"],
            selectforeground="white",
            highlightthickness=1,
            highlightbackground=self._colors["border"],
            relief="flat",
        )
        self._items_list.pack(side="left", fill="both", expand=True)

        list_scroll = ttk.Scrollbar(list_inner, orient="vertical", command=self._items_list.yview)
        list_scroll.pack(side="left", fill="y", padx=(6, 0))
        self._items_list.configure(yscrollcommand=list_scroll.set)

        list_controls = ttk.Frame(list_inner, style="Card.TFrame")
        list_controls.pack(side="left", fill="y", padx=(12, 0))

        self._remove_item_button = ttk.Button(
            list_controls, text="Sil", style="Secondary.TButton", command=self._remove_item
        )
        self._remove_item_button.pack(anchor="n", pady=(28, 0))

        config_row = ttk.Frame(self, style="App.TFrame")
        config_row.pack(fill="both", padx=26, pady=(0, 16), expand=True)
        config_row.columnconfigure(0, weight=1, uniform="two_col")
        config_row.columnconfigure(1, weight=2, uniform="two_col")
        config_row.rowconfigure(0, weight=1)

        bot_frame = tk.Frame(
            config_row,
            bg=self._colors["card"],
            highlightbackground=self._colors["border"],
            highlightthickness=1,
        )
        bot_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        bot_canvas = tk.Canvas(
            bot_frame,
            width=200,
            bg=self._colors["card"],
            highlightthickness=0,
            borderwidth=0,
        )
        bot_canvas.pack(side="left", fill="both", expand=True, padx=(16, 0), pady=12)
        bot_scrollbar = ttk.Scrollbar(bot_frame, orient="vertical", command=bot_canvas.yview)
        bot_scrollbar.pack(side="left", fill="y", padx=(6, 16), pady=12)
        bot_canvas.configure(yscrollcommand=bot_scrollbar.set)

        bot_inner = ttk.Frame(bot_canvas, style="Card.TFrame")
        bot_inner_window = bot_canvas.create_window((0, 0), window=bot_inner, anchor="nw")
        bot_inner.bind(
            "<Configure>",
            lambda event: bot_canvas.configure(scrollregion=bot_canvas.bbox("all")),
        )
        bot_canvas.bind(
            "<Configure>",
            lambda event: bot_canvas.itemconfigure(bot_inner_window, width=event.width),
        )
        bot_inner.columnconfigure(2, weight=1)

        ttk.Label(bot_inner, text="Telegram botu (isteğe bağlı)", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 8), columnspan=2
        )

        ttk.Label(bot_inner, text="BOT API", style="Card.TLabel").grid(
            row=1, column=0, sticky="w", pady=(0, 2)
        )
        bot_api_row = ttk.Frame(bot_inner, style="Card.TFrame")
        bot_api_row.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(4, 12))
        bot_api_row.columnconfigure(0, weight=1)
        self._bot_api_entry = ttk.Entry(
            bot_api_row, textvariable=self._bot_api_var, show="*", style="App.TEntry"
        )
        self._bot_api_entry.grid(row=0, column=0, sticky="ew")
        self._bot_api_toggle = ttk.Button(
            bot_api_row, text="Göster", style="Secondary.TButton", command=self._toggle_bot_api
        )
        self._bot_api_toggle.grid(row=0, column=1, padx=(8, 0), sticky="e")

        ttk.Label(bot_inner, text="Chat ID", style="Card.TLabel").grid(
            row=3, column=0, sticky="w", pady=(0, 2)
        )
        chat_id_row = ttk.Frame(bot_inner, style="Card.TFrame")
        chat_id_row.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(4, 12))
        chat_id_row.columnconfigure(0, weight=1)
        self._chat_id_entry = ttk.Entry(
            chat_id_row, textvariable=self._chat_id_var, show="*", style="App.TEntry"
        )
        self._chat_id_entry.grid(row=0, column=0, sticky="ew")
        self._chat_id_toggle = ttk.Button(
            chat_id_row, text="Göster", style="Secondary.TButton", command=self._toggle_chat_id
        )
        self._chat_id_toggle.grid(row=0, column=1, padx=(8, 0), sticky="e")

        self._sound_check = ttk.Checkbutton(
            bot_inner, text="Bildirim sesi", variable=self._play_sound_var
        )
        self._sound_check.grid(row=5, column=0, sticky="w", pady=(6, 0))

        log_frame = tk.Frame(
            config_row,
            bg=self._colors["card"],
            highlightbackground=self._colors["border"],
            highlightthickness=1,
        )
        log_frame.grid(row=0, column=1, sticky="nsew")
        log_inner = ttk.Frame(log_frame, style="Card.TFrame")
        log_inner.pack(fill="both", expand=True, padx=16, pady=12)

        ttk.Label(log_inner, text="Kayıtlar", style="Card.TLabel").pack(anchor="w", pady=(0, 8))

        self._log_text = tk.Text(
            log_inner,
            height=12,
            wrap="word",
            state="disabled",
            bg=self._colors["input_bg"],
            fg=self._colors["text"],
            highlightthickness=1,
            highlightbackground=self._colors["border"],
            relief="flat",
        )
        self._log_text.pack(side="left", fill="both", expand=True)

        scrollbar = ttk.Scrollbar(log_inner, orient="vertical", command=self._log_text.yview)
        scrollbar.pack(side="left", fill="y", padx=(6, 0))
        self._log_text.configure(yscrollcommand=scrollbar.set)

        self._refresh_items_list()
        self._refresh_sizes_list()

    def _add_custom_size(self):
        size = normalize_size(self._custom_size_var.get())
        if not size:
            return
        if size not in self._sizes:
            self._sizes.append(size)
            self._size_combo["values"] = self._sizes
            self._refresh_sizes_list()
        self._size_var.set(size)
        self._log(f"Beden eklendi: {size}")
        self._custom_size_var.set("")

    def _refresh_sizes_list(self):
        self._sizes_list.delete(0, "end")
        for size in self._sizes:
            self._sizes_list.insert("end", size)

    def _show_detected_store(self, *_):
        store = detect_store(normalize_url(self._url_var.get()))
        self._store_var.set(store or "linkten bulunur")

    def _add_item(self):
        url = normalize_url(self._url_var.get())
        if not url:
            self._log("Lütfen bir ürün linki girin.")
            return
        store = detect_store(url)
        if store is None:
            self._log("Yalnızca Zara, Bershka ve Mango linkleri destekleniyor.")
            return
        size = normalize_size(self._size_var.get())

        item = {"store": store, "url": url, "sizes": [size]}
        self._items.append(item)
        self._refresh_items_list()
        self._url_var.set("")
        self._log(f"Ürün eklendi: {store} | {size} | {url}")
        self._save_settings()

    def _remove_item(self):
        selection = self._items_list.curselection()
        if not selection:
            return
        index = selection[0]
        if index >= len(self._items):
            return
        removed = self._items.pop(index)
        self._refresh_items_list()
        self._log(f"Ürün silindi: {removed.get('url')}")
        self._save_settings()

    def _load_settings(self):
        try:
            self._config = load_config()
        except FileNotFoundError:
            return
        except (OSError, ValueError) as exc:
            # Leave a file we could not understand alone, so that it can still be repaired by hand.
            self._can_save = False
            self._log(f"config.json okunamadı, değişiklikler kaydedilmeyecek: {exc}")
            return
        self._items = list(self._config["urls"])
        self._sleep_min_var.set(str(self._config["sleep_min_seconds"]))
        self._sleep_max_var.set(str(self._config["sleep_max_seconds"]))
        self._refresh_items_list()

    def _save_settings(self):
        if not self._can_save:
            return
        try:
            sleep_min, sleep_max = validate_interval(self._sleep_min_var.get(), self._sleep_max_var.get())
        except ValueError:
            # Keep the last valid interval; the user is told about it when pressing start.
            sleep_min = self._config.get("sleep_min_seconds", 500)
            sleep_max = self._config.get("sleep_max_seconds", 800)
        self._config.update(
            urls=self._items, sleep_min_seconds=sleep_min, sleep_max_seconds=sleep_max
        )
        try:
            save_config(self._config)
        except OSError as exc:
            self._log(f"Ayarlar kaydedilemedi: {exc}")

    def _refresh_items_list(self):
        self._items_list.delete(0, "end")
        for item in self._items:
            sizes = resolve_item_sizes(item, self._config.get("sizes_to_check"))
            size_label = ", ".join(sizes) if sizes else "beden yok"
            store = detect_store(normalize_url(item.get("url"))) or item.get("store")
            self._items_list.insert("end", f"{store} | {size_label} | {item.get('url')}")

    def _toggle_bot_api(self):
        self._bot_api_show = not self._bot_api_show
        self._bot_api_entry.config(show="" if self._bot_api_show else "*")
        self._bot_api_toggle.config(text="Gizle" if self._bot_api_show else "Göster")

    def _toggle_chat_id(self):
        self._chat_id_show = not self._chat_id_show
        self._chat_id_entry.config(show="" if self._chat_id_show else "*")
        self._chat_id_toggle.config(text="Gizle" if self._chat_id_show else "Göster")

    def _start(self):
        if self._worker_thread and self._worker_thread.is_alive():
            return
        if not self._items:
            self._log("Önce en az bir ürün ekleyin.")
            return
        try:
            sleep_min, sleep_max = validate_interval(self._sleep_min_var.get(), self._sleep_max_var.get())
        except ValueError as exc:
            self._log(str(exc))
            return
        self._save_settings()
        self._stop_event.clear()
        self._set_state("running")

        # Tk variables may only be read here, on the main thread.
        options = {
            "stop_event": self._stop_event,
            "log": self._log,
            "items": lambda: list(self._items),
            "sizes": self._config.get("sizes_to_check"),
            "sleep_min_seconds": sleep_min,
            "sleep_max_seconds": sleep_max,
            "bot_api": self._bot_api_var.get().strip() or None,
            "chat_id": self._chat_id_var.get().strip() or None,
            "play_sound_on_found": self._play_sound_var.get(),
        }
        # Not a daemon: when the window closes, the thread still gets to shut Chrome down.
        self._worker_thread = threading.Thread(
            target=self._run_checker, args=(options,), name="checker-thread"
        )
        self._worker_thread.start()

    def _stop(self):
        if not self._worker_thread:
            return
        self._stop_event.set()
        self._set_state("stopping")

    def _on_close(self):
        self._stop_event.set()
        self.destroy()

    def _run_checker(self, options):
        try:
            run_checker(**options)
        except Exception as exc:
            self._log(f"Beklenmeyen hata, kontrol durdu: {type(exc).__name__}: {exc}")
        finally:
            self._log_queue.put(("state", "idle"))

    def _log(self, message):
        self._log_queue.put(("log", message))

    def _set_state(self, state):
        label, color = {
            "idle": ("Hazır", "muted"),
            "running": ("Çalışıyor", "primary"),
            "stopping": ("Durduruluyor...", "muted"),
        }[state]
        self._status_var.set(label)
        self._status_badge.config(bg=self._colors[color])
        self._start_button.config(state="normal" if state == "idle" else "disabled")
        self._stop_button.config(state="normal" if state == "running" else "disabled")

    def _drain_queue(self):
        while True:
            try:
                item_type, message = self._log_queue.get_nowait()
            except queue.Empty:
                break

            if item_type == "log":
                self._log_text.config(state="normal")
                self._log_text.insert("end", message + "\n")
                extra_lines = int(self._log_text.index("end-1c").split(".")[0]) - MAX_LOG_LINES
                if extra_lines > 0:
                    self._log_text.delete("1.0", f"{extra_lines + 1}.0")
                self._log_text.see("end")
                self._log_text.config(state="disabled")
            elif item_type == "state":
                self._set_state(message)

        self.after(100, self._drain_queue)


if __name__ == "__main__":
    app = ZaraStockCheckerApp()
    app.mainloop()
