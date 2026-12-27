import os
import tempfile
import unittest
from unittest import mock

import requests

import checker
from scraperHelpers import _add_to_cart_state, detect_store, match_sizes


def button(text, disabled=False):
    return {"text": text, "disabled": disabled}


class SizeTest(unittest.TestCase):
    def test_resolve_item_sizes(self):
        self.assertEqual(checker.resolve_item_sizes({"sizes": ["xs", "Bedensiz", "XS"]}), ["XS", "-"])
        self.assertEqual(checker.resolve_item_sizes({"sizes": "XS"}), ["XS"])
        self.assertEqual(checker.resolve_item_sizes({"sizes": 36}), ["36"])
        self.assertEqual(checker.resolve_item_sizes({}, ["M"]), ["M"])
        self.assertEqual(checker.normalize_size("BEDENSİZ"), "-")

    def test_match_sizes(self):
        rows = [("XS (34)", False), ("S (36)", True), ("M", None)]
        self.assertEqual(match_sizes(rows, ["XS", "36", "M", "L"]), {"XS": False, "36": True, "M": None, "L": None})
        # An exact label wins over a combined one.
        self.assertEqual(match_sizes([("S", False), ("S-M", True)], ["S", "S/M"]), {"S": False, "S/M": True})

    def test_no_size_marker(self):
        self.assertEqual(match_sizes([("Einheitsgröße", True)], ["-"]), {"-": True})
        self.assertEqual(match_sizes([("S", True), ("M", True)], ["-"]), {"-": None})

    def test_add_to_cart_state(self):
        self.assertIs(_add_to_cart_state([button("Ara"), button("Sepete ekle")]), True)
        self.assertIs(_add_to_cart_state([button("Ara"), button("Sepete ekle", disabled=True)]), False)
        self.assertIs(_add_to_cart_state([button("Tükendi", disabled=True), button("")]), False)
        self.assertIs(_add_to_cart_state([button("In den Warenkorb")]), True)
        self.assertIsNone(_add_to_cart_state([button("Ara"), button(""), button("Favorilere ekle")]))

    def test_detect_store(self):
        self.assertEqual(detect_store("https://shop.mango.com/tr/tr/p/x"), "mango")
        self.assertEqual(detect_store("https://www.zara.com/tr/tr/x-p1.html"), "zara")
        self.assertIsNone(detect_store("https://notzara.com/zara.com"))


class NotifierTest(unittest.TestCase):
    def setUp(self):
        self.sent = mock.patch.object(checker, "send_telegram_message", return_value=True).start()
        self.sound = mock.patch.object(checker, "play_sound").start()
        self.addCleanup(mock.patch.stopall)
        self.logs = []
        self.notifier = checker.StockNotifier("token", "chat", True, self.logs.append)

    def feed(self, *states):
        for state in states:
            self.notifier.update("url", "S", state)

    def test_notifies_once_until_sold_out(self):
        self.feed(False, True, True, None, True)
        self.assertEqual(self.sent.call_count, 1)
        self.feed(False, True)
        self.assertEqual(self.sent.call_count, 2)
        self.assertEqual(self.sound.call_count, 2)

    def test_retries_failed_message_without_repeating_the_sound(self):
        self.sent.side_effect = [False, True]
        self.feed(True, True, True)
        self.assertEqual(self.sent.call_count, 2)
        self.assertEqual(self.sound.call_count, 1)

    def test_state_survives_a_restart(self):
        self.feed(True)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "state.json")
            self.notifier.save(path)
            self.notifier = checker.StockNotifier("token", "chat", True, self.logs.append)
            self.notifier.load(path)
        self.feed(True)
        self.assertEqual(self.sent.call_count, 1)

    def test_warns_once_when_a_page_stays_unreadable(self):
        self.feed(None, None)
        self.sent.assert_not_called()
        self.feed(None, None, None)
        self.assertEqual(self.sent.call_count, 1)
        self.feed(False, None, None, None)
        self.assertEqual(self.sent.call_count, 2)

    def test_unreadable_page_is_not_reported_as_out_of_stock(self):
        self.feed(None)
        self.assertIn("okunamadı", self.logs[-1])


class TelegramTest(unittest.TestCase):
    def test_token_is_never_logged(self):
        logs = []
        error = requests.exceptions.ConnectionError("https://api.telegram.org/botSECRET/sendMessage")
        response = requests.Response()
        response.status_code = 401
        response.url = "https://api.telegram.org/botSECRET/sendMessage"
        response._content = b'{"description": "Unauthorized"}'
        for outcome in (error, [response]):
            with mock.patch.object(checker.requests, "post", side_effect=outcome):
                self.assertFalse(checker.send_telegram_message("x", "SECRET", "1", logs.append))
        self.assertNotIn("SECRET", " ".join(logs))
        self.assertIn("Unauthorized", logs[-1])


class RunCheckerTest(unittest.TestCase):
    ITEM = {"url": "https://www.zara.com/x", "sizes": ["S"]}

    def run_rounds(self, rounds, **patches):
        """Run until `rounds` waits have passed; returns the log lines."""
        logs, waits = [], []

        def fake_sleep(_seconds, _stop_event):
            waits.append(1)
            return len(waits) < rounds

        with mock.patch.object(checker, "_sleep_with_stop", fake_sleep), \
                mock.patch.object(checker, "load_dotenv"), mock.patch.multiple(checker, **patches):
            checker.run_checker(
                log=logs.append, items=[self.ITEM], sleep_min_seconds=1, sleep_max_seconds=1,
                play_sound_on_found=False,
            )
        return logs

    def test_survives_a_round_where_chrome_cannot_start(self):
        driver = mock.Mock()
        reader = mock.Mock(return_value={"S": True})
        create = mock.Mock(side_effect=[requests.exceptions.ConnectionError("offline"), driver])
        with mock.patch.dict(checker.STOCK_READERS, zara=reader):
            logs = self.run_rounds(2, _create_driver=create)
        self.assertEqual(create.call_count, 2)
        self.assertTrue(any("S beden stokta" in line for line in logs))
        driver.quit.assert_called_once()

    def test_empty_list_does_not_open_chrome(self):
        with mock.patch.object(checker, "_create_driver") as create:
            checker.run_checker(log=lambda _: None, items=[], sleep_min_seconds=1, sleep_max_seconds=1)
        create.assert_not_called()

    def test_single_round_without_telegram_saves_nothing(self):
        logs = []
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(checker, "_create_driver"), \
                mock.patch.object(checker, "_load_telegram_settings", return_value=(None, None)), \
                mock.patch.object(checker, "load_config", return_value={"urls": [self.ITEM]}), \
                mock.patch.dict(checker.STOCK_READERS, zara=mock.Mock(return_value={"S": True})):
            with self.assertRaises(ValueError):
                checker.run_once(os.path.join(folder, "state.json"), log=logs.append)
            self.assertEqual(os.listdir(folder), [])
        self.assertTrue(any("S beden stokta" in line for line in logs))

    def test_rejects_bad_interval(self):
        for bounds in ((20, 5), (0, 5), ("abc", 5)):
            with self.assertRaises(ValueError):
                checker.validate_interval(*bounds)


class ConfigTest(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.json")
            config = {"urls": [{"url": "ü", "sizes": ["S"]}], "sleep_min_seconds": 1, "sleep_max_seconds": 2}
            checker.save_config(config, path)
            self.assertEqual(checker.load_config(path), config)
            self.assertEqual(os.listdir(folder), ["config.json"])


if __name__ == "__main__":
    unittest.main()
