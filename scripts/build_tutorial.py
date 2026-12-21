"""저장된 원자료로 노트북을 실행하고 GitHub Pages용 HTML을 만든다.

    python scripts/build_tutorial.py

노트북을 처음부터 실행한 뒤 세 파일을 차례로 바꾼다. 교체 중 예외가 나면 바꾼 파일을 복구한다.

    data/processed/survival_table.csv   노트북이 저장한 생존 테이블
    notebooks/kpop_survival.ipynb       실행 결과가 담긴 노트북 (그림은 PNG)
    docs/index.html                     GitHub Pages가 내보내는 페이지 (그림은 SVG, 탐색기 포함)

페이지의 탐색기에 들어가는 숫자도 여기서 생존 테이블로 계산한다. 브라우저의 스크립트는
이미 계산된 값을 그리기만 하므로, 본문과 탐색기의 숫자가 서로 어긋나지 않는다.
"""

import json
import math
import os
import re
import shutil
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from urllib.parse import quote

import nbformat
import numpy as np
import pandas as pd
from bs4 import BeautifulSoup
from latex2mathml.converter import convert
from lifelines import KaplanMeierFitter
from nbclient import NotebookClient
from nbconvert import HTMLExporter
from nbconvert.filters.markdown_mistune import IPythonRenderer, MarkdownWithMath
from pygments.formatters import HtmlFormatter

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "kpop_survival.ipynb"
TEMPLATES = Path(__file__).resolve().parent / "templates"
SITE_URL = "https://gyeunguk.github.io/"
REPOSITORY_URL = "https://github.com/GyeungUk/GyeungUk.github.io"

NEARBY_YEARS = (5, 6, 8, 9)   # 7년 지점과 비교하는 이웃 연차. 노트북의 NEARBY_YEARS와 같다.
KM_MAX_YEAR = 15              # 생존곡선 탐색기의 가로축 범위
KM_FILTERS = {
    "gender": {"legend": "그룹 분류", "options": {"all": "전체", "boy": "보이그룹", "girl": "걸그룹"}},
    "label": {"legend": "데뷔 소속사", "options": {"all": "전체", "big4": "빅4", "other": "그 외 소속사"}},
    "units": {"legend": "유닛·파생 그룹", "options": {"with": "포함", "without": "제외"}},
}
GENDER_KO = {"boy": "보이그룹", "girl": "걸그룹", "mixed": "혼성 그룹"}
DISAMBIGUATOR = re.compile(r"\s*\((?:[^()]*\s)?(?:band|group|duo|trio)\)$")   # "Ive (group)" -> "Ive"
SECTION = re.compile(r'<a id="(s\d+)"></a>\s*\n##\s+(?:(\d+)\.\s+)?(.+)')
# 문장이 끝난 뒤 문단 끝에 나열한 바깥 링크 (polish 참고)
LINK = r'<a href="https?://[^"]+">(?:(?!</a>).)+</a>'
TRAILING_LINKS = re.compile(rf"(?<=[.?!]) ({LINK}(?: · {LINK})*)</p>")


class TutorialRenderer(IPythonRenderer):
    """절 번호를 따로 표시하고 외부 스크립트 없이 읽을 수 있는 MathML을 만든다."""

    def heading(self, text, level, **attrs):
        if level == 1:
            text = re.sub(r'(‘[^’]+’)$', r'<span class="subject">\1</span>', text)
        elif level == 2:
            text = re.sub(r'^(\d+\.) ', r'<span class="chapter-number">\1</span> ', text)
        return super().heading(text, level, **attrs)

    def inline_math(self, body):
        return convert(body)

    def block_math(self, body):
        return convert(body, display="block")


def polish(html):
    """문장이 끝난 뒤 문단 끝에 나열한 바깥 링크를 한 줄 아래의 참고 목록으로 내린다. 글자는 바꾸지 않는다."""
    return TRAILING_LINKS.sub(r' <span class="references">\1</span></p>', html)


def metric_rings(html):
    """평가 지표의 원은 본문에 적힌 비율만큼 채운다. 값은 글자로도 남긴다."""
    return re.sub(
        r'<strong>(\d+(?:\.\d+)?)%</strong>',
        r'<strong class="meter">\1%<svg aria-hidden="true" viewBox="0 0 100 100">'
        r'<circle cx="50" cy="50" r="45"/>'
        r'<circle cx="50" cy="50" r="45" pathLength="100" stroke-dasharray="\1 100"/>'
        r'</svg></strong>', html)


def format_tables(html, tags):
    """판다스 표의 행 이름을 머리글에 합치고, 두 비교 표에는 수치에 비례하는 막대를 더한다."""
    if "dataframe" not in html:
        return html
    fragment = BeautifulSoup(html, "html.parser")
    for table in fragment.select("table.dataframe"):
        rows = table.select("thead tr")
        if len(rows) == 2:
            top, bottom = [row.find_all("th") for row in rows]
            if (top and len(top) == len(bottom) and not top[0].get_text(strip=True)
                    and not any(th.get_text(strip=True) for th in bottom[1:])):
                top[0].string = bottom[0].get_text(strip=True)
                rows[1].decompose()
        for header in table.select("thead th"):
            header["scope"] = "col"
        for header in table.select("tbody th"):
            header["scope"] = "row"
        if "groups" in tags or "decades" in tags:
            cells = table.select("tbody td:last-child")
            numbers = [float(td.get_text(strip=True).removesuffix("%")) for td in cells]
            total = 100 if "groups" in tags else sum(numbers)
            for td, value in zip(cells, numbers):
                td["data-bar"] = ""
                td["style"] = f"--share:{value / total:.2%}"
    return str(fragment)


# ── 생존 테이블에서 만드는 숫자 ─────────────────────────────────────────────────

def read_table(processed_csv):
    """노트북이 저장한 생존 테이블을 읽고 소속사 구분 열을 붙인다."""
    data = pd.read_csv(processed_csv)
    # big4 열은 True / False / 빈칸(소속사를 추정하지 못한 팀)이다.
    kinds = {True: "big4", False: "other", "True": "big4", "False": "other"}
    data["label_kind"] = data["big4"].map(kinds) if "big4" in data else None
    return data


def risk_counts(events, at_risk):
    return {"events": events, "at_risk": at_risk, "pct": 100 * events / at_risk if at_risk else None}


def year_counts(data, year):
    """노트북 7절의 연차별 집계와 같은 정의로 한 연차의 종료 수와 위험집합을 센다.

    데뷔한 해에 첫 구간이 끝난 그룹의 기간은 0.5로 기록되어 있다.
    """
    t = 0.5 if year == 0 else year
    events = int((data["duration"].eq(t) & data["event"].eq(1)).sum())
    return risk_counts(events, int(data["duration"].ge(t).sum()))


def pooled(rows):
    return risk_counts(sum(row["events"] for row in rows), sum(row["at_risk"] for row in rows))


def risk_series(processed_csv):
    """노트북과 같은 연도 차이로 위험집합을 만들고, 이웃 연차의 팀-연도를 합산한다."""
    data = pd.read_csv(processed_csv, usecols=["gender", "duration", "event"])
    groups = [("전체", data), ("걸그룹", data[data.gender == "girl"]), ("보이그룹", data[data.gender == "boy"])]
    series = []
    for name, group in groups:
        annual = [{"year": year, **year_counts(group, year)} for year in range(1, 11)]
        neighbors = pooled([row for row in annual if row["year"] in NEARBY_YEARS])
        series.append({"name": name, "annual": annual, "neighbors": neighbors})
    return series


def km_filter(data, gender, label, units):
    """탐색기의 세 가지 조건으로 표본을 고른다. 노트북 8절의 집단 정의와 같다."""
    if gender != "all":
        data = data[data["gender"].eq(gender)]
    if label != "all":
        data = data[data["label_kind"].eq(label)]      # 소속사를 추정하지 못한 팀은 빠진다
    if units == "without":
        data = data[~data["spinoff"].astype(bool)]
    return data


def km_curve(data, max_year=KM_MAX_YEAR):
    """한 집단의 카플란–마이어 곡선과 연차별 위험집합을 연 단위 배열로 요약한다.

    배열의 0번은 데뷔한 해(T = 0.5), k번은 데뷔 후 k년이다. survival[k]는 그 연차의 종료를
    반영한 직후의 값이고 at_risk[k]는 반영하기 직전에 남아 있던 팀 수다.
    """
    fit = KaplanMeierFitter().fit(data["duration"], data["event"])
    times = [0.5, *range(1, max_year + 1)]
    survival = fit.survival_function_at_times(times).to_numpy()
    interval = fit.confidence_interval_survival_function_.reindex(times, method="ffill").to_numpy()
    # 생존확률이 0이 되면 구간이 정의되지 않는다. 그때는 추정값을 그대로 쓴다.
    low, high = (np.where(np.isnan(side), survival, side) for side in interval.T)
    annual = [year_counts(data, year) for year in range(max_year + 1)]
    nearby = pooled([annual[year] for year in NEARBY_YEARS])
    # 중앙값은 곡선이 처음 0.5 이하가 되는 시점이다. 곡선은 곱셈을 거듭해 구하므로 정확히
    # 0.5여야 할 값이 0.5000000000000001로 계산될 수 있다. 그 오차로 중앙값이 한 해 밀리지
    # 않도록 작은 여유를 두고 비교한다. 노트북의 km_median과 같은 규칙이다.
    curve = fit.survival_function_["KM_estimate"]
    reached = curve.index[curve <= 0.5 + 1e-9]
    return {
        "teams": len(data),
        "events": int(data["event"].sum()),
        "median": float(reached[0]) if len(reached) else None,
        "last": float(min(data["duration"].max(), max_year)),   # 곡선을 그릴 수 있는 마지막 시점
        "survival": [round(float(value), 4) for value in survival],
        "low": [round(float(value), 4) for value in low],
        "high": [round(float(value), 4) for value in high],
        "at_risk": [row["at_risk"] for row in annual],
        "ended": [row["events"] for row in annual],
        "nearby": {"events": nearby["events"], "at_risk": nearby["at_risk"]},
    }


def km_explorer(processed_csv, max_year=KM_MAX_YEAR):
    """생존곡선 탐색기가 쓰는 조건 조합별 곡선. 브라우저는 이 값을 그리기만 한다."""
    data = read_table(processed_csv)
    curves = {}
    for key in product(*(group["options"] for group in KM_FILTERS.values())):
        subset = km_filter(data, *key)
        if len(subset):
            curves["|".join(key)] = km_curve(subset, max_year)
    return {"max_year": max_year, "nearby": list(NEARBY_YEARS), "filters": KM_FILTERS, "curves": curves}


def finder_data(processed_csv):
    """그룹 검색기가 쓰는 팀별 요약과 전체 표본의 생존확률."""
    data = read_table(processed_csv)
    fit = KaplanMeierFitter().fit(data["duration"], data["event"])
    longest = int(data["duration"].max())
    survival = fit.survival_function_at_times([0.5, *range(1, longest + 1)])
    censored = data[data["event"].eq(0)]
    observed = censored if len(censored) else data
    groups = []
    for row in data.sort_values(["name_ko", "debut_year"]).itertuples():
        english = DISAMBIGUATOR.sub("", row.title)
        groups.append({
            "ko": row.name_ko if isinstance(row.name_ko, str) else english,
            "en": english,
            "debut": int(row.debut_year),
            "years": int(row.duration),                 # 연도 차이. 데뷔한 해에 끝났으면 0
            "ended": bool(row.event),
            "back": bool(row.reunited),
            "kind": GENDER_KO.get(row.gender, ""),
            "label": row.debut_label if isinstance(row.debut_label, str) else None,
            "unit": bool(row.spinoff),
        })
    return {
        "teams": len(data),
        "observed_until": int((observed["debut_year"] + observed["duration"]).max()),
        "seven": year_counts(data, 7),
        "survival": [round(float(value), 4) for value in survival],   # 0번은 데뷔한 해, k번은 k년
        "groups": groups,
    }


# ── 노트북에서 읽는 구조 ───────────────────────────────────────────────────────

def table_of_contents(notebook):
    """`<a id="s7"></a>` 다음 줄의 2단계 제목을 절 목록으로 읽는다."""
    return [
        {"id": match.group(1), "number": match.group(2) or "", "title": match.group(3).strip()}
        for cell in notebook.cells if cell.cell_type == "markdown"
        for match in SECTION.finditer(cell.source)
    ]


def reading_guide(notebook):
    """노트북의 읽기 순서와 웹 본문의 다음 단계가 서로 맞는지 확인한다."""
    steps = []
    stops = []
    inside = False
    for cell in notebook.cells:
        meta = cell.metadata
        if "story-guide" in meta.get("tags", []):
            steps.extend({"title": title, "id": target} for title, target in
                         re.findall(r"^\d+\.\s+\[([^\]]+)\]\(#([\w-]+)\)", cell.source, re.M))
        if meta.get("dive_title"):
            if inside or cell.cell_type != "markdown":
                raise ValueError(f"심화 설명을 여는 위치 오류: {cell.id}")
            inside = True
        if inside and (SECTION.search(cell.source) or "reading_stop" in meta):
            raise ValueError(f"절이나 핵심 읽기 경로가 심화 설명 안에 있습니다: {cell.id}")
        if meta.get("dive_end"):
            if not inside or cell.cell_type != "markdown":
                raise ValueError(f"심화 설명을 닫는 위치 오류: {cell.id}")
            inside = False
        if "reading_stop" in meta:
            stops.append(meta.reading_stop)
    if inside:
        raise ValueError("닫지 않은 심화 설명이 있습니다")
    if stops != list(range(1, len(steps) + 1)):
        raise ValueError("핵심 읽기 안내와 본문의 순서가 다릅니다")
    return steps


def is_figure(output):
    return bool({"image/svg+xml", "image/png"} & set(output.get("data", {})))


def figure_numbers(notebook):
    """그림이 있는 코드 셀에 본문 순서대로 번호를 붙인다. {셀 id: 번호}"""
    cells = (cell for cell in notebook.cells if cell.cell_type == "code")
    figures = [cell for cell in cells if any(is_figure(output) for output in cell.get("outputs", []))]
    return {cell["id"]: number for number, cell in enumerate(figures, start=1)}


def check_outputs(notebook):
    """페이지에 그대로 드러나는 문제를 찾는다: 경고 출력, 설명이 빠진 그림, 한 셀의 여러 그림."""
    problems = []
    for index, cell in enumerate(notebook.cells):
        if cell.cell_type != "code":
            continue
        outputs = cell.get("outputs", [])
        if any(output.get("output_type") == "stream" and output.get("name") == "stderr" for output in outputs):
            problems.append(f"셀 {index}: 경고나 오류 메시지가 출력됐습니다.")
        figures = sum(is_figure(output) for output in outputs)
        if figures > 1:
            problems.append(f"셀 {index}: 그림이 {figures}개입니다. 그림 하나에 셀 하나를 씁니다.")
        if figures and not (cell.metadata.get("figure_alt") and cell.metadata.get("figure_caption")):
            problems.append(f"셀 {index}: 그림의 대체 텍스트(figure_alt)나 캡션(figure_caption)이 없습니다.")
    if problems:
        raise ValueError("노트북 출력을 페이지로 옮길 수 없습니다.\n" + "\n".join(problems))


def strip_svg(notebook):
    """저장하는 노트북에는 PNG만 남긴다. GitHub의 노트북 화면이 그리는 형식이고 파일도 가벼워진다."""
    for cell in notebook.cells:
        for output in cell.get("outputs", []):
            output.get("data", {}).pop("image/svg+xml", None)


# ── HTML 조각 ────────────────────────────────────────────────────────────────

# SVG 안에서 그림 전체의 가로축과 각 막대의 높이에 맞춰 색을 입힌다.
CHART_INK = """
<defs>
  <linearGradient id="column-ink" x1="0" y1="0" x2="0" y2="1">
    <stop stop-color="#159fea"/><stop offset=".6" stop-color="#1469e5"/><stop offset="1" stop-color="#2055d1"/>
  </linearGradient>
  <linearGradient id="coral-ink" x1="0" y1="0" x2="0" y2="1">
    <stop stop-color="#ff8062"/><stop offset=".6" stop-color="#f45063"/><stop offset="1" stop-color="#d92c53"/>
  </linearGradient>
  <linearGradient id="line-ink" gradientUnits="userSpaceOnUse" x2="100%">
    <stop stop-color="#008a98"/><stop offset=".5" stop-color="#007d73"/><stop offset="1" stop-color="#008557"/>
  </linearGradient>
  <style>
    g[id^="patch_"] > path[style="fill: #0066cc"] { fill:url(#column-ink) !important }
    g[id^="patch_"] > path[style="fill: #ce364f"] { fill:url(#coral-ink) !important }
    g[id^="line2d_"] > path[style*="stroke: #007d73;"] { stroke:url(#line-ink) !important }
  </style>
</defs>
"""


def svg_data_uri(svg):
    """Matplotlib SVG를 <img src>에 넣을 data URI로 바꾼다.

    base64보다 짧고 gzip으로 훨씬 잘 줄어든다. 글자는 이미 도형(path)이라 글꼴이 없어도 같게 보인다.
    """
    svg = re.sub(r"<\?xml.*?\?>|<!DOCTYPE.*?>|<metadata>.*?</metadata>|<!--.*?-->", "", svg, flags=re.S)
    # 막대와 생존곡선을 표지와 탐색기의 색에 맞추되 글자, 눈금, 신뢰구간은 그대로 둔다.
    if 'figure_1' in svg and any(color in svg for color in ('#0066cc', '#ce364f', '#007d73')):
        svg = svg.replace('</svg>', CHART_INK + '</svg>')
    svg = re.sub(r">\s+<", "><", re.sub(r"\s+", " ", svg)).strip()
    if "'" not in svg:
        svg = svg.replace('"', "'")                     # 큰따옴표는 %22로 늘어나므로 작은따옴표로 바꾼다
    return "data:image/svg+xml," + quote(svg, safe=" =:;,/'()!*~-._+")


def check_links(html):
    """페이지 안에서 `#id`로 가는 링크가 모두 실제 요소를 가리키는지 확인한다."""
    # 스타일 안의 a[href="#s7"] 같은 선택자는 링크가 아니다.
    page = BeautifulSoup(html, "html.parser")
    targets = {node["id"] for node in page.find_all(id=True)}
    links = {node["href"][1:] for node in page.find_all(href=re.compile(r"^#."))}
    broken = sorted(links - targets)
    if broken:
        raise ValueError("가리키는 곳이 없는 페이지 내부 링크: " + ", ".join("#" + name for name in broken))


def json_for_html(value):
    """<script type="application/json"> 안에 그대로 넣을 수 있는 JSON 문자열."""
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def render_html(notebook, processed_csv=ROOT / "data/processed/survival_table.csv"):
    check_outputs(notebook)
    exporter = HTMLExporter(
        template_name="lab",
        template_file="tutorial.html.j2",
        extra_template_paths=[str(TEMPLATES)],
        exclude_input_prompt=True,
        exclude_output_prompt=True,
    )
    markdown = MarkdownWithMath(renderer=TutorialRenderer(escape=False, exclude_anchor_links=True))
    exporter.register_filter("markdown2html", lambda source: polish(markdown.render(source)))
    exporter.register_filter("svg_data_uri", svg_data_uri)
    exporter.register_filter("format_tables", format_tables)
    exporter.register_filter("metric_rings", metric_rings)
    explorer = km_explorer(processed_csv)
    finder = finder_data(processed_csv)
    description = (
        f"아이돌 {finder['teams']}팀의 기록에서 첫 활동을 마친 팀 수는 데뷔 2년 뒤, 비율은 7년 뒤에 가장 높았습니다. "
        "위키백과 API 수집부터 판다스 정제, 카이제곱 검정, 로지스틱 회귀까지 파이썬으로 따라가 봅니다."
    )
    resources = {
        "description": description,
        "site_url": SITE_URL,
        "repository_url": REPOSITORY_URL,
        "page_css": "\n".join((TEMPLATES / name).read_text(encoding="utf-8")
                              for name in ("page.css", "risk_chart.css", "widgets.css")),
        "page_js": "\n".join((TEMPLATES / name).read_text(encoding="utf-8")
                             for name in ("page.js", "risk_chart.js")),
        "reading_guide": reading_guide(notebook),
        "code_css": HtmlFormatter(style="xcode").get_style_defs(".highlight"),
        "toc": table_of_contents(notebook),
        "figure_numbers": figure_numbers(notebook),
        "risk_series": risk_series(processed_csv),
        "km": explorer,
        "km_json": json_for_html(explorer),
        "finder": finder,
        "finder_json": json_for_html(finder),
    }
    html, _ = exporter.from_notebook_node(notebook, resources=resources)
    check_links(html)
    return html


def publish_outputs(stage, targets):
    """결과물을 교체한다. 복구하지 못한 원본은 임시 작업 폴더 밖에 남긴다."""
    for target in targets:
        if not (stage / target.name).is_file():
            raise FileNotFoundError(f"분석 결과 파일을 찾을 수 없습니다: {target.name}")
        target.parent.mkdir(parents=True, exist_ok=True)

    backups = Path(mkdtemp(prefix=".tutorial-backup-", dir=stage.parent))
    originals = {}
    replaced = []
    failures = []
    try:
        # 원본을 모두 복사한 뒤에만 교체를 시작한다.
        for target in targets:
            if target.exists() or target.is_symlink():
                originals[target] = backups / target.name
                shutil.copy2(target, originals[target], follow_symlinks=False)
        for target in targets:
            (stage / target.name).replace(target)
            replaced.append(target)
    except BaseException as error:
        for target in reversed(replaced):
            try:
                if target in originals:
                    originals[target].replace(target)
                else:
                    target.unlink(missing_ok=True)
            except BaseException as restore_error:
                # 복구 중 다시 중단돼도 원본을 지우지 않고 나머지 파일의 복구를 시도한다.
                failures.append(f"{target}: {restore_error!r}")
        if failures:
            raise RuntimeError(f"결과물 복구 실패. 백업 위치: {backups}\n" + "\n".join(failures)) from error
        raise
    finally:
        if not failures:
            shutil.rmtree(backups)


def main():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    for cell in notebook.cells:
        cell.metadata.pop("execution", None)  # 이전 커널이 기록한 실행 시각을 제거한다.
    # 같은 파일시스템에 준비한 뒤 교체해 실행·변환 오류가 기존 결과물을 덮지 않게 한다.
    with TemporaryDirectory(dir=ROOT) as directory:
        stage = Path(directory)
        print("저장된 원자료로 노트북을 실행합니다.", flush=True)
        executor = NotebookClient(
            notebook, timeout=600, kernel_name="python3", record_timing=False, coalesce_streams=True
        )
        executor.execute(
            cwd=str(NOTEBOOK.parent),
            env={**os.environ, "KPOP_PROCESSED_DIR": str(stage)},
        )
        nbformat.validate(notebook)
        # 페이지에는 SVG 그림을 쓰고, 저장하는 노트북에는 PNG만 남긴다.
        (stage / "index.html").write_text(render_html(notebook, stage / "survival_table.csv"), encoding="utf-8")
        strip_svg(notebook)
        nbformat.write(notebook, stage / NOTEBOOK.name)
        targets = [ROOT / "data/processed/survival_table.csv", NOTEBOOK, ROOT / "docs/index.html"]
        publish_outputs(stage, targets)
        for target in targets:
            print(target.relative_to(ROOT))


if __name__ == "__main__":
    main()
