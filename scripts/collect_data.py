"""
한국 아이돌 그룹의 데뷔·해체·소속사·멤버 정보를 Wikipedia에서 수집한다.
HTML 스크레이핑이 아니라 공식 MediaWiki API를 쓴다.

처리 순서
  1. "List of South Korean idol groups (XXXXs)" 목록 문서 네 개를 읽어
     연도별 섹션에서 (데뷔 연도, 문서 제목) 쌍을 뽑는다.
  2. 그룹 문서마다 위키텍스트와 분류(category)를 받아 온다. 요청 한 번에
     문서 10개씩 묶어서 받는다. 원본 응답은 data/raw/pages/에 캐시하므로
     보관한 캐시를 --offline으로 읽어 같은 응답을 다시 해석할 수 있다.
  3. 정보 상자(years_active, label, members, genre, origin, spinoff_of)와
     분류(보이그룹 / 걸그룹 / 해체 연도), 소개 문단(한글 이름, 첫 문장)을 해석한다.
  4. data/raw/groups_raw.csv에 목록 제목당 한 행을 쓴다. 서로 다른 제목이 같은
     문서로 연결될 수 있어 생존 표에서는 pageid 중복을 처리한다.
     정제와 변수 생성은 독자가 모든 결정을 볼 수 있도록 노트북에서 한다.

사용법
  python scripts/collect_data.py            # 캐시를 사용하고 필요한 문서만 받는다
  python scripts/collect_data.py --limit 20 # groups_sample.csv에 표본만 저장
  python scripts/collect_data.py --offline  # 로컬에 보관한 캐시만 재해석
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
import time
from pathlib import Path
from tempfile import NamedTemporaryFile

import mwparserfromhell
import pandas as pd
import requests

API = "https://en.wikipedia.org/w/api.php"
# Wikimedia는 API 클라이언트가 자신을 밝히기를 요청한다.
HEADERS = {"User-Agent": "kpop-survival-tutorial/0.3 (https://github.com/GyeungUk/GyeungUk.github.io)"}
LIST_PAGES = [
    "List_of_South_Korean_idol_groups_(1990s)",
    "List_of_South_Korean_idol_groups_(2000s)",
    "List_of_South_Korean_idol_groups_(2010s)",
    "List_of_South_Korean_idol_groups_(2020s)",
]
INFOBOX_FIELDS = [
    "name", "origin", "genre", "years_active", "label",
    "current_members", "past_members", "associated_acts", "spinoff_of",
]
# 소개 문단에서 한글 표기를 담는 틀. 값은 hangul= 또는 첫 번째 위치 인자에 들어 있다.
KOREAN_NAME_TEMPLATES = {"korean", "korean/auto", "ko-hhrm"}
NAME_TEMPLATES = KOREAN_NAME_TEMPLATES | {"lang-ko", "lang", "langx", "native name", "nihongo", "cjkv"}
HANGUL = r"[가-힣]"

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PAGE_CACHE = RAW_DIR / "pages"

session = requests.Session()
session.headers.update(HEADERS)


# --------------------------------------------------------------------------
# 1. API 호출 함수
# --------------------------------------------------------------------------
def write_atomic(path: Path, text: str) -> None:
    """같은 파일시스템의 임시 파일을 교체해 중단 시 기존 캐시·CSV를 보존한다."""
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        temp_path = Path(tmp.name)
        try:
            tmp.write(text)
            tmp.close()
            try:
                shutil.copymode(path, temp_path)
            except FileNotFoundError:
                pass  # 새 캐시 파일은 임시 파일의 기본 권한으로 생성한다.
            temp_path.replace(path)
        finally:
            temp_path.unlink(missing_ok=True)


def api_request(params: dict) -> dict:
    for attempt in range(4):
        try:
            response = session.get(API, params=params, timeout=60)
            response.raise_for_status()
            data = response.json()
            if "error" not in data:
                return data
            error = data["error"]
            if error.get("code") not in {"maxlag", "ratelimited", "readonly"}:
                raise RuntimeError(f"Wikipedia API 오류: {error}")
            problem = str(error)
        except (requests.RequestException, ValueError) as exc:
            if isinstance(exc, requests.HTTPError):
                status = exc.response.status_code
                if 400 <= status < 500 and status != 429:
                    raise
            problem = str(exc)
        if attempt == 3:
            raise RuntimeError(f"Wikipedia 요청 실패: {problem}")
        print(f"  요청 실패, 재시도합니다: {problem}", file=sys.stderr)
        time.sleep(5 * (attempt + 1))


def api_parse(page: str, **extra) -> dict:
    return api_request({"action": "parse", "page": page, "format": "json",
                        "redirects": 1, **extra})["parse"]


def _cache_path(title: str) -> Path:
    return PAGE_CACHE / (re.sub(r"[^\w.-]+", "_", title) + ".json")


def api_query_batch(titles: list[str]) -> dict[str, dict]:
    """
    action=query로 문서 10개 안팎의 위키텍스트와 분류를 요청 한 번에 받는다.
    문서마다 parse를 한 번씩 부르면 수십 개 만에 차단(HTTP 429)됐다.
    묶어서 받으면 약 600번의 요청이 약 60번으로 줄어든다.

    {요청한 제목: data}를 돌려준다. data는 action=parse의 응답 모양
    ({"title", "pageid", "wikitext": {"*": ...}, "categories": [{"*": ...}]})을
    흉내 내므로, 아래의 해석 코드는 어느 엔드포인트를 썼는지 신경 쓰지 않아도 된다.
    """
    params = {
        "action": "query", "format": "json", "redirects": 1,
        "titles": "|".join(titles),
        "prop": "revisions|categories",
        "rvprop": "content", "rvslots": "main",
        "cllimit": "max",
    }
    pages: dict[int, dict] = {}
    rename: dict[str, str] = {}        # 요청한 제목 -> 정규화·넘겨주기된 제목
    cont: dict = {}
    while True:
        data = api_request({**params, **cont})
        q = data["query"]
        for item in q.get("normalized", []) + q.get("redirects", []):
            rename[item["from"]] = item["to"]
        for pid, p in q.get("pages", {}).items():
            slot = pages.setdefault(int(pid), {"title": p["title"], "pageid": int(pid),
                                               "wikitext": None, "categories": []})
            if "revisions" in p and slot["wikitext"] is None:
                slot["wikitext"] = {"*": p["revisions"][0]["slots"]["main"]["*"]}
            slot["categories"] += [{"*": c["title"].split(":", 1)[1]} for c in p.get("categories", [])]
            if "missing" in p:
                slot["error"] = "missing"
        if "continue" in data:            # 분류가 더 남아 있으면 이어서 받는다
            cont = data["continue"]
            continue
        break

    by_title = {p["title"]: p for p in pages.values()}
    out = {}
    for t in titles:
        resolved = t
        visited = set()
        while resolved in rename and resolved not in visited:
            visited.add(resolved)
            resolved = rename[resolved]
        page = by_title.get(resolved)
        if page is None or (not page.get("error") and page["wikitext"] is None):
            raise RuntimeError(f"Wikipedia가 요청한 문서 내용을 돌려주지 않았습니다: {t}")
        out[t] = {"error": "missing"} if page.get("error") else page
    return out


def fetch_page_cached(title: str) -> dict:
    return json.loads(_cache_path(title).read_text(encoding="utf-8"))


def fetch_all_cached(titles: list[str], batch_size: int = 10, *, offline: bool = False) -> None:
    """전체 응답을 받은 문서만 캐시에 저장한다. 온라인에서는 이전 일시 오류를 재시도한다."""
    PAGE_CACHE.mkdir(parents=True, exist_ok=True)
    todo = []
    for title in titles:
        try:
            cached = fetch_page_cached(title)
            if not isinstance(cached, dict):
                todo.append(title)
                continue
            if cached.get("error") == "missing" or (offline and cached.get("error")):
                continue
            wiki = cached.get("wikitext")
            if isinstance(wiki, dict) and isinstance(wiki.get("*"), str):
                continue
        except (FileNotFoundError, ValueError):
            pass
        todo.append(title)
    if offline and todo:
        raise RuntimeError(f"오프라인 캐시 누락·손상 {len(todo)}개 (첫 문서: {todo[0]})")
    print(f"캐시 {len(titles) - len(todo)}개, 새로 받을 문서 {len(todo)}개")
    for i in range(0, len(todo), batch_size):
        batch = todo[i:i + batch_size]
        for title, data in api_query_batch(batch).items():
            write_atomic(_cache_path(title), json.dumps(data, ensure_ascii=False))
        print(f"  받음 {min(i + batch_size, len(todo))}/{len(todo)}")
        time.sleep(1.0)


# --------------------------------------------------------------------------
# 2. 목록 문서 -> (데뷔 연도, 제목)
# --------------------------------------------------------------------------
def parse_list_page(wikitext: str) -> list[tuple[int, str]]:
    """
    목록 문서는 이렇게 생겼다.

        == 2010 ==
        * [[Girl's Day]]
        * [[Infinite (group)|Infinite]]

    텍스트를 한 줄씩 읽으면서 현재 연도 제목을 기억해 두고,
    문서 제목([[...]] 안에서 '|' 앞부분)을 모은다.
    """
    rows, year = [], None
    for line in wikitext.splitlines():
        heading = re.fullmatch(r"==\s*([^=]+?)\s*==", line.strip())
        if heading:
            label = heading.group(1)
            year = int(label) if re.fullmatch(r"\d{4}", label) else None
            continue
        m_link = re.match(r"^\*\s*\[\[([^\]|]+)(?:\|[^\]]*)?\]\]", line)
        if m_link and year:
            title = m_link.group(1).strip()
            if title.startswith("List of"):   # 다른 연대 목록 문서로 가는 "see also" 링크는 건너뛴다
                continue
            rows.append((year, title))
    return rows


def collect_group_list(*, offline: bool = False) -> pd.DataFrame:
    rows = []
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for page in LIST_PAGES:
        print(f"목록 문서: {page}")
        cache = RAW_DIR / f"{page}.wikitext"
        if cache.exists():
            text = cache.read_text(encoding="utf-8")
        elif offline:
            raise RuntimeError(f"오프라인 목록 캐시 누락: {cache.name}")
        else:
            data = api_parse(page, prop="wikitext")
            text = data["wikitext"]["*"]
            write_atomic(cache, text)
            time.sleep(1.0)
        found = parse_list_page(text)
        if not found:
            raise ValueError(f"연도별 그룹 목록을 읽지 못했습니다: {page}")
        print(f"  그룹 {len(found)}개")
        rows += [(page, y, t) for y, t in found]
    df = pd.DataFrame(rows, columns=["list_page", "debut_year", "title"])
    # 같은 그룹이 두 번 나올 수 있다(재데뷔 등). 가장 이른 연도만 남긴다.
    df = df.sort_values("debut_year", kind="stable").drop_duplicates("title", keep="first")
    return df.reset_index(drop=True)


# --------------------------------------------------------------------------
# 3. 정보 상자와 분류 해석
# --------------------------------------------------------------------------
def lead_section(wikitext: str) -> str:
    """첫 절 제목 앞의 소개 부분만 남기고 주석과 각주를 지운다."""
    lead = re.split(r"^==[^=]", wikitext, maxsplit=1, flags=re.M)[0]
    return re.sub(r"<!--.*?-->|<ref\b[^>]*?/>|<ref\b[^>]*>.*?</ref\s*>", "",
                  lead, flags=re.I | re.S)


def template_name(template) -> str:
    return str(template.name).strip().replace("_", " ").lower()


def musical_infobox(wikitext: str) -> dict[str, str] | None:
    """소개 문단 음악가 정보 상자의 직접 매개변수만 읽는다."""
    for template in mwparserfromhell.parse(lead_section(wikitext)).ifilter_templates():
        if template_name(template) == "infobox musical artist":
            return {str(p.name).strip().lower().replace(" ", "_"): str(p.value).strip()
                    for p in template.params}
    return None


def hangul_name(wikitext: str) -> str | None:
    """
    소개 문단에 적힌 그룹의 한글 표기. 영어 위키백과는 대개 첫 문장에

        '''Lovelyz''' ({{Korean|hangul=러블리즈}}) is a South Korean girl group ...

    처럼 틀로 적는다. "(Korean: 더로즈)", "(투투)" 같은 평문도 읽는다.
    """
    code = mwparserfromhell.parse(lead_section(wikitext))
    # 멤버 명단(UN)이나 별명 각주(JBJ)의 표기를 그룹 이름으로 쓰지 않는다.
    # 이름 전용 정보 상자는 본문에 표기가 없을 때만 쓴다.
    fallback = []
    for node in code.filter_templates(recursive=False):
        name = template_name(node)
        if name in {"infobox korean name", "infobox chinese"}:
            fallback.extend(str(node.get(key).value) for key in ("hangul", "hangeul") if node.has(key))
        if name not in NAME_TEMPLATES:
            code.remove(node)
    lead = re.split(r"\n\s*\n", str(code).strip(), maxsplit=1)[0]
    candidates = []
    plain = re.match(rf"'''[^\n(]+?'''\s*\(({HANGUL}[^);,{{\n]*)[);]", lead)
    if plain:
        candidates.append(plain.group(1))
    for template in mwparserfromhell.parse(lead).ifilter_templates():
        name = template_name(template)
        positional = [str(p.value) for p in template.params if not p.showkey]
        if name in KOREAN_NAME_TEMPLATES:
            keyed = [str(template.get(key).value) for key in ("hangul", "hangeul") if template.has(key)]
            candidates += keyed or positional[:1]
        elif name == "lang-ko":
            candidates += positional[:1]
        elif name == "cjkv" and template.has("k"):
            candidates.append(str(template.get("k").value))
        elif name in {"lang", "langx", "native name"} and len(positional) > 1 \
                and positional[0].strip().lower().startswith("ko"):
            candidates.append(positional[1])
    plain = re.search(rf"(?:Korean|Hangul)(?:\]\])?\s*:\s*'*({HANGUL}[^)\];,<{{]*)", lead)
    if plain:
        candidates.append(plain.group(1))
    for value in candidates + fallback:
        value = re.sub(r"\{\{.*", "", value, flags=re.S)       # 값 뒤에 붙은 각주 틀
        value = re.sub(r"[\^_']", "", value)                    # Korean/auto의 대문자·음절 표시
        value = re.sub(r"\s+", " ", value).strip()
        if re.search(HANGUL, value):
            return value
    return None


def lead_sentence(wikitext: str, limit: int = 300) -> str | None:
    """
    소개 문단의 첫 문장을 일반 텍스트로 돌려준다. 문서가 자기 자신을
    "the first sub-unit of ...", "formed through the reality show ..."처럼
    소개하는지 노트북에서 확인하는 데 쓴다.
    """
    code = mwparserfromhell.parse(lead_section(wikitext))
    for node in code.filter_templates(recursive=False):          # 정보 상자, 발음 표기 틀
        code.remove(node)
    for link in code.filter_wikilinks(recursive=False):          # 사진과 분류 링크
        if re.match(r"\s*(?:file|image|category)\s*:", str(link.title), flags=re.I):
            code.remove(link)
    text = re.sub(r"\s+", " ", code.strip_code(normalize=True, collapse=True)).strip()
    # 한글 표기 틀을 지운 자리에 남은 "(; stylized as ...)"와 빈 괄호 "()"를 정리한다.
    text = re.sub(r"\(\s*[;,]?\s*", "(", text)
    text = re.sub(r"\s*[;,]\s*\)", ")", text)
    text = re.sub(r"\s*\(\s*\)", "", text)
    # 마침표 뒤에 대문자가 오는 첫 지점에서 자른다. "K.R.Y. is"나 "No.Mercy"는 문장 끝이 아니다.
    end = re.search(r"(?<=[a-z0-9)\]\"”'’])\.(?=\s+[A-Z\"“]|\s*$)", text)
    sentence = text[:end.end()] if end else text
    return sentence[:limit] or None


def link_targets(text: str | None) -> str | None:
    """[[대상|표시]]에서 대상만 모아 " | "로 잇는다. 링크가 없으면 정리한 글자를 그대로 쓴다."""
    if not text:
        return None
    targets = [target.strip() for target in re.findall(r"\[\[([^\]|#]+)", text)]
    return " | ".join(targets) if targets else clean_wikilinks(text)


def clean_wikilinks(text: str | None) -> str | None:
    """[[대상|표시]] -> 표시 ; [[대상]] -> 대상 ; 틀은 걷어 낸다."""
    if text is None:
        return None
    text = re.sub(r"<br\s*/?>", "\n*", text, flags=re.I)   # <br>로 나눈 목록 -> 글머리표 목록
    text = re.sub(r"\{\{efn(?:-ua)?\|[^{}]*\}\}", "", text, flags=re.I)
    text = re.sub(r"\{\{(?:interlanguage link|illm?)\|([^|}]+)[^}]*\}\}", r"\1", text, flags=re.I)
    text = re.sub(r"\{\{(?:nowrap|no wrap|cn span)\|([^{}]*)\}\}", r"\1", text, flags=re.I)
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\{\{(?:hlist|flat ?list|flt|ubl|ublist|unbulleted list|plainlist)\s*\|", "", text, flags=re.I)
    text = re.sub(r"\{\{start date\|(\d{4})[^}]*\}\}", r"\1", text, flags=re.I)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)          # 남아 있는 틀은 모두 지운다
    text = text.replace("}}", "").replace("'''", "").replace("''", "")
    text = re.sub(r"\s*\n\s*\*?\s*", " | ", text)       # 글머리표 목록 -> " | "
    parts = [part.strip().lstrip("*").strip() for part in text.split("|")]
    return " | ".join(re.sub(r"\s+", " ", part) for part in parts
                      if part and not re.match(r"^(class|style)\s*=", part, re.I)) or None


def count_members(text: str | None) -> int | None:
    """멤버 목록의 항목(글머리표 또는 '|'로 구분된 항목) 수를 센다."""
    if not text or re.search(r"\bsee\s+|\[\[#", text, flags=re.I):
        return None
    text = re.sub(r"\]\]\s*,\s*\[\[", "]] | [[", text)
    cleaned = clean_wikilinks(text)
    return len(cleaned.split("|")) if cleaned else None


def parse_activity_spans(text: object) -> list[tuple[int, int | None]]:
    """정보 상자의 연속 활동 구간. 단독 연도는 그 해로 닫고 present/current는 열어 둔다."""
    if not isinstance(text, str) or not text.strip():
        return []
    text = html.unescape(text)
    text = re.sub(r"\{\{(?:start|end)[ _]date\|(?:[a-z]+=[^|}]*\|)*(\d{4})[^}]*\}\}",
                  r"\1", text, flags=re.I)
    text = re.sub(r"\{\{efn\|[^{}]*\}\}|\([^()]*\)", "", text, flags=re.I)
    text = re.sub(r"\{\{(?:n|en)dash\}\}", "–", text, flags=re.I)
    text = re.sub(r"\{\{(?:hlist|flat ?list|ubl|plainlist|unbulleted list)\s*\|", "", text, flags=re.I)
    text = re.sub(r"<br\s*/?>", "|", text, flags=re.I).replace("}}", "")
    spans = []
    for entry in re.split(r"[|,;•\n*]", text):
        entry = entry.strip()
        if not entry:
            continue
        match = re.fullmatch(r"(\d{4})(?:\s*(?:--?|[–—−])\s*(\d{4}|\d{2}|present|current))?",
                             entry, flags=re.I)
        if not match:
            return []  # 일부만 읽으면 두 번째 활동 구간을 첫 구간으로 잘못 고를 수 있다.
        start = int(match[1])
        end_text = match[2]
        if end_text is None:
            end = start
        elif end_text.isdigit():
            end = int(end_text)
            if len(end_text) == 2:
                end += start // 100 * 100
                if end < start:
                    end += 100
            if end < start:
                return []
        else:
            end = None
        spans.append((start, end))
    return sorted(spans, key=lambda span: span[0])


def parse_years_active(text: str | None) -> dict:
    spans = parse_activity_spans(text)
    active = any(end is None for _, end in spans)
    last_year = max((end for _, end in spans if end is not None), default=None)
    return {
        "first_year": spans[0][0] if spans else None,
        "last_year": None if active else last_year,
        "is_active": active if spans else None,
        "n_spans": len(spans),
    }


def parse_categories(cats: list[dict]) -> dict:
    names = [c["*"].replace("_", " ") for c in cats]
    joined = " ; ".join(names)
    gender = None
    if re.search(r"girl groups?", joined, re.I):
        gender = "girl"
    if re.search(r"boy bands?", joined, re.I):
        gender = "boy" if gender is None else "mixed"
    if re.search(r"co-?ed", joined, re.I):
        gender = "mixed"
    m_dis = re.search(r"disestablished in (\d{4})", joined)
    m_est = re.search(r"\bestablished in (\d{4})", joined)
    return {
        "cat_gender": gender,
        "cat_established": int(m_est.group(1)) if m_est else None,
        "cat_disestablished": int(m_dis.group(1)) if m_dis else None,
        "n_categories": len(names),
        "categories": joined,
    }


def parse_group_page(title: str, data: dict) -> dict:
    row = {"title": title}
    if "error" in data:
        # 내용이 없는 오류도 CSV를 다시 읽었을 때 성공 행과 구분한다.
        row["fetch_error"] = str(data["error"]).strip() or "unknown error"
        return row
    wikitext = data["wikitext"]["*"]
    row["resolved_title"] = data.get("title", title)
    row["pageid"] = data.get("pageid")
    row["lead_chars"] = len(wikitext)
    fields = musical_infobox(wikitext)
    row["has_infobox"] = fields is not None
    for field in INFOBOX_FIELDS:
        row[f"raw_{field}"] = (fields or {}).get(field) or None
    row["genre"] = clean_wikilinks(row["raw_genre"])
    row["label"] = clean_wikilinks(row["raw_label"])
    row["origin"] = clean_wikilinks(row["raw_origin"])
    row["spinoff_of"] = link_targets(row["raw_spinoff_of"])
    row["hangul_name"] = hangul_name(wikitext)
    row["lead_sentence"] = lead_sentence(wikitext)
    row["n_current_members"] = count_members(row["raw_current_members"])
    row["n_past_members"] = count_members(row["raw_past_members"])
    row.update(parse_years_active(row["raw_years_active"]))
    row.update(parse_categories(data.get("categories", [])))
    return row


# --------------------------------------------------------------------------
# 4. 실행
# --------------------------------------------------------------------------
def main(limit: int | None, *, offline: bool = False, output_dir: Path | None = None) -> None:
    if limit is not None and limit < 1:
        raise ValueError("--limit는 양수여야 합니다.")
    output_dir = RAW_DIR if output_dir is None else Path(output_dir)
    groups = collect_group_list(offline=offline)
    print(f"\n목록 문서 {len(LIST_PAGES)}개에서 중복 없는 제목 {len(groups)}개")
    if limit is not None:
        groups = groups.head(limit)

    fetch_all_cached(groups["title"].tolist(), offline=offline)

    rows = []
    for _, g in groups.iterrows():
        row = parse_group_page(g["title"], fetch_page_cached(g["title"]))
        row["list_page"] = g["list_page"]
        row["debut_year"] = g["debut_year"]
        rows.append(row)

    df = pd.DataFrame(rows)
    front = ["title", "debut_year", "first_year", "last_year", "is_active", "n_spans",
             "cat_gender", "label", "n_current_members", "n_past_members", "genre", "origin"]
    if "pageid" not in df:
        raise RuntimeError("읽을 수 있는 그룹 문서가 없습니다.")
    # 전부 성공한 실행에도 정제 단계가 읽을 오류 열을 남긴다.
    tail = ["list_page", "fetch_error"]
    middle = [c for c in df.columns if c not in front and c not in tail]
    df = df.reindex(columns=front + middle + tail)
    output_dir.mkdir(parents=True, exist_ok=True)
    out = output_dir / ("groups_raw.csv" if limit is None else "groups_sample.csv")
    write_atomic(out, df.to_csv(index=False))
    if limit is None:
        write_atomic(output_dir / "group_list.csv", groups.to_csv(index=False))

    print(f"\n저장: {out}  ({len(df)}행)")
    print("항목별 채워진 비율:")
    print(f"  {'has_infobox':20} {df['has_infobox'].eq(True).mean():6.1%}")
    for c in ["raw_years_active", "label", "cat_gender", "n_current_members"]:
        print(f"  {c:20} {df[c].notna().mean():6.1%}")
    print(f"  {'is_active == True':20} {df['is_active'].eq(True).mean():6.1%}")
    print(f"  {'fetch_error':20} 문서 {df['fetch_error'].notna().sum()}개")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="처음 N개 그룹만 받는다")
    ap.add_argument("--offline", action="store_true", help="네트워크 없이 보관 중인 원본 응답만 읽는다")
    ap.add_argument("--output-dir", type=Path, help="CSV 저장 경로 (기본: data/raw)")
    args = ap.parse_args()
    if args.limit is not None and args.limit < 1:
        ap.error("--limit는 양수여야 합니다.")
    main(args.limit, offline=args.offline, output_dir=args.output_dir)
