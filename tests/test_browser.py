"""빌드한 docs/index.html을 Chromium에서 직접 조작하는 선택 테스트.

    python -m pip install playwright
    python -m playwright install chromium --only-shell
    python tests/test_browser.py

기본 단위 테스트에서는 건너뛴다. uv가 있으면 별도 설치 없이 다음 두 명령으로 실행할 수 있다.

    uv run --with playwright playwright install chromium --only-shell
    uv run --with playwright python tests/test_browser.py
"""
import unittest
from pathlib import Path


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if __name__ != "__main__":
            raise unittest.SkipTest("브라우저 테스트는 python tests/test_browser.py로 따로 실행합니다.")
        from playwright.sync_api import sync_playwright

        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 390, "height": 844})
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(5000)
        self.page.goto((Path(__file__).resolve().parents[1] / "docs/index.html").as_uri())
        self.search = self.page.locator("#finder-input")
        self.chart = self.page.locator(".km-plot svg")

    def test_exact_name_before_punctuation_free_match(self):
        for query, name in [("마마무+", "마마무+"), ("Mamamoo+", "마마무+"), ("Mamamoo", "마마무"), ("fx", "에프엑스")]:
            with self.subTest(query=query):
                self.search.fill(query)
                self.search.press("Enter")
                self.assertEqual(self.search.input_value(), name)

    def test_group_cards_use_the_corrected_names_and_first_labels(self):
        for query, name, label in [("UN", "UN", "NH Planning"), ("JBJ", "제이비제이", "Fave"),
                                   ("Bob Girls", "단발머리", "Chrome"), ("D-Crunch", "디크런치", "All-S")]:
            with self.subTest(query=query):
                self.search.fill(query)
                self.search.press("Enter")
                self.assertEqual(self.search.input_value(), name)
                self.assertTrue(self.page.locator(".finder-tags").inner_text().endswith("소속사(추정) " + label))

    def test_keyboard_selection_stays_in_view(self):
        self.search.fill("a")
        results = self.page.locator("#finder-list")
        for key in ("ArrowUp", "ArrowDown"):
            self.search.press(key)
            selected = results.locator('[aria-selected="true"]').bounding_box()
            box = results.bounding_box()
            self.assertGreaterEqual(selected["y"], box["y"])
            self.assertLessEqual(selected["y"] + selected["height"], box["y"] + box["height"])

    def test_mobile_tooltip_stays_inside_plot(self):
        for width in (390, 320):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 844})
                self.chart.focus()
                for key in ("ArrowRight", "ArrowLeft"):
                    self.page.keyboard.press(key)
                    box = self.chart.bounding_box()
                    tip = self.page.locator(".km-tip").bounding_box()
                    self.assertGreaterEqual(tip["x"], box["x"])
                    self.assertLessEqual(tip["x"] + tip["width"], box["x"] + box["width"])
                self.chart.blur()

    def test_pointer_selects_debut_and_year_one_separately(self):
        self.chart.focus()
        for _ in range(7):
            self.page.keyboard.press("ArrowLeft")
        for label in ("데뷔한 해", "데뷔 후 1년"):
            dot = self.chart.locator(".hover circle").last.bounding_box()
            self.page.mouse.move(dot["x"] + dot["width"] / 2 + 1, dot["y"] + dot["height"] / 2)
            self.assertEqual(self.page.locator(".km-tip strong").inner_text(), label)
            self.page.keyboard.press("ArrowRight")


if __name__ == "__main__":
    unittest.main()
