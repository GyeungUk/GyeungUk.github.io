"""빌드 스크립트(scripts/build_tutorial.py)의 회귀 테스트.

페이지의 위험 그래프, 생존곡선 탐색기, 그룹 검색기에 들어가는 숫자를 손으로 계산할 수 있는
여덟 팀짜리 예제로 확인한다. 노트북을 HTML로 옮길 때 지키는 규칙(그림 설명, 내부 링크, 안전한
JSON)과 저장소에 올린 결과물이 서로 어긋나지 않는지도 여기서 본다.
"""
import json
import re
import shutil
import subprocess
import unittest
import xml.etree.ElementTree as ElementTree
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import unquote

import nbformat
from bs4 import BeautifulSoup
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook, new_output

from scripts import build_tutorial as build

# 여덟 팀짜리 생존 테이블. 데뷔한 해에 끝난 팀(A), 중도절단된 팀(B, E), 소속사를 모르는 팀(E),
# 한글 이름이 없는 팀(E), 유닛(D, G), 성별을 모르는 팀(G)이 하나씩 들어 있다.
FIXTURE = """title,name_ko,debut_year,gender,debut_label,big4,duration,event,reunited,spinoff
A (group),에이,2010,girl,SM,True,0.5,1,False,False
B,비,2025,girl,X,False,1,0,False,False
C,씨,2012,girl,X,False,5,1,True,False
D (South Korean band),디,2014,girl,YG,True,7,1,False,True
E,,2017,girl,,,9,0,False,False
F,에프,2015,boy,X,False,2,1,False,False
G,지,2016,unknown,JYP,True,6,1,False,True
H,에이치,2011,mixed,X,False,10,1,False,False
"""
# 손으로 구한 카플란–마이어 값. 0번은 데뷔한 해(T = 0.5), k번은 데뷔 후 k년이다.
#   0.5년: 8팀 중 1팀 종료 -> 7/8        2년: 6팀 중 1팀 -> 35/48      5년: 5팀 중 1팀 -> 7/12
#   6년: 4팀 중 1팀 -> 7/16              7년: 3팀 중 1팀 -> 7/24       10년: 1팀 중 1팀 -> 0
SURVIVAL = [7 / 8, 7 / 8, 35 / 48, 35 / 48, 35 / 48, 7 / 12, 7 / 16, 7 / 24, 7 / 24, 7 / 24, 0]
AT_RISK = [8, 7, 6, 5, 5, 5, 4, 3, 2, 2, 1]
ENDED = [1, 0, 1, 0, 0, 1, 1, 1, 0, 0, 1]

SVG = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">
 <metadata>만든 날짜</metadata>
 <!-- 주석 -->
 <rect width="10" height="10" fill="#0b645c"/>
 <text x="1" y="5">7년 차 100%</text>
</svg>
"""


def figure_cell(**metadata):
    """그림 하나를 출력한 코드 셀. 실행한 노트북처럼 SVG와 PNG를 함께 담는다."""
    cell = new_code_cell("plt.show()", metadata=metadata)
    cell.outputs = [new_output("display_data", data={"image/svg+xml": SVG, "image/png": "iVBORw0KGgo="})]
    return cell


def text_cell(name="stdout"):
    cell = new_code_cell("print(1)", metadata={"code_title": "설명하는 코드"})
    cell.outputs = [new_output("stream", name=name, text="출력한 글\n")]
    return cell


class FixtureCase(unittest.TestCase):
    """예제 생존 테이블을 임시 파일로 준비한다."""

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.csv = Path(directory.name) / "survival_table.csv"
        self.csv.write_text(FIXTURE, encoding="utf-8")
        self.data = build.read_table(self.csv)


class RiskSeriesTests(FixtureCase):
    def test_annual_risk_sets_and_pooled_neighbors(self):
        # 데뷔한 해에 끝난 팀, 1년 차와 9년 차에 중도절단된 팀이 섞여 있어
        # '위험집합에 들어간 것'과 '사건이 일어난 것'을 따로 세는지 드러난다.
        actual = build.risk_series(self.csv)

        # 각 쌍은 (종료 수, 위험집합). 이웃 연차는 같은 팀이 여러 해에 들어가도 팀-연도로 합산한다.
        expected = {
            "전체": ([(0, 7), (1, 6), (0, 5), (0, 5), (1, 5),
                    (1, 4), (1, 3), (0, 2), (0, 2), (1, 1)], (2, 13)),
            "걸그룹": ([(0, 4), (0, 3), (0, 3), (0, 3), (1, 3),
                     (0, 2), (1, 2), (0, 1), (0, 1), (0, 0)], (1, 7)),
            "보이그룹": ([(0, 1), (1, 1)] + [(0, 0)] * 8, (0, 0)),
        }
        self.assertEqual([group["name"] for group in actual], list(expected))
        for group in actual:
            annual, neighbors = expected[group["name"]]
            self.assertEqual([row["year"] for row in group["annual"]], list(range(1, 11)))
            for row, (events, at_risk) in zip(group["annual"] + [group["neighbors"]], annual + [neighbors]):
                with self.subTest(name=group["name"], year=row.get("year", "neighbors")):
                    self.assertEqual(row["events"], events)
                    self.assertEqual(row["at_risk"], at_risk)
                    if at_risk:
                        self.assertAlmostEqual(row["pct"], 100 * events / at_risk)
                    else:
                        self.assertIsNone(row["pct"])


class SurvivalCurveTests(FixtureCase):
    def test_curve_matches_the_hand_computation(self):
        curve = build.km_curve(self.data, max_year=10)

        self.assertEqual((curve["teams"], curve["events"]), (8, 6))
        self.assertEqual(curve["median"], 6)          # 곡선이 처음 0.5 이하가 되는 해
        self.assertEqual(curve["last"], 10)
        self.assertEqual(curve["survival"], [round(value, 4) for value in SURVIVAL])
        self.assertEqual(curve["at_risk"], AT_RISK)
        self.assertEqual(curve["ended"], ENDED)
        # 이웃 연차(5·6·8·9년)의 팀-연도와 종료 수. 위험 그래프의 '전체'와 같아야 한다.
        self.assertEqual(curve["nearby"], {"events": 2, "at_risk": 13})

    def test_interval_brackets_the_estimate(self):
        curve = build.km_curve(self.data, max_year=10)

        self.assertEqual(len(curve["low"]), len(curve["high"]))
        for low, value, high in zip(curve["low"], curve["survival"], curve["high"]):
            self.assertTrue(0 <= low <= value <= high <= 1, (low, value, high))
        # 생존확률이 0이 된 뒤에는 구간이 정의되지 않는다. 그때는 추정값을 그대로 쓴다.
        self.assertEqual((curve["low"][-1], curve["high"][-1]), (0, 0))

    def test_median_is_the_year_the_curve_reaches_exactly_one_half(self):
        # 여섯 팀이 해마다 한 팀씩 끝나면 3년에 정확히 절반이 남는다. 곱셈으로 구한 값은
        # 0.5000000000000001이어서, 여유 없이 비교하면 중앙값이 4년으로 밀린다.
        rows = ["title,name_ko,debut_year,gender,debut_label,big4,duration,event,reunited,spinoff"]
        rows += [f"T{year},팀{year},2010,girl,X,False,{year},1,False,False" for year in range(1, 7)]
        self.csv.write_text("\n".join(rows) + "\n", encoding="utf-8")
        curve = build.km_curve(build.read_table(self.csv), max_year=10)

        self.assertEqual(curve["survival"][3], 0.5)
        self.assertEqual(curve["median"], 3)

    def test_curve_that_never_reaches_one_half_has_no_median(self):
        censored = self.data[self.data["event"].eq(0)]          # B(1년)와 E(9년)
        curve = build.km_curve(censored, max_year=10)

        self.assertIsNone(curve["median"])
        self.assertEqual(curve["last"], 9)
        self.assertEqual(set(curve["survival"]), {1.0})
        self.assertEqual(sum(curve["ended"]), 0)

    def test_filters_follow_the_notebook_groups(self):
        def chosen(*key):
            return sorted(build.km_filter(self.data, *key)["title"].str[0])

        self.assertEqual(chosen("all", "all", "with"), list("ABCDEFGH"))
        self.assertEqual(chosen("girl", "all", "with"), list("ABCDE"))
        # 소속사를 추정하지 못한 E는 빅4에도 그 외 소속사에도 들어가지 않는다.
        self.assertEqual(chosen("all", "big4", "with"), list("ADG"))
        self.assertEqual(chosen("all", "other", "with"), list("BCFH"))
        self.assertEqual(chosen("all", "all", "without"), list("ABCEFH"))
        self.assertEqual(chosen("girl", "big4", "without"), ["A"])

    def test_explorer_holds_every_combination_that_has_teams(self):
        explorer = build.km_explorer(self.csv, max_year=10)

        self.assertEqual(explorer["max_year"], 10)
        self.assertEqual(explorer["nearby"], list(build.NEARBY_YEARS))
        self.assertEqual(explorer["filters"], build.KM_FILTERS)
        self.assertEqual(explorer["curves"]["all|all|with"], build.km_curve(self.data, max_year=10))
        self.assertEqual(explorer["curves"]["girl|big4|without"]["teams"], 1)
        # 보이그룹은 F 하나이고 빅4가 아니다. 팀이 없는 조합은 싣지 않고, 페이지가 안내문을 보여 준다.
        combinations = product(*(group["options"] for group in build.KM_FILTERS.values()))
        expected = {"|".join(key) for key in combinations} - {"boy|big4|with", "boy|big4|without"}
        self.assertEqual(set(explorer["curves"]), expected)


class FinderTests(FixtureCase):
    def test_summary_of_the_whole_sample(self):
        finder = build.finder_data(self.csv)

        self.assertEqual(finder["teams"], 8)
        # 수집 시점은 중도절단된 팀의 데뷔 연도 + 기간에서 읽는다: B는 2025 + 1, E는 2017 + 9.
        self.assertEqual(finder["observed_until"], 2026)
        self.assertEqual((finder["seven"]["events"], finder["seven"]["at_risk"]), (1, 3))
        self.assertAlmostEqual(finder["seven"]["pct"], 100 / 3)
        self.assertEqual(finder["survival"], [round(value, 4) for value in SURVIVAL])

    def test_one_entry_for_each_group(self):
        entries = build.finder_data(self.csv)["groups"]
        groups = {group["en"]: group for group in entries}

        self.assertEqual(len(entries), 8)
        # 문서 제목 끝의 구분 표시는 떼어 낸다: "D (South Korean band)" -> "D"
        self.assertEqual(groups["D"], {
            "ko": "디", "en": "D", "debut": 2014, "years": 7, "ended": True, "back": False,
            "kind": "걸그룹", "label": "YG", "unit": True,
        })
        self.assertEqual((groups["A"]["years"], groups["A"]["ended"]), (0, True))    # 데뷔한 해에 종료
        self.assertEqual((groups["B"]["years"], groups["B"]["ended"]), (1, False))   # 중도절단
        self.assertTrue(groups["C"]["back"])
        self.assertEqual((groups["E"]["ko"], groups["E"]["label"]), ("E", None))     # 한글 이름·소속사 없음
        self.assertEqual(groups["G"]["kind"], "")                                    # 분류를 모르는 팀
        self.assertEqual(groups["H"]["kind"], "혼성 그룹")
        # 한글 이름 순으로 싣고, 한글 이름이 없는 팀은 맨 뒤에 둔다.
        names = [group["ko"] for group in entries]
        self.assertEqual(names, sorted(names[:-1]) + ["E"])


class NotebookStructureTests(unittest.TestCase):
    def test_guide_stops_match_the_links_in_order(self):
        cells = [
            new_markdown_cell("1. [기초](#s2)\n2. [계산](#compare7)", metadata={"tags": ["story-guide"]}),
            new_markdown_cell('<a id="s2"></a>\n## 2. 기초', metadata={"reading_stop": 1}),
            new_markdown_cell('<a id="compare7"></a>\n### 계산', metadata={"reading_stop": 2}),
        ]
        self.assertEqual(build.reading_guide(new_notebook(cells=cells)),
                         [{"id": "s2", "title": "기초"}, {"id": "compare7", "title": "계산"}])
        with self.assertRaisesRegex(ValueError, "순서"):
            build.reading_guide(new_notebook(cells=cells[:2]))

    def test_deep_dives_cannot_hide_sections_or_overlap(self):
        start = new_markdown_cell("시작", metadata={"dive_title": "보충 자료"})
        end = new_markdown_cell("끝", metadata={"dive_end": True})
        section = new_markdown_cell('<a id="s2"></a>\n## 2. 기초')
        other = new_markdown_cell("다음", metadata={"dive_title": "다음 자료"})
        for cells in ([start], [end], [start, section, end], [start, other, end]):
            with self.subTest(cells=cells), self.assertRaisesRegex(ValueError, "심화"):
                build.reading_guide(new_notebook(cells=cells))

    def test_sections_are_read_from_anchored_headings(self):
        notebook = new_notebook(cells=[
            new_markdown_cell('<a id="s1"></a>\n## 1. 서론: ‘마의 7년’이라는 속설\n\n본문'),
            new_code_cell('# <a id="s2"></a>\n## 2. 코드 셀에 적힌 글은 읽지 않는다'),
            new_markdown_cell('### 1.1 작은 제목\n\n<a id="s11"></a>\n## 11. 결론\n\n<a id="s12"></a>\n## 부록 '),
        ])

        self.assertEqual(build.table_of_contents(notebook), [
            {"id": "s1", "number": "1", "title": "서론: ‘마의 7년’이라는 속설"},
            {"id": "s11", "number": "11", "title": "결론"},
            {"id": "s12", "number": "", "title": "부록"},
        ])

    def test_figures_are_numbered_in_reading_order(self):
        first, second = figure_cell(), figure_cell()
        notebook = new_notebook(cells=[new_markdown_cell("글"), first, text_cell(), second])

        self.assertEqual(build.figure_numbers(notebook), {first["id"]: 1, second["id"]: 2})

    def test_outputs_that_would_look_broken_stop_the_build(self):
        described = {"figure_alt": "막대 그래프", "figure_caption": "연차별 위험"}
        build.check_outputs(new_notebook(cells=[text_cell(), figure_cell(**described)]))

        doubled = figure_cell(**described)
        doubled.outputs = doubled.outputs * 2
        cases = {
            "경고나 오류": text_cell("stderr"),
            "그림이 2개": doubled,
            "대체 텍스트": figure_cell(figure_caption="캡션만 있는 그림"),
            "캡션": figure_cell(figure_alt="대체 텍스트만 있는 그림"),
        }
        for message, cell in cases.items():
            with self.subTest(message=message):
                with self.assertRaisesRegex(ValueError, message):
                    build.check_outputs(new_notebook(cells=[new_markdown_cell("글"), cell]))

    def test_saved_notebook_keeps_only_png_figures(self):
        notebook = new_notebook(cells=[figure_cell(), text_cell()])

        build.strip_svg(notebook)

        self.assertEqual(list(notebook.cells[0].outputs[0]["data"]), ["image/png"])
        self.assertEqual(notebook.cells[1].outputs[0]["text"], "출력한 글\n")


class HtmlPieceTests(unittest.TestCase):
    def test_svg_data_uri_decodes_to_the_same_drawing(self):
        uri = build.svg_data_uri(SVG)
        prefix, payload = uri.split(",", 1)

        self.assertEqual(prefix, "data:image/svg+xml")
        # '#'은 data URI를 끊고 '<'·'>'·'"'·'%'는 속성값을 깨뜨리므로 모두 바뀌어 있어야 한다.
        self.assertNotRegex(payload, r'[#<>"]|%(?![0-9A-F]{2})')
        root = ElementTree.fromstring(unquote(payload))
        namespace = "{http://www.w3.org/2000/svg}"
        self.assertEqual(root.tag, namespace + "svg")
        self.assertEqual(root.get("viewBox"), "0 0 10 10")
        self.assertEqual(root.find(namespace + "rect").get("fill"), "#0b645c")
        self.assertEqual(root.find(namespace + "text").text, "7년 차 100%")
        # 그림에 필요 없는 선언, 메타데이터, 주석은 싣지 않는다.
        self.assertIsNone(root.find(namespace + "metadata"))
        self.assertNotIn("DOCTYPE", unquote(payload))
        self.assertNotIn("주석", unquote(payload))

    def test_svg_with_single_quotes_keeps_its_double_quotes(self):
        svg = """<svg xmlns="http://www.w3.org/2000/svg"><text font-family="'DejaVu Sans'">a</text></svg>"""
        payload = build.svg_data_uri(svg).split(",", 1)[1]

        self.assertNotIn('"', payload)
        text = ElementTree.fromstring(unquote(payload))[0]
        self.assertEqual(text.get("font-family"), "'DejaVu Sans'")

    def test_internal_links_must_have_targets(self):
        page = '<h2 id="s1">서론</h2><a href="#s1">1절</a><a href="https://example.org/#s9">밖</a>'
        build.check_links(page)

        with self.assertRaisesRegex(ValueError, "#s7, #s9"):
            build.check_links(page + '<a href="#s9">9절</a><a href="#s7">7절</a>')

    def test_style_selectors_are_neither_links_nor_targets(self):
        styles = '<style>a[href="#s4"], [id="s7"] { color: teal; }</style>'
        build.check_links(styles)
        with self.assertRaisesRegex(ValueError, "#s7"):
            build.check_links(styles + "<a href='#s7'>7절</a>")

    def test_polish_marks_up_the_text_without_changing_a_letter(self):
        heading = '<h2>7. 7년 무렵</h2>\n'
        page = (heading + '<p>불렀습니다. <a href="https://a.example/1">당시 보도</a> · '
                '<a href="https://b.example/2">개정 안내</a></p>')
        polished = build.polish(page)
        soup = BeautifulSoup(polished, "html.parser")

        # 문단 끝의 바깥 링크 두 개는 참고 줄 하나로 묶인다.
        self.assertEqual([a["href"] for a in soup.select(".references a")],
                         ["https://a.example/1", "https://b.example/2"])
        # 절 제목은 건드리지 않고, 글자는 하나도 바뀌지 않는다.
        self.assertTrue(polished.startswith(heading))
        self.assertEqual(soup.get_text(), BeautifulSoup(page, "html.parser").get_text())

    def test_polish_leaves_links_inside_sentences_alone(self):
        for page in ('<p>문장 속 <a href="https://a.example">링크</a>는 그대로 둡니다.</p>',
                     '<p>다음 절을 보세요. <a href="#s7">7절</a></p>',
                     '<h2>7. 용어 풀이</h2><h3>4.1 정의</h3><blockquote>\n<p><strong>정리</strong> · 인용문</p>\n</blockquote>'):
            with self.subTest(page=page):
                self.assertEqual(build.polish(page), page)

    def test_json_cannot_close_its_script_element(self):
        value = {"ko": "</script><script>alert(1)</script>", "en": "R&B <3", "years": [0.5, None]}
        text = build.json_for_html(value)

        self.assertNotRegex(text, "[<>&]")
        self.assertEqual(json.loads(text), value)
        with self.assertRaises(ValueError):
            build.json_for_html({"pct": float("nan")})      # NaN은 JSON이 아니다


class RenderTests(FixtureCase):
    """작은 노트북을 실제 템플릿으로 옮겨 본다."""

    def render(self):
        notebook = new_notebook(metadata={"title": "시험용 튜토리얼"}, cells=[
            new_markdown_cell("# 제목\n\n**작성자** 아무개", metadata={"tags": ["story-lead"]}),
            new_markdown_cell("2년 뒤와 7년 뒤", metadata={"tags": ["story-comparison"]}),
            new_markdown_cell("### 읽는 법", metadata={"tags": ["story-guide"]}),
            new_markdown_cell("목차", metadata={"tags": ["story-contents"]}),
            new_markdown_cell('<a id="s1"></a>\n## 1. 서론\n\n생존함수 $S(t)$는 [7절](#s7)에서 추정한다.'),
            text_cell(),
            new_markdown_cell("", metadata={"tags": ["widget-finder"]}),
            new_markdown_cell('<a id="s7"></a>\n## 7. 위험'),
            figure_cell(tags=["fold"], code_title="그래프: 연차별 위험",
                        figure_alt="막대 그래프 설명", figure_caption="연차별 위험"),
            new_markdown_cell("", metadata={"tags": ["widget-km"]}),
            new_markdown_cell('<a id="s9"></a>\n## 9. 예측\n\n<a id="s10"></a>\n## 10. 데이터 누출'),
            new_markdown_cell('<a id="s11"></a>\n## 11. 결론'),
        ])
        return BeautifulSoup(build.render_html(notebook, self.csv), "html.parser")

    def test_page_structure(self):
        page = self.render()

        self.assertEqual(page.html["lang"], "ko")
        self.assertEqual(page.title.string, "시험용 튜토리얼")
        self.assertIn("8팀", page.find("meta", attrs={"name": "description"})["content"])
        # 상단 목차로 여는 목록은 절 제목에서 만든다.
        links = page.select(".toc-inline a")
        self.assertEqual([link["href"] for link in links], ["#s1", "#s7", "#s9", "#s10", "#s11"])
        self.assertEqual(page.select_one('.topbar a[href="#s9"]').get_text(), "예측")
        self.assertEqual(links[1].get_text(), "위험")
        self.assertEqual(page.select_one(".prose:has(#s7) h2").get_text(), "7. 위험")
        # 모든 셀은 결과부터 보여 주고 코드는 개별적으로 열 수 있다.
        blocks = page.select("details.code")
        self.assertEqual([block.has_attr("open") for block in blocks], [False, False])
        self.assertEqual(blocks[1].select_one(".code-title").get_text(), "그래프: 연차별 위험")
        # 수식은 빌드할 때 MathML로 바꾼다.
        self.assertTrue(page.select(".prose math"))

    def test_dots_count_only_teams_observed_up_to_each_year(self):
        page = self.render()
        groups = page.select(".dot-cover .sample")
        self.assertEqual(len(groups), 2)
        for block, total, ended in zip(groups, (6, 3), (1, 1), strict=True):
            self.assertEqual(len(block.select(".dot-matrix i")), total)
            self.assertEqual(len(block.select(".dot-matrix i.on")), ended)
            self.assertEqual(block.select_one(".dot-stat").get_text(), f"{ended / total:.1%}")
        self.assertFalse(page.select_one("details.all-years").has_attr("open"))

    def test_figure_carries_its_description(self):
        figure = self.render().select_one("figure.chart")

        self.assertEqual(figure.img["alt"], "막대 그래프 설명")
        self.assertTrue(figure.img["src"].startswith("data:image/svg+xml,"))
        self.assertEqual(figure.figcaption.span.get_text(), "그림 1연차별 위험")

    def test_widgets_receive_the_precomputed_numbers(self):
        page = self.render()

        curves = json.loads(page.find(id="km-data").string)
        self.assertEqual(curves, json.loads(build.json_for_html(build.km_explorer(self.csv))))
        finder = json.loads(page.find(id="finder-data").string)
        self.assertEqual(len(finder["groups"]), 8)
        # 조건마다 고를 수 있는 단추가 있고, 처음에는 각 조건의 첫 번째가 골라져 있다.
        radios = page.select("#km-explorer input[type=radio]")
        self.assertEqual(len(radios), 8)
        self.assertEqual([radio["value"] for radio in radios if radio.has_attr("checked")],
                         ["all", "all", "with"])

    def test_page_is_one_self_contained_file(self):
        page = self.render()

        self.assertFalse(page.select("script[src], link[rel=stylesheet], iframe, object, embed"))
        self.assertFalse([image["src"][:40] for image in page.select("img") if not image["src"].startswith("data:")])


class PageScriptTests(unittest.TestCase):
    def setUp(self):
        self.paths = [build.TEMPLATES / name for name in ("page.js", "risk_chart.js")]

    @unittest.skipUnless(shutil.which("node"), "node가 없어 문법 검사를 건너뜁니다.")
    def test_script_parses(self):
        for path in self.paths:
            with self.subTest(path=path):
                result = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_data_is_never_parsed_as_html(self):
        # 그룹 이름과 소속사 이름은 위키백과에서 온 글이다. 텍스트 노드로만 넣어야 한다.
        script = "\n".join(path.read_text(encoding="utf-8") for path in self.paths)

        self.assertNotRegex(script, r"\.(innerHTML|outerHTML)\s*[+]?=|insertAdjacentHTML\s*\(|document\.write")


class PublishOutputsTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.stage = self.root / "stage"
        self.stage.mkdir()
        self.targets = [self.root / name for name in
                        ("data/survival_table.csv", "notebooks/kpop_survival.ipynb", "docs/index.html")]
        for target in self.targets:
            target.parent.mkdir()
            target.write_bytes(b"old")
            (self.stage / target.name).write_bytes(b"new")

    def fail_last_replace(self, fail_restore=False):
        replace = Path.replace

        def interrupted(source, target):
            if target == self.targets[-1]:
                raise PermissionError("페이지 교체 실패")
            if fail_restore and source.parent != self.stage and target == self.targets[1]:
                raise PermissionError("노트북 복구 실패")
            return replace(source, target)

        with patch.object(Path, "replace", interrupted):
            build.publish_outputs(self.stage, self.targets)

    def test_success_replaces_all_three_and_cleans_backups(self):
        build.publish_outputs(self.stage, self.targets)

        self.assertEqual([path.read_bytes() for path in self.targets], [b"new"] * 3)
        self.assertFalse(list(self.root.glob(".tutorial-backup-*")))

    def test_each_replacement_can_fail_without_mixing_versions(self):
        replace = Path.replace
        for failed in self.targets:
            with self.subTest(file=failed.name):
                for target in self.targets:
                    (self.stage / target.name).write_bytes(b"new")

                def interrupted(source, target):
                    if source.parent == self.stage and target == failed:
                        raise PermissionError("교체 실패")
                    return replace(source, target)

                with patch.object(Path, "replace", interrupted), self.assertRaises(PermissionError):
                    build.publish_outputs(self.stage, self.targets)
                self.assertEqual([path.read_bytes() for path in self.targets], [b"old"] * 3)
                self.assertFalse(list(self.root.glob(".tutorial-backup-*")))

    def test_failure_restores_replaced_files_and_removes_new_files(self):
        table, notebook, page = self.targets
        table.unlink()
        with self.assertRaisesRegex(PermissionError, "페이지 교체 실패"):
            self.fail_last_replace()

        self.assertFalse(table.exists())
        self.assertEqual(notebook.read_bytes(), b"old")
        self.assertEqual(page.read_bytes(), b"old")
        self.assertFalse(list(self.root.glob(".tutorial-backup-*")))

    def test_failed_restore_keeps_backup_and_continues_other_restores(self):
        table, notebook, page = self.targets
        with self.assertRaisesRegex(RuntimeError, "노트북 복구 실패") as caught:
            self.fail_last_replace(fail_restore=True)

        shutil.rmtree(self.stage)  # main의 임시 폴더가 지워져도 복구할 수 있어야 한다.
        backup, = self.root.glob(".tutorial-backup-*")
        self.assertIn(str(backup), str(caught.exception))
        self.assertIsInstance(caught.exception.__cause__, PermissionError)
        self.assertEqual((backup / notebook.name).read_bytes(), b"old")
        self.assertEqual(table.read_bytes(), b"old")
        self.assertEqual(page.read_bytes(), b"old")


class PublishedFilesTests(unittest.TestCase):
    """저장소에 올린 노트북, 생존 테이블, 페이지가 과제 요건을 지키고 서로 맞는지 확인한다.

    노트북이나 데이터를 고친 뒤 `python scripts/build_tutorial.py`를 다시 돌리지 않으면 여기서 걸린다.
    """

    @classmethod
    def setUpClass(cls):
        cls.table = build.ROOT / "data" / "processed" / "survival_table.csv"
        cls.notebook = nbformat.read(build.NOTEBOOK, as_version=4)
        cls.code = [cell for cell in cls.notebook.cells if cell.cell_type == "code"]
        cls.html = (build.ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        cls.page = BeautifulSoup(cls.html, "html.parser")

    def test_assignment_minimums(self):
        # 과제 지침: 글 1,500단어 이상, 실제로 일하는 파이썬 코드 150줄 이상.
        prose = [cell.source for cell in self.notebook.cells if cell.cell_type == "markdown"]
        lines = [line.strip() for cell in self.code for line in cell.source.splitlines()]
        working = [line for line in lines if line and not line.startswith("#")]

        self.assertGreaterEqual(sum(len(text.split()) for text in prose), 1500)
        self.assertGreaterEqual(len(working), 150)

    def test_author_follows_the_title(self):
        opening = self.notebook.cells[0].source.splitlines()

        self.assertTrue(opening[0].startswith("# "))
        self.assertIn("김경욱", next(line for line in opening[1:] if line.strip()))
        author = self.page.select_one(".lead-copy h1 + .byline")
        self.assertIn("작성자", author.get_text())
        self.assertIn("김경욱", author.strong.get_text())

    def test_bold_numbers_render_without_markdown_delimiters(self):
        # 괄호나 %로 끝나는 강조 뒤에 조사가 붙으면 ** 표시가 그대로 보일 수 있다.
        for block in self.page.select(".lead-copy p, .prose p, .prose li, .prose td"):
            self.assertNotIn("**", block.get_text())

    def test_range_tildes_cannot_turn_into_strikethrough(self):
        # GitHub와 JupyterLab은 한 문단에 붙여 쓴 ~가 둘 있으면 그 사이의 글을 취소선으로 그린다.
        # 그래서 노트북의 글과 저장소의 마크다운 문서에서는 범위를 나타내는 물결표를 \~로 적는다.
        # 코드 조각, 수식, 링크 주소, HTML 태그 안의 물결표는 해당하지 않는다.
        untouched = re.compile(r"```.*?```|`[^`\n]*`|\$\$.*?\$\$|\$[^$\n]*\$|\]\([^)\s]*\)|<[^>\n]*>", re.S)
        texts = {name: (build.ROOT / name).read_text(encoding="utf-8")
                 for name in ("README.md", "PLAN.md")}
        texts.update({f"노트북 셀 {index}": cell.source for index, cell in enumerate(self.notebook.cells)
                      if cell.cell_type == "markdown"})

        for name, text in texts.items():
            for paragraph in re.split(r"\n\s*\n", untouched.sub("", text)):
                with self.subTest(where=name, paragraph=paragraph[:40]):
                    self.assertLess(len(re.findall(r"(?<!\\)~", paragraph)), 2)
        self.assertNotIn("\\~", self.page.get_text())       # 페이지에는 역슬래시가 남지 않는다

    def test_notebook_is_saved_as_executed(self):
        self.assertTrue(all(cell.execution_count for cell in self.code if cell.source.strip()))
        build.check_outputs(self.notebook)       # 경고 출력이 없고 그림마다 설명이 있다
        formats = {name for cell in self.code for output in cell.outputs for name in output.get("data", {})}
        self.assertIn("image/png", formats)
        self.assertNotIn("image/svg+xml", formats)

    def test_all_number_checks_pass_in_the_notebook_and_page(self):
        check = self.code[-1]
        self.assertEqual(check.id, "check-numbers")
        message = "".join(out.text for out in check.outputs if out.get("name") == "stdout").strip()
        self.assertIn("29묶음이 실행 결과와 일치합니다.", message)
        self.assertIn(message, [block.get_text(strip=True) for block in self.page.select(".jp-RenderedText")])

    def test_notebook_and_build_script_compare_the_same_years(self):
        source = "\n".join(cell.source for cell in self.code)
        years = re.search(r"^NEARBY_YEARS = \(([\d, ]+)\)", source, re.M)

        self.assertEqual(tuple(int(year) for year in years.group(1).split(",")), build.NEARBY_YEARS)

    def test_gap_shows_both_denominators_and_percentage_points(self):
        groups = self.page.select(".gap-equation > div")
        self.assertEqual([[dd.get_text(strip=True) for dd in group.select("dd")] for group in groups],
                         [["19.0%", "34 / 179"], ["12.3%", "92 / 747"], ["6.7%p"]])

    def test_decade_bars_are_shares_of_the_full_sample(self):
        table = self.page.select_one(".celltag_decades table")
        self.assertEqual(len(table.select("thead tr")), 1)
        self.assertEqual(table.select_one("thead th").get_text(strip=True), "연대")
        counts = table.select("tbody td[data-bar]")
        self.assertEqual(len(counts), 4)
        for count in counts:
            self.assertEqual(count["style"], f"--share:{int(count.get_text()) / 581:.2%}")

    def test_two_year_risks_use_each_years_risk_set(self):
        data = build.read_table(self.table)
        groups = {"유닛·파생 그룹": data.spinoff, "방송 프로그램 출신": data.from_show,
                  "그 밖의 그룹": ~(data.spinoff | data.from_show)}
        table = self.page.find("th", string="2년 이내 종료 확률").find_parent("table")
        self.assertEqual(len(table.select("tbody tr")), len(groups))
        for row in table.select("tbody tr"):
            name, size, censored, risk, interval, _ = [cell.get_text(strip=True) for cell in row.select("th,td")]
            group = data[groups[name]]
            with self.subTest(group=name):
                self.assertEqual(int(size), len(group))
                self.assertEqual(int(censored), len(group.query("duration < 2 and event == 0")))
                survival = 1
                for year in (0.5, 1, 2):
                    ends = group.loc[group.duration.eq(year), "event"].sum()
                    survival *= 1 - ends / group.duration.ge(year).sum()
                self.assertEqual(risk, f"{1 - survival:.0%}")
                low, high = (int(x.rstrip("%")) for x in interval.split("–"))
                self.assertLessEqual(low, 100 * (1 - survival))
                self.assertGreaterEqual(high, 100 * (1 - survival))

    def test_seventh_year_test_uses_only_fully_observed_cohorts(self):
        # 2019년 데뷔 팀은 2026년 10월까지만 관찰했다. 그해에 이미 끝난 팀도 함께 제외한다.
        data = build.read_table(self.table)
        eligible = data[(data.debut_year <= 2018) & (data.duration >= 7)]
        header, = self.page.find_all("th", string="7년 뒤 종료")
        table = header.find_parent("table")
        self.assertIsNone(table.find_parent("details"))
        columns = [th.get_text(strip=True) for th in header.parent.select("th")]
        rows = table.select("tbody tr")
        self.assertEqual(len(rows), 2)
        counts = {}
        for row in rows:
            values = [cell.get_text(strip=True) for cell in row.select("th,td")]
            counts[values[0]] = dict(zip(columns, values, strict=True))

        self.assertEqual(set(counts), {"보이그룹", "걸그룹"})
        for name, gender in (("보이그룹", "boy"), ("걸그룹", "girl")):
            group = eligible[eligible.gender == gender]
            ended = group.first_end_year.eq(group.debut_year + 7).sum()
            with self.subTest(group=name):
                self.assertEqual(int(counts[name]["7년 뒤 종료"]), ended)
                self.assertEqual(int(counts[name]["7년을 넘김"]), len(group) - ended)
                self.assertEqual(counts[name]["종료 비율"], f"{ended / len(group):.1%}")

    def test_each_result_has_its_own_notebook_source(self):
        self.assertIsNone(self.page.select_one("#code-mode"))
        self.assertEqual(len(self.code), len(self.page.select("details.code")))
        for cell in self.code:
            with self.subTest(cell=cell.id):
                wrapper = self.page.find(id="cell-id=" + cell.id)
                block = wrapper.select_one("details.code")
                self.assertFalse(block.has_attr("open"))
                self.assertEqual(block.select_one("pre").get_text().rstrip(), cell.source.rstrip())
                if cell.outputs:
                    self.assertIsNotNone(wrapper.select_one(".jp-Cell-outputWrapper"))
                    self.assertEqual(wrapper.find_all(recursive=False)[-1], block)

    def test_main_analysis_and_supplementary_model_are_separate(self):
        main = "\n".join(block.get_text() for block in self.page.select("details.code")
                         if not block.find_parent(class_="deep-dive"))
        extra = "\n".join(block.get_text() for block in self.page.select(".deep-dive details.code"))
        self.assertIn("chi2_contingency", main)
        self.assertIn("LogisticRegression", main)
        self.assertNotIn("CoxPHFitter", main)
        self.assertIn("CoxPHFitter", extra)

    def test_web_practice_includes_the_columns_needed_before_saving(self):
        # '코드 보기'만 순서대로 펼쳐도 열 생성이 저장보다 먼저 나와야 한다.
        main = [cell["id"] for cell in self.page.select(".story > .jp-CodeCell")]
        order = ["04_clean-f7ffb516", "04_clean-1e12dbd2", "04_clean-12642bcc", "04_clean-8c9f16d7"]
        start = main.index("cell-id=" + order[0])
        self.assertEqual(main[start:start + 4], ["cell-id=" + step for step in order])
        check = self.page.find(id="cell-id=check-numbers").find_parent(class_="deep-dive")
        self.assertIn("전체 노트북", check.summary.get_text())

    def test_recall_labels_and_precision_match_the_confusion_matrix(self):
        rows = self.page.select(".celltag_confusion tbody tr")
        (ended, missed), (false_end, stayed) = [
            [int(td.get_text()) for td in row.select("td")] for row in rows
        ]
        expected = {
            "전체 정확도": (ended + stayed) / (ended + missed + false_end + stayed),
            "종료 재현율": ended / (ended + missed),
            "지속 재현율": stayed / (false_end + stayed),
        }
        results = self.page.select_one(".prose.metrics")
        actual = {li.strong.get_text(): li.select_one(".meter").get_text() for li in results.select("li")}
        self.assertEqual(actual, {label: f"{rate:.1%}" for label, rate in expected.items()})
        self.assertIn(f"정밀도는 {stayed / (missed + stayed):.1%}", results.get_text())

    def test_year_end_comparison_matches_the_available_cohorts(self):
        # 각 연차가 2025년 안에 오는 팀만 분모에 포함한다.
        data = build.read_table(self.table)
        display = self.page.find(id="cell-id=cutoff-comparison")
        rows = display.select("tbody tr")
        self.assertEqual(len(rows), 10)
        for year, row in enumerate(rows, 1):
            active = data[(data.debut_year + year <= 2025) & (data.duration >= year)]
            ended = active.first_end_year.eq(active.debut_year + year).sum()
            self.assertEqual([float(c.get_text()) for c in row.select("th,td")],
                             [year, len(active), ended, round(100 * ended / len(active), 1)])
        self.assertIn("18.9%", self.page.select_one(".prose:has(#s11)").get_text())

    def test_page_was_built_from_the_saved_notebook_and_table(self):
        def embedded(name):
            return json.loads(self.page.find(id=name).string)

        def recomputed(value):
            return json.loads(build.json_for_html(value))

        self.assertEqual(embedded("km-data"), recomputed(build.km_explorer(self.table)))
        self.assertEqual(embedded("finder-data"), recomputed(build.finder_data(self.table)))
        self.assertEqual(self.page.title.string, self.notebook.metadata["title"])
        sections = build.table_of_contents(self.notebook)
        self.assertEqual([link["href"] for link in self.page.select(".toc-inline a")],
                         ["#" + section["id"] for section in sections])
        figures = build.figure_numbers(self.notebook)
        self.assertEqual(len(figures), 10)
        self.assertEqual(len(self.page.select("figure.chart")), len(figures))
        wide = [cell.id for cell in self.code if cell.id in figures and "wide" in cell.metadata.get("tags", [])]
        self.assertEqual(wide, [])
        self.assertFalse(self.page.select(".celltag_wide figure.chart"))
        self.assertEqual([label.get_text(strip=True) for label in self.page.select("figure.chart figcaption b")],
                         [f"그림 {number}" for number in figures.values()])

    def test_short_route_is_visible_without_opening_supplements(self):
        ids = [element["id"] for element in self.page.select("[id]")]
        self.assertEqual(len(ids), len(set(ids)))
        targets = [a["href"] for a in self.page.select("#guide ol a")]
        self.assertEqual(targets, ["#s2", "#s5", "#s7", "#s8", "#s9", "#s10", "#s11"])
        self.assertEqual([cell.metadata.reading_stop for cell in self.notebook.cells
                          if "reading_stop" in cell.metadata], list(range(1, 8)))
        links = self.page.select(".route-step a:last-child")
        self.assertEqual([link["href"] for link in links], targets[1:] + ["#exercises"])
        for target in targets:
            self.assertIsNone(self.page.select_one(target).find_parent("details"))
        # 마지막 단계에서 연습 문제를 담은 묶음으로 이동한다.
        self.assertIn("deep-dive", self.page.select_one("#exercises").find_parent("details")["class"])
        self.assertFalse(self.page.select(".deep-dive .route-step, .deep-dive .deep-dive"))
        expected = [c.metadata.dive_title for c in self.notebook.cells if "dive_title" in c.metadata]
        self.assertEqual([s.get_text() for s in self.page.select(".deep-dive > summary")],
                         expected)

    def test_lead_chart_answers_two_different_questions(self):
        group = build.risk_series(self.table)[0]
        self.assertEqual(max(group["annual"], key=lambda row: row["events"])["year"], 2)
        self.assertEqual(max(group["annual"], key=lambda row: row["pct"])["year"], 7)
        cover = self.page.select(".dot-groups .sample")
        self.assertEqual(len(cover), 2)
        note = next(cell for cell in self.notebook.cells if cell.id == "lead-comparison")
        for sample, year in zip(cover, (2, 7), strict=True):
            row = group["annual"][year - 1]
            n, k, pct = row["at_risk"], row["events"], row["pct"]
            self.assertEqual(sample.select_one(".dot-label").text, f"데뷔 {year}년 뒤")
            self.assertEqual(sample.select_one(".dot-stat").text, f"{pct:.1f}%")
            self.assertIn(f"| {year}년 | {n}팀 | {k}팀 | {pct:.1f}% |", note.source)
        self.assertIn(self.page.select_one(".takeaway").text, note.source)
        bars = self.page.select("#risk-1 .year-column")
        self.assertEqual(len(bars), len(group["annual"]))
        for bar, row in zip(bars, group["annual"]):
            self.assertEqual(bar.select_one(".as-count").text, str(row["events"]))
            self.assertEqual(bar.select_one(".as-risk").text, f'{row["pct"]:.1f}')
            self.assertIn(f'{row["at_risk"]}팀 중 {row["events"]}팀', bar.select_one(".year-detail").text)

    def test_glossary_keeps_the_shape_its_narrow_layout_expects(self):
        # 좁은 화면에서는 page.css가 12절의 용어 풀이 표를 용어마다 한 덩어리로 쌓아 보여 준다.
        # 그 규칙은 '#s12가 들어 있는 글 묶음 바로 아래의 표 하나, 칸은 용어·영어·뜻·설명하는 곳'을 전제로 한다.
        block = self.page.find(id="s12").find_parent(class_="prose")
        tables = block.find_all("table", recursive=False)

        self.assertEqual(len(tables), 1)
        self.assertEqual([cell.get_text(strip=True) for cell in tables[0].select("thead th")],
                         ["용어", "영어", "뜻", "설명하는 곳"])
        self.assertIn(".prose:has(#s12) > table", self.html)

    def test_page_is_one_self_contained_file(self):
        self.assertFalse(self.page.select("script[src], link[rel=stylesheet], iframe, object, embed"))
        images = self.page.select("img")
        self.assertTrue(images)
        self.assertTrue(all(image["src"].startswith("data:") and image.get("alt") for image in images))
        build.check_links(self.html)


if __name__ == "__main__":
    unittest.main()
