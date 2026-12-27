"""Run the store readers in a real Chrome against small stand-in pages."""

import json
import os
import unittest
from urllib.parse import quote

from selenium import webdriver
from selenium.webdriver.chrome.service import Service

from scraperHelpers import get_stock_bershka, get_stock_mango, get_stock_zara


def bershka_sizes(*sizes):
    buttons = "".join(
        f'<button class="size-button {"" if in_stock else "is-disabled"}">'
        f'<span class="size-button__label">{label}</span></button>'
        for label, in_stock in sizes
    )
    return f'<div class="size-selector__list">{buttons}</div>'


def mango_sizes(*sizes):
    buttons = "".join(
        f'<button id="product.sizeSelector.size.{"available" if in_stock else "unavailable"}.{i}">'
        f"<span>{label}</span></button>"
        for i, (label, in_stock) in enumerate(sizes)
    )
    return f'<div id="pdp-size-selector">{buttons}</div>'


class StoreReaderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        options = webdriver.ChromeOptions()
        options.add_argument("--headless=new")
        if os.getenv("TEST_CHROME_NO_SANDBOX"):
            options.add_argument("--no-sandbox")
        cls.driver = webdriver.Chrome(service=Service(os.getenv("CHROMEDRIVER")), options=options)
        cls.addClassCleanup(cls.driver.quit)

    def read(self, reader, html, sizes):
        self.driver.get("data:text/html;charset=utf-8," + quote(html))
        self.logs = []
        return reader(self.driver, sizes, log=self.logs.append, timeout=2, settle=0.5)

    def test_bershka_sizes(self):
        html = bershka_sizes(("XS (34)", False), ("S (36)", True))
        self.assertEqual(self.read(get_stock_bershka, html, ["XS", "S", "L"]), {"XS": False, "S": True, "L": None})

    def test_bershka_sold_out_without_sizes(self):
        html = '<button type="submit">Ara</button><button data-qa-anchor="addToCart" disabled>Sepete ekle</button>'
        self.assertEqual(self.read(get_stock_bershka, html, ["-"]), {"-": False})

    def test_mango_sizes(self):
        html = mango_sizes(("XS", True), ("S", False))
        self.assertEqual(self.read(get_stock_mango, html, ["XS", "S"]), {"XS": True, "S": False})

    def test_mango_without_sizes(self):
        page = '<div id="pdp-primary-actions"><button {}>{}</button><button><svg width=9 height=9></svg></button></div>'
        for attributes, text, expected in (
            ("", "In den Warenkorb", True),
            ("disabled", "Sepete ekle", False),
            ("disabled", "Tükendi", False),
        ):
            with self.subTest(text=text):
                self.assertEqual(self.read(get_stock_mango, page.format(attributes, text), ["-"]), {"-": expected})

    def test_zara_reads_only_the_linked_colour(self):
        def variant(colour, v1, size, state):
            url = f"https://www.zara.com/tr/tr/x-p1.html?v1={v1}"
            return {"color": colour, "size": size, "offers": {"url": url, "availability": f"https://schema.org/{state}"}}

        product = {"@type": "ProductGroup", "hasVariant": [
            variant("Siyah", 1, "M (US M)", "InStock"), variant("Gri", 2, "M (US M)", "OutOfStock"),
            variant("Siyah", 1, "L (US L)", "OutOfStock"), variant("Gri", 2, "L (US L)", "LimitedAvailability"),
        ]}
        page = "data:text/html;charset=utf-8," + quote(
            f'<script type="application/ld+json">{json.dumps(product)}</script>'
        )
        for query, expected in (
            ("?v1=1", {"M": True, "L": False}),
            ("?v1=2", {"M": False, "L": True}),
            ("?v1=3", {"M": None, "L": None}),
            ("", {"M": None, "L": None}),
        ):
            with self.subTest(query=query):
                self.driver.get(page + query)
                self.assertEqual(get_stock_zara(self.driver, ["M", "L"], log=lambda _: None, timeout=0.5), expected)

    def test_blocked_page_is_unknown(self):
        self.assertEqual(self.read(get_stock_mango, "<title>Access Denied</title>", ["S"]), {"S": None})
        self.assertIn("Access Denied", self.logs[-1])

    def test_waits_for_a_page_that_is_still_rendering(self):
        html = bershka_sizes(("S", False)) + """<script>setTimeout(() =>
            document.querySelector('.size-button').classList.remove('is-disabled'), 300)</script>"""
        self.assertEqual(self.read(get_stock_bershka, html, ["S"]), {"S": True})

    def test_accepts_cookie_banner(self):
        html = """<button id="onetrust-accept-btn-handler" onclick="window.accepted = true">OK</button>"""
        self.read(get_stock_bershka, html + bershka_sizes(("S", True)), ["S"])
        self.assertTrue(self.driver.execute_script("return window.accepted"))


if __name__ == "__main__":
    unittest.main()
