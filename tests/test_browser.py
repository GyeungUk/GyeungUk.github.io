"""빌드한 docs/index.html을 Chromium에서 직접 조작하는 선택 테스트.

    python -m pip install playwright
    python -m playwright install chromium --only-shell
    python tests/test_browser.py

기본 단위 테스트에서는 건너뛴다. uv가 있으면 별도 설치 없이 다음 두 명령으로 실행할 수 있다.

    uv run --with playwright playwright install chromium --only-shell
    uv run --with playwright python tests/test_browser.py

배포 후 같은 테스트를 공개 페이지에 실행할 때는 TUTORIAL_URL을 지정한다.
이미 설치한 Chrome을 쓰려면 PLAYWRIGHT_CHANNEL=chrome을 함께 설정한다.

    TUTORIAL_URL=https://gyeunguk.github.io/ uv run --with playwright python tests/test_browser.py
"""
import os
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
        cls.browser = playwright.chromium.launch(channel=os.environ.get("PLAYWRIGHT_CHANNEL"))
        cls.addClassCleanup(cls.browser.close)
        cls.url = os.environ.get("TUTORIAL_URL") or (Path(__file__).resolve().parents[1] / "docs/index.html").as_uri()

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 390, "height": 844})
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(5000)
        self.page.goto(self.url, timeout=30_000)
        self.search = self.page.locator("#finder-input")
        self.chart = self.page.locator(".km-plot svg")

    def test_cover_shows_one_dot_per_team_and_fits_the_screen(self):
        groups = self.page.locator(".dot-groups .sample")
        self.assertEqual(groups.count(), 2)
        for width in (320, 390, 1280):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 844})
                self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)
                for group, year, total, ended in [(groups.first, 2, 465, 50), (groups.last, 7, 179, 34)]:
                    self.assertTrue(group.is_visible())
                    self.assertTrue(group.evaluate("el => el.scrollWidth <= el.clientWidth + 1"))
                    self.assertIn(f"{year}년 뒤", group.locator(".dot-label").inner_text())
                    self.assertIn(f"{total}팀 중 {ended}팀", group.locator(".dot-count").inner_text())
                    self.assertEqual(group.locator(".dot-stat").inner_text(), f"{ended / total:.1%}")
                    self.assertEqual(group.locator(".dot-matrix > *:visible").count(), total)
                    self.assertEqual(group.locator(".dot-matrix > .on:visible").count(), ended)

    def test_collapsed_contents_open_then_close_on_narrow_screens(self):
        contents = self.page.locator(".toc-inline")
        target = contents.locator('a[href="#s7"]')
        for width in (390, 1024):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 844})
                self.assertTrue(target.is_hidden())
                self.page.locator(".topbar .toc-link").click()
                self.assertTrue(target.is_visible())
                target.click()
                self.assertTrue(self.page.url.endswith("#s7"))
                self.assertTrue(target.is_hidden())
                top = self.page.locator("#s7").bounding_box()["y"]
                self.assertTrue(54 <= top <= 110, top)

    def test_desktop_contents_open_only_on_request_and_preserve_reading_position(self):
        toc = self.page.locator(".toc-inline")
        button = self.page.locator(".topbar .toc-link")
        for width, height in ((1280, 800), (1440, 900), (1920, 1080)):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": height})
                self.assertTrue(toc.is_hidden())
                self.assertEqual(self.page.locator(".story").bounding_box()["width"],
                                 self.page.locator(".page").bounding_box()["width"])
                button.click()
                self.assertEqual(toc.locator("a:visible").count(), 12)
                rect = toc.bounding_box()
                self.assertGreaterEqual(rect["y"], self.page.locator(".topbar").bounding_box()["height"] - 1)
                self.assertLessEqual(rect["y"] + rect["height"], height)
                toc.locator('a[href="#s7"]').click()
                self.assertTrue(toc.is_hidden())
                self.assertTrue(54 <= self.page.locator("#s7").bounding_box()["y"] <= 110)
                before = self.page.evaluate("scrollY")
                # locator.click()은 고정된 상단 버튼도 화면 중앙으로 스크롤하고 나서 클릭한다.
                # 실제로 보이는 버튼의 좌표를 눌러 목차 자체가 글을 움직이는지 확인한다.
                rect = button.bounding_box()
                point = (rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2)
                self.page.mouse.click(*point)
                self.page.wait_for_selector('.toc-inline a[href="#s7"][aria-current="location"]')
                self.assertEqual(before, self.page.evaluate("scrollY"))
                self.page.keyboard.press("Escape")
                self.assertTrue(toc.is_hidden())
                self.assertEqual(before, self.page.evaluate("scrollY"))
                self.page.mouse.click(*point)
                self.assertTrue(toc.is_visible())
                self.page.mouse.click(10, height - 20)
                self.assertTrue(toc.is_hidden())
                self.assertEqual(before, self.page.evaluate("scrollY"))
                self.page.locator(".topbar .brand").click()

    def test_contents_keyboard_navigation_and_bookmark(self):
        self.page.set_viewport_size({"width": 1440, "height": 900})
        toc = self.page.locator("#contents")
        button = self.page.locator(".toc-link")
        button.focus()
        self.page.keyboard.press("Enter")
        self.page.keyboard.press("Tab")
        self.assertTrue(toc.locator("a").first.evaluate("e => document.activeElement === e"))
        self.page.keyboard.press("Escape")
        self.assertTrue(button.evaluate("e => document.activeElement === e"))
        self.page.goto(self.url + "#contents")
        toc.wait_for(state="visible")
        toc.locator('a[href="#s5"]').click()
        self.assertTrue(toc.is_hidden())
        self.assertTrue(self.page.url.endswith("#s5"))
        self.assertTrue(54 <= self.page.locator("#s5").bounding_box()["y"] <= 110)

    def test_article_search_dismissal_preserves_position_and_query(self):
        self.page.set_viewport_size({"width": 1440, "height": 900})
        self.page.locator("#s7").evaluate("e => e.scrollIntoView()")
        before = self.page.evaluate("scrollY")
        trigger = self.page.locator(".topbar .search-trigger")
        dialog = self.page.locator("dialog#article-search")
        query = dialog.get_by_role("combobox")
        rect = trigger.bounding_box()
        self.page.mouse.click(rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2)
        self.assertTrue(query.evaluate("e => document.activeElement === e"))
        query.fill("없는검색어[987654]")
        self.assertEqual(dialog.get_by_role("option").count(), 0)
        self.assertIn("없", dialog.locator("#search-status").inner_text())
        query.press("Escape")
        self.assertTrue(dialog.is_hidden())
        self.assertTrue(trigger.evaluate("e => document.activeElement === e"))
        self.page.keyboard.press("Control+k")
        self.assertTrue(query.evaluate("e => e.value && e.selectionStart === 0 && e.selectionEnd === e.value.length"))
        self.page.mouse.click(5, 5)
        self.assertTrue(dialog.is_hidden())
        self.assertEqual(self.page.evaluate("scrollY"), before)

    def test_article_search_prioritizes_headings_and_respects_korean_composition(self):
        self.page.keyboard.press("Meta+k")
        query = self.page.locator("#article-query")
        options = self.page.locator("#article-results li[role=option]")
        query.fill("데이터누출")
        self.assertEqual(options.first.get_attribute("aria-selected"), "true")
        for key in ("ArrowDown", "Enter"):
            query.dispatch_event("keydown", {"key": key, "isComposing": True})
        self.assertTrue(query.is_visible())
        self.assertEqual(options.first.get_attribute("aria-selected"), "true")
        query.press("ArrowDown")
        self.assertEqual(options.nth(1).get_attribute("aria-selected"), "true")
        self.assertEqual(query.get_attribute("aria-activedescendant"), options.nth(1).get_attribute("id"))
        query.press("ArrowUp")
        query.press("Enter")
        self.assertTrue(query.is_hidden())
        self.page.wait_for_function("""() => {
            const heading = document.querySelector('.prose:has(#s10) h2');
            const rect = heading.getBoundingClientRect(), top = document.querySelector('.topbar').getBoundingClientRect().bottom;
            return heading === document.activeElement && rect.top >= top && rect.bottom <= innerHeight;
        }""")

    def test_article_search_shows_the_matching_line_inside_folded_appendix_code(self):
        self.page.set_viewport_size({"width": 1512, "height": 710})
        self.page.locator(".search-trigger").click()
        self.page.locator("#article-query").fill("CONCORDANCE_INDEX_")
        self.page.locator("#article-results [role=option]").first.click()
        # 이 식별자는 긴 코드의 마지막 줄에 있어 본문과 코드 안쪽을 모두 스크롤해야 한다.
        self.page.wait_for_function("""() => {
            const pre = document.querySelector('.deep-dive[open] details.code[open] pre');
            const range = [...(CSS.highlights.get('found') || [])].find(r => pre?.contains(r.startContainer));
            if (!range || !range.toString().includes('concordance_index_')) return false;
            const line = range.getBoundingClientRect(), box = pre.getBoundingClientRect();
            const top = document.querySelector('.topbar').getBoundingClientRect().bottom;
            return line.top >= Math.max(top, box.top) && line.bottom <= Math.min(innerHeight, box.bottom);
        }""")
        self.assertEqual(self.page.locator("details.deep-dive[open]").count(), 1)
        self.assertEqual(self.page.locator("details.code[open]").count(), 1)

    def test_article_search_opens_the_matching_group_in_the_finder(self):
        self.page.locator(".search-trigger").click()
        query = self.page.locator("#article-query")
        query.fill("ㅂㅌㅅㄴㄷ")
        query.press("Enter")
        self.assertTrue(query.is_hidden())
        self.assertEqual(self.search.input_value(), "방탄소년단")
        self.assertIn("BTS", self.page.locator(".finder-card h4").inner_text())

    def test_desktop_comparison_stacks_both_rates_and_keeps_equal_dot_sizes(self):
        for width, height in ((1280, 800), (1366, 768), (1440, 900), (1512, 710), (1536, 864), (1920, 1080), (2560, 1440)):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": height})
                self.page.evaluate("window.scrollTo(0, 0)")
                heading = self.page.locator(".prose h2").first.bounding_box()
                for selector in (".hero", ".topbar nav", "#guide", ".page", ".site-footer div"):
                    section = self.page.locator(selector).bounding_box()
                    self.assertAlmostEqual(section["x"], heading["x"], delta=1)
                    self.assertAlmostEqual(section["width"], heading["width"], delta=1)
                for selector in (".dot-stat", ".dot-count", ".dot-matrix"):
                    pair = self.page.locator(selector)
                    a, b = pair.first.bounding_box(), pair.last.bounding_box()
                    self.assertAlmostEqual(a["x"], b["x"], delta=1)
                    self.assertLess(a["y"] + a["height"], b["y"])
                dots = self.page.locator(".dot-cover").bounding_box()
                note = self.page.locator(".takeaway").bounding_box()
                self.assertAlmostEqual(dots["x"], note["x"], delta=1)
                self.assertLess(dots["y"] + dots["height"], note["y"])
                self.assertLessEqual(note["y"] + note["height"], height)
                samples = self.page.locator(".dot-matrix > .on:first-child")
                self.assertAlmostEqual(samples.first.bounding_box()["width"], samples.last.bounding_box()["width"], delta=.1)
                fills = samples.evaluate_all("dots => dots.map(e => getComputedStyle(e,'::before').backgroundImage)")
                self.assertNotEqual(*fills)

    def test_desktop_narrative_follows_one_centered_column(self):
        for width in (881, 1050, 1280, 1512, 1920, 2000, 2560):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 900})
                story = self.page.locator(".story")
                rem = self.page.evaluate("parseFloat(getComputedStyle(document.documentElement).fontSize)")
                font = story.locator(".prose h2 + p").first.evaluate(
                    "e => parseFloat(getComputedStyle(e).fontSize)")
                heading = story.locator("h2").first.bounding_box()
                # 글자 크기를 줄여도 본문과 그래프의 공통 폭은 유지한다.
                if width <= 1920:
                    self.assertEqual(font, 16)
                self.assertAlmostEqual(font, rem - 1, delta=.01)
                self.assertAlmostEqual(heading["width"], 45 * rem, delta=1)
                self.assertAlmostEqual(heading["x"] * 2 + heading["width"], width, delta=1)
                # 절 제목, 본문, 코드 영역과 표는 내용이 바뀌어도 같은 위치에서 시작한다.
                offsets = story.evaluate("""e => [...e.querySelectorAll(
                    ':scope > .prose > :is(h2,p,table), :scope > .jp-CodeCell > details'
                )].filter(el => el.offsetHeight > 0).map(el => el.getBoundingClientRect().left)""")
                self.assertGreater(len(offsets), 50)
                self.assertLess(max(offsets) - min(offsets), 1)

    def test_desktop_margins_hold_with_code_and_appendices_open(self):
        self.page.set_viewport_size({"width": 1512, "height": 710})
        self.page.locator(".deep-dive").evaluate_all("items => items.forEach(e => e.open = true)")
        for opened in (False, True):
            self.page.locator("details.code").evaluate_all(
                "(items, opened) => items.forEach(e => e.open = opened)", opened)
            with self.subTest(opened=opened):
                # 그림과 위젯, 펼친 코드가 본문 양쪽으로 튀어나오지 않아야 한다.
                outside = self.page.locator(".story").evaluate("""story => {
                    const column = story.querySelector('.prose h2').getBoundingClientRect();
                    const blocks = story.querySelectorAll(
                        ':scope > *, .prose > :is(p,h3,table), .jp-CodeCell, details.code[open], ' +
                        'figure.chart, figure.chart img, figure.chart figcaption'
                    );
                    return [...blocks].filter(el => {
                        const rect = el.getBoundingClientRect();
                        return rect.height && (Math.abs(rect.left - column.left) > 1 ||
                                               Math.abs(rect.right - column.right) > 1);
                    }).map(el => el.id || el.className || el.tagName);
                }""")
                self.assertEqual(outside, [])
                self.assertEqual(self.page.locator("figure.chart img:visible").count(), 10)
                self.assertTrue(self.page.locator(".jp-RenderedHTML").evaluate_all(
                    "tables => tables.every(t => t.scrollWidth <= t.clientWidth + 1)"))

    def test_desktop_code_follows_results_and_captions_follow_charts(self):
        self.page.set_viewport_size({"width": 1280, "height": 900})
        self.page.locator(".celltag_decades summary").click()
        self.page.locator('[id="cell-id=predict-fit"] summary').click()
        pairs = [
            (".celltag_decades .jp-Cell-outputWrapper", ".celltag_decades details"),
            ('[id="cell-id=predict-fit"] details', '[id="cell-id=predict-fit"] + .prose'),
            (".finder-search", ".finder-card"),
            (".km-controls", ".km-visual"),
            ("figure.chart .chart-scroll", "figure.chart figcaption"),
        ]
        for width in (1280, 1440, 1920):
            self.page.set_viewport_size({"width": width, "height": 900})
            for before, after in pairs:
                with self.subTest(width=width, control=before):
                    control = self.page.locator(before).first.bounding_box()
                    result = self.page.locator(after).first.bounding_box()
                    self.assertLessEqual(control["y"] + control["height"], result["y"])
                    self.assertAlmostEqual(control["x"], result["x"], delta=1)
                    self.assertAlmostEqual(control["width"], result["width"], delta=1)
            scores = self.page.locator(".celltag_confusion .jp-RenderedText").bounding_box()
            matrix = self.page.locator(".celltag_confusion table").bounding_box()
            self.assertLess(scores["x"] + scores["width"], matrix["x"])
            self.assertLess(scores["y"], matrix["y"] + matrix["height"])
            self.assertLess(matrix["y"], scores["y"] + scores["height"])

    def test_chapter_indicator_tracks_scroll_and_returns_to_cover(self):
        self.page.set_viewport_size({"width": 1280, "height": 850})
        self.page.locator('.topbar a[href="#s7"]').click()
        self.page.wait_for_selector('.topbar a[href="#s7"][aria-current="location"]')
        title = self.page.locator(".brand-title")
        self.assertEqual(title.inner_text(), self.page.locator(".prose:has(#s7) h2").inner_text())
        self.page.set_viewport_size({"width": 320, "height": 720})
        self.page.locator("#s10").evaluate("e => e.scrollIntoView()")
        self.page.wait_for_function("document.querySelector('.toc-link .place').textContent === '10/12'")
        self.assertTrue(self.page.locator(".toc-link .place").is_visible())
        self.assertEqual(self.page.locator(".topbar [aria-current]").count(), 0)
        self.page.evaluate("window.scrollTo(0, 0)")
        self.page.wait_for_function("document.querySelector('.toc-link .place').textContent === ''")
        self.assertEqual(title.text_content(), "AI and Data Analysis Practice")

    def test_cover_disc_and_metric_rings_do_not_cover_text(self):
        for width in (320, 390, 640, 641, 881, 1050, 1280, 1366, 1440, 1920):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 850})
                overlaps = self.page.locator(".disc").evaluate("""disc => {
                    const d = disc.getBoundingClientRect();
                    return Array.from(document.querySelectorAll('.lead-copy h1, .byline, .intro')).some(e => {
                        // 제목 블록의 빈 오른쪽 여백은 빼고 실제 글자 영역만 비교한다.
                        const nodes = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
                        const r = document.createRange();
                        while (nodes.nextNode()) {
                            r.selectNodeContents(nodes.currentNode);
                            if ([...r.getClientRects()].some(t => t.width > 1 && t.right > d.left &&
                                t.bottom > d.top && t.top < d.bottom)) return true;
                        }
                        return false;
                    });
                }""")
                self.assertFalse(overlaps)
                self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)
        rings = self.page.locator(".metrics .meter")
        self.assertEqual(rings.count(), 3)
        for ring in rings.all():
            progress = ring.locator("circle").last
            self.assertEqual(progress.evaluate("e => e.pathLength.baseVal"), 100)
            self.assertEqual(progress.get_attribute("stroke-dasharray"), ring.inner_text().strip("%") + " 100")

    def test_short_route_leads_to_each_calculation_then_exercises(self):
        steps = self.page.locator(".route-step")
        links = self.page.locator("#guide ol a")
        targets = ("s2", "s5", "s7", "s8", "s9", "s10", "s11")
        self.assertEqual(steps.count(), len(targets))
        self.assertEqual(links.count(), len(targets))
        links.first.click()
        for index, target in enumerate(targets):
            with self.subTest(target=target):
                self.assertEqual(links.nth(index).get_attribute("href"), "#" + target)
                self.assertTrue(self.page.url.endswith("#" + target))
                top = self.page.locator("#" + target).bounding_box()["y"]
                self.assertTrue(54 <= top <= 110, top)
                steps.nth(index).locator("a").last.click()
        self.assertTrue(self.page.url.endswith("#exercises"))
        # 연습 문제가 접혀 있던 묶음 하나만 열린다.
        self.assertEqual(self.page.locator(".deep-dive[open]").count(), 1)
        self.assertEqual(self.page.locator("details.deep-dive[open]:has(#exercises)").count(), 1)
        answers = self.page.locator(".prose:has(#exercises) details")
        self.assertEqual(answers.count(), 2)
        answers.nth(1).locator("summary").click()
        self.assertTrue(answers.nth(1).locator("p").is_visible())

    def test_reading_view_shows_results_and_allows_opening_individual_calculations(self):
        self.page.set_viewport_size({"width": 1512, "height": 710})
        self.page.goto(self.url + "#s7")
        self.assertEqual(self.page.locator("#code-mode").count(), 0)
        self.assertEqual(self.page.locator("details.code[open]").count(), 0)
        decades = self.page.locator(".celltag_decades tbody tr")
        self.assertEqual(decades.count(), 4)
        self.assertEqual(len({row.bounding_box()["y"] for row in decades.all()}), 1)
        example = self.page.locator('[id="cell-id=seven-by-hand"]')
        result = example.locator(".jp-RenderedText")
        self.assertTrue(result.is_visible())
        self.assertEqual(result.inner_text().strip(), "34 / 179")
        self.assertLess(example.bounding_box()["height"], 48)
        table = self.page.locator('[id="cell-id=seven-by-hand"] + .prose table').bounding_box()
        self.assertLessEqual(table["y"] + table["height"], 710)
        # 한 단에서 두 번째 표까지 읽으려면 첫 표와 그 해설을 지난다.
        self.page.set_viewport_size({"width": 1512, "height": 900})
        self.page.locator("#s7").evaluate("el => el.scrollIntoView()")
        annual = self.page.locator(".celltag_yearsummary table").bounding_box()
        self.assertGreater(annual["y"], table["y"] + table["height"])
        self.assertLessEqual(annual["y"] + annual["height"], 900)
        summary = example.locator("summary")
        summary.focus()
        self.page.keyboard.press("Enter")
        self.assertTrue(summary.locator(".close-code").is_visible())
        self.assertEqual(self.page.locator("details.code[open]").count(), 1)
        self.assertTrue(example.locator("details pre").is_visible())
        self.assertTrue(result.is_visible())
        self.page.keyboard.press("Space")
        self.assertTrue(summary.locator(".open-code").is_visible())
        self.assertTrue(example.locator("details pre").is_hidden())
        self.assertTrue(result.is_visible())

    def test_long_code_can_scroll_by_keyboard_without_hiding_the_article(self):
        self.page.set_viewport_size({"width": 1512, "height": 710})
        details = self.page.locator(".story > .celltag_fold details.code").first
        details.locator("summary").click()
        code = details.locator("pre")
        self.page.wait_for_function("document.querySelector('details.code[open] pre').tabIndex === 0")
        self.assertLessEqual(code.bounding_box()["height"], 355)
        self.assertTrue(code.evaluate("e => e.scrollHeight > e.clientHeight && e.tabIndex === 0"))
        code.focus()
        self.page.keyboard.press("End")
        self.page.wait_for_function("document.activeElement.scrollTop > 0")
        details.locator("summary").click()
        self.assertTrue(code.is_hidden())

    def test_short_examples_fit_mobile_screens(self):
        self.page.locator(".story > .jp-CodeCell:not(.celltag_fold) details.code").evaluate_all(
            "items => items.forEach(e => e.open = true)")
        blocks = self.page.locator(".story > .jp-CodeCell details.code[open] pre")
        self.assertGreater(blocks.count(), 0)
        for width in (320, 390):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 844})
                overflow = blocks.evaluate_all("""blocks => blocks
                    .filter(el => el.scrollWidth > el.clientWidth + 1)
                    .map(el => el.closest('details').querySelector('summary').innerText)""")
                self.assertEqual(overflow, [])

    def test_opening_code_keeps_its_result_in_place(self):
        for width in (320, 390, 1280, 1512):
            self.page.set_viewport_size({"width": width, "height": 840})
            for cell_id, selector in [("seven-by-hand", ".jp-RenderedText"),
                                      ("decade-count", "table"), ("leak-chart", "figure")]:
                with self.subTest(width=width, cell=cell_id):
                    cell = self.page.locator(f'[id="cell-id={cell_id}"]')
                    cell.evaluate("e => e.scrollIntoView()")
                    result = cell.locator(selector)
                    before = result.bounding_box()
                    toggle = cell.locator("summary")
                    toggle.locator(".code-action").click()
                    self.assertTrue(cell.locator("details pre").is_visible())
                    self.assertEqual(self.page.locator("details.code[open]").count(), 1)
                    self.assertEqual(result.bounding_box(), before)
                    self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)
                    toggle.click()
            self.assertEqual(self.page.locator(".deep-dive[open]").count(), 0)

    def test_code_copy_only_uses_the_open_cell_and_preserves_other_cells(self):
        # 클립보드를 덮어쓰지 않고 두 코드의 복사 결과를 따로 검사한다.
        self.page.set_viewport_size({"width": 1512, "height": 710})
        self.page.evaluate("""() => Object.defineProperty(navigator, 'clipboard', {
            configurable: true, value: {writeText: async value => { window.copied = value; }}
        })""")
        blocks = self.page.locator("details.code")
        self.assertEqual(blocks.count(), blocks.locator("button").count())
        for cell_id in ("seven-by-hand", "annual-loop"):
            block = self.page.locator(f'[id="cell-id={cell_id}"] details.code')
            self.assertTrue(block.locator("button").is_hidden())
            block.locator("summary").click()
            block.get_by_role("button", name="코드 복사").click()
            self.assertEqual(block.locator("[role=status]").inner_text(), "복사했습니다.")
            self.assertEqual(self.page.evaluate("window.copied"), block.locator("pre").text_content())
        self.assertEqual(self.page.locator("details.code[open]").count(), 2)
        self.page.evaluate("() => { navigator.clipboard.writeText = async () => { throw new Error('denied'); }; }")
        block.locator("button").click()
        self.assertIn("선택된 코드", block.locator("[role=status]").inner_text())
        self.assertEqual(self.page.evaluate("getSelection().toString().trimEnd()"),
                         block.locator("pre").text_content().rstrip())
        block.locator("summary").click()
        self.assertTrue(self.page.locator('[id="cell-id=seven-by-hand"] details pre').is_visible())

    def test_exercise_copy_includes_only_the_runnable_python(self):
        # 실제 클립보드는 건드리지 않고 허용·거부 동작을 각각 확인한다.
        self.page.evaluate("""() => Object.defineProperty(navigator, 'clipboard', {
            configurable: true, value: {writeText: async value => { window.copied = value; }}
        })""")
        self.page.goto(self.page.url + "#exercises")      # 접혀 있는 연습 문제를 연다
        blocks = self.page.locator(".prose:has(#exercises) .highlight:has(+ .checkpoint)")
        self.assertEqual(blocks.count(), 2)
        for block in blocks.all():
            block.locator("button").click()
            source = self.page.evaluate("window.copied")
            self.assertEqual(source, block.locator("pre").text_content())
            compile(source, "<실습>", "exec")
        self.page.evaluate("""() => {
            navigator.clipboard.writeText = async () => { throw new Error('denied'); };
        }""")
        blocks.first.locator("button").click()
        self.assertIn("선택된 코드", blocks.first.locator("[role=status]").inner_text())
        self.assertEqual(self.page.evaluate("getSelection().toString().trimEnd()"),
                         blocks.first.locator("pre").text_content().rstrip())

    def test_direct_link_opens_the_relevant_analysis(self):
        self.page.goto(self.page.url + "#units")
        section = self.page.locator("details.deep-dive:has(#units)")
        self.assertTrue(section.locator("h3").first.is_visible())
        self.assertEqual(self.page.locator(".deep-dive[open]").count(), 1)
        self.assertTrue(section.get_by_role("columnheader", name="2년 이내 종료 확률").is_visible())
        self.assertTrue(54 <= self.page.locator("#units").bounding_box()["y"] <= 110)

    def test_exact_name_before_punctuation_free_match(self):
        for query, name in [("마마무+", "마마무+"), ("Mamamoo+", "마마무+"), ("Mamamoo", "마마무"), ("fx", "에프엑스")]:
            with self.subTest(query=query):
                self.search.fill(query)
                self.search.press("Enter")
                self.assertEqual(self.search.input_value(), name)

    def test_missing_group_hides_the_old_card_and_initials_find_a_new_one(self):
        card = self.page.locator(".finder-card")
        empty = self.page.locator(".finder-empty")
        self.search.fill("2NE1")
        self.search.press("Enter")
        self.assertIn("투애니원", card.inner_text())
        self.search.fill("소방차")
        self.search.press("Enter")
        self.assertTrue(empty.is_visible())
        self.assertTrue(card.is_hidden())
        self.search.fill("ㅂㅌㅅㄴㄷ")
        self.search.press("Enter")
        self.assertTrue(empty.is_hidden())
        self.assertTrue(card.is_visible())
        self.assertEqual(self.search.input_value(), "방탄소년단")
        self.assertIn("BTS", card.locator("h4").inner_text())

    def test_identical_korean_names_can_be_selected_and_reopened_by_keyboard(self):
        self.search.fill("버스터즈")
        results = self.page.locator("#finder-list")
        self.assertEqual(results.get_by_role("option").count(), 2)
        # 첫 항목은 Bursters(2014), 둘째는 Busters(2017)다.
        self.search.press("ArrowDown")
        self.search.press("Enter")
        self.assertIn("Busters", self.page.locator(".finder-card h4").inner_text())
        self.assertIn("2017년", self.page.locator(".finder-tags").inner_text())
        self.assertEqual(self.search.get_attribute("aria-expanded"), "false")
        self.search.press("ArrowDown")
        self.assertEqual(self.search.get_attribute("aria-expanded"), "true")
        selected = results.locator('[aria-selected="true"]')
        self.assertEqual(self.search.get_attribute("aria-activedescendant"), selected.get_attribute("id"))
        self.search.press("Enter")
        self.assertIn("Bursters", self.page.locator(".finder-card h4").inner_text())
        self.assertIn("2014년", self.page.locator(".finder-tags").inner_text())

    def test_timeline_labels_do_not_overlap_on_small_screens(self):
        self.page.set_viewport_size({"width": 320, "height": 680})
        self.search.fill("구피")
        self.search.press("Enter")
        start = self.page.locator(".timeline .start").bounding_box()
        seven = self.page.locator(".timeline .at-seven").bounding_box()
        self.assertLess(start["x"] + start["width"], seven["x"])

    def test_list_year_is_distinct_from_official_debut_in_finder(self):
        self.search.fill("Stray Kids")
        self.search.press("Enter")
        note = self.page.locator("#finder-source")
        self.assertIn("목록 기준 2017년", self.page.locator(".finder-tags").inner_text())
        self.assertIn("JYP 공식 데뷔 연도는 2018년", note.inner_text())
        self.assertEqual(note.locator("a").get_attribute("href"), "#s3")
        self.search.fill("BTS")
        self.search.press("Enter")
        self.assertNotIn("JYP", note.inner_text())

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

    def test_expanded_chart_scrolls_fits_and_returns_focus(self):
        opener = self.page.locator("figure.chart:visible button").first
        dialog = self.page.locator("dialog.zoom")
        region = dialog.locator(".full-chart")
        fit = dialog.locator(".zoom-fit")
        opener.click()
        self.assertTrue(dialog.locator(".zoom-hint").is_visible())
        self.assertTrue(region.evaluate("e => e.scrollWidth > e.clientWidth"))
        self.page.keyboard.press("ArrowRight")
        self.page.wait_for_function("document.querySelector('.full-chart').scrollLeft > 0")
        fit.click()
        self.assertTrue(region.evaluate("e => e.scrollWidth <= e.clientWidth && e.scrollHeight <= e.clientHeight"))
        self.assertTrue(dialog.locator(".zoom-hint").is_hidden())
        fit.click()
        self.assertTrue(region.evaluate("e => e.scrollWidth > e.clientWidth"))
        self.page.keyboard.press("Escape")
        self.assertTrue(dialog.is_hidden())
        self.assertTrue(opener.evaluate("e => document.activeElement === e"))
        opener.click()
        dialog.get_by_role("button", name="닫기").click()
        self.assertTrue(dialog.is_hidden())
        self.assertTrue(opener.evaluate("e => document.activeElement === e"))

    def test_all_charts_fit_without_horizontal_scrolling(self):
        # 본문의 그림 5와 접힌 부록의 그림 9까지 확대하기 전에는 한 화면 폭에 들어온다.
        for section in self.page.locator("details.deep-dive:has(figure.chart)").all():
            section.locator("summary").first.click()
        charts = self.page.locator("figure.chart")
        self.assertEqual(charts.count(), 10)
        self.assertEqual(self.page.locator(".celltag_wide figure.chart").count(), 0)
        charts.locator("img").evaluate_all("images => Promise.all(images.map(img => img.decode()))")
        for width in (320, 390, 1280):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 844})
                self.page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
                self.assertEqual(charts.locator("img:visible").count(), 10)
                overflow = charts.evaluate_all("""charts => charts.filter(chart => {
                    const image = chart.querySelector('img').getBoundingClientRect();
                    const box = chart.querySelector('.chart-scroll');
                    return image.left < -1 || image.right > innerWidth + 1 ||
                           chart.scrollWidth > chart.clientWidth + 1 ||
                           (box && box.scrollWidth > box.clientWidth + 1);
                }).map(chart => chart.querySelector('figcaption b').innerText)""")
                self.assertEqual(overflow, [])
                self.assertEqual(charts.locator(".scroll-note, .chart-scroll[tabindex]").count(), 0)
                self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)

    def test_metric_changes_the_tallest_bar_and_year_carries_over_between_groups(self):
        overall = self.page.locator("#risk-1")
        self.assertTrue(overall.is_hidden())
        self.page.locator(".all-years > summary").click()
        self.assertTrue(overall.is_visible())
        second = overall.locator('.year-column:has(input[value="2"]) .bar')
        seventh = overall.locator('.year-column:has(input[value="7"]) .bar')
        self.assertGreater(seventh.bounding_box()["height"], second.bounding_box()["height"])
        self.assertIn("179팀 중 34팀", overall.locator(".year-detail:visible").inner_text())
        self.page.locator('label[for="metric-count"]').click()
        self.assertGreater(second.bounding_box()["height"], seventh.bounding_box()["height"])
        self.assertEqual(second.locator(".bar-number:visible").inner_text(), "50")
        overall.locator('.year-bars input[value="2"]').click()
        self.assertIn("465팀 중 50팀", overall.locator(".year-detail:visible").inner_text())
        self.page.locator('label[for="cohort-2"]').click()
        girls = self.page.locator("#risk-2")
        self.assertEqual(girls.locator(".year-bars input:checked").input_value(), "2")
        self.page.locator('label[for="metric-risk"]').click()
        self.assertIn("2년 후", girls.locator(".year-detail:visible").inner_text())
        girls.locator(".year-bars input:checked").focus()
        for key, year in [("End", "10"), ("Home", "1"), ("ArrowRight", "2")]:
            self.page.keyboard.press(key)
            self.assertEqual(girls.locator(".year-bars input:checked").input_value(), year)

    def test_static_chart_and_article_remain_usable_without_javascript(self):
        page = self.browser.new_page(java_script_enabled=False, viewport={"width": 390, "height": 844})
        self.addCleanup(page.close)
        page.set_default_timeout(5000)
        page.goto(self.page.url, timeout=30_000)
        self.assertTrue(page.locator(".story h2").first.is_visible())
        self.assertTrue(page.locator(".search-trigger").is_hidden())
        code = page.locator("details.code").first
        self.assertTrue(code.locator("pre").is_hidden())
        code.locator("summary").click()
        self.assertTrue(code.locator("pre").is_visible())
        self.assertEqual(code.locator("button").count(), 0)
        self.assertTrue(page.locator("figure.chart img").first.is_visible())
        self.assertTrue(page.locator("figure.chart button").first.is_hidden())
        for widget in ("#group-finder", "#km-explorer"):
            self.assertTrue(page.locator(widget + " .fallback").is_visible())
            self.assertTrue(page.locator(widget + " .live").is_hidden())
        self.assertTrue(page.locator("#risk-1").is_hidden())
        page.locator(".all-years > summary").click()
        self.assertTrue(page.locator("#risk-1").is_visible())
        page.locator('label[for="cohort-2"]').click()
        girls = page.locator("#risk-2")
        self.assertIn("55팀 중 22팀", girls.locator(".year-detail:visible").inner_text())
        page.locator('label[for="metric-count"]').click()
        self.assertEqual(girls.locator(".peak .bar-number:visible").inner_text(), "22")
        girls.locator('.year-bars input[value="6"]').click()
        self.assertIn("6년 후", girls.locator(".year-detail:visible").inner_text())


if __name__ == "__main__":
    unittest.main()
