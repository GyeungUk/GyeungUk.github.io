"""
한국 아이돌 그룹의 데뷔·해체·소속사·멤버 정보를 Wikipedia에서 수집한다.
HTML 스크레이핑이 아니라 공식 MediaWiki API를 쓴다.

처리 순서
  1. "List of South Korean idol groups (XXXXs)" 목록 문서 네 개를 읽어
     연도별 섹션에서 (데뷔 연도, 문서 제목) 쌍을 뽑는다.
  2. 그룹 문서마다 위키텍스트와 분류(category)를 받아 온다. 요청 한 번에
     문서 10개씩 묶어서 받는다. 원본 응답은 data/raw/pages/에 캐시하므로
     다시 실행해도 요청이 나가지 않고, 같은 데이터셋을 재현할 수 있다.
  3. 정보 상자(years_active, label, members, genre, origin)와
     분류(보이그룹 / 걸그룹 / 해체 연도)를 해석한다.
  4. data/raw/groups_raw.csv를 쓴다. 그룹 하나가 한 줄이고 정제하지 않은 상태다.
     정제와 변수 생성은 독자가 모든 결정을 볼 수 있도록 노트북에서 한다.

사용법
  python scripts/collect_data.py            # 전체 실행 (처음에는 2분쯤 걸린다)
  python scripts/collect_data.py --limit 20 # 빠른 동작 확인
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests

API = "https://en.wikipedia.org/w/api.php"
# Wikimedia는 API 클라이언트가 자신을 밝히기를 요청한다.
HEADERS = {"User-Agent": "kpop-survival-tutorial/0.1 (student project; contact via GitHub)"}
LIST_PAGES = [
    "List_of_South_Korean_idol_groups_(1990s)",
    "List_of_South_Korean_idol_groups_(2000s)",
    "List_of_South_Korean_idol_groups_(2010s)",
    "List_of_South_Korean_idol_groups_(2020s)",
]
INFOBOX_FIELDS = [
    "name", "origin", "genre", "years_active", "label",
    "current_members", "past_members", "associated_acts",
]

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PAGE_CACHE = RAW_DIR / "pages"

session = requests.Session()
session.headers.update(HEADERS)


# --------------------------------------------------------------------------
# 1. API 호출 함수
# --------------------------------------------------------------------------
def api_parse(page: str, **extra) -> dict:
    """문서 하나에 action=parse를 호출하고 'parse' 객체를 돌려준다."""
    params = {"action": "parse", "page": page, "format": "json",
              "redirects": 1, **extra}
    for attempt in range(4):
        try:
            r = session.get(API, params=params, timeout=30)
            r.raise_for_status()
            data = r.json()
            if "error" in data:
                return {"error": data["error"]}
            return data["parse"]
        except (requests.RequestException, ValueError) as e:
            wait = 5 * (attempt + 1)  # 429 응답에는 1초 재시도가 아니라 충분한 대기가 필요하다
            print(f"  ! {page}: {e} — {wait}초 뒤 다시 시도", file=sys.stderr)
            time.sleep(wait)
    return {"error": "gave up"}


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
    for attempt in range(5):
        try:
            r = session.get(API, params={**params, **cont}, timeout=60)
            r.raise_for_status()
            data = r.json()
        except (requests.RequestException, ValueError) as e:
            wait = 10 * (attempt + 1)
            print(f"  ! 묶음 요청: {e} — {wait}초 뒤 다시 시도", file=sys.stderr)
            time.sleep(wait)
            continue
        q = data.get("query", {})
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
    else:
        return {t: {"error": "gave up"} for t in titles}

    by_title = {p["title"]: p for p in pages.values()}
    out = {}
    for t in titles:
        resolved = rename.get(rename.get(t, t), rename.get(t, t))
        page = by_title.get(resolved)
        if page is None or page["wikitext"] is None:
            out[t] = {"error": "not returned"}
        else:
            out[t] = page
    return out


def fetch_all_cached(titles: list[str], batch_size: int = 10) -> None:
    """아직 받지 않은 제목을 모두 받아 디스크 캐시에 저장한다."""
    PAGE_CACHE.mkdir(parents=True, exist_ok=True)
    todo = [t for t in titles if not _cache_path(t).exists()]
    print(f"캐시됨 {len(titles) - len(todo)}개, 새로 받을 문서 {len(todo)}개 "
          f"(요청 {-(-len(todo) // batch_size)}번)")
    for i in range(0, len(todo), batch_size):
        batch = todo[i:i + batch_size]
        for title, data in api_query_batch(batch).items():
            _cache_path(title).write_text(json.dumps(data, ensure_ascii=False))
        print(f"  받음 {min(i + batch_size, len(todo))}/{len(todo)}")
        time.sleep(1.0)


def fetch_page_cached(title: str) -> dict:
    """문서 하나의 캐시된 응답을 읽는다 (fetch_all_cached를 먼저 호출해야 한다)."""
    path = _cache_path(title)
    if not path.exists():
        return {"error": "not fetched"}
    return json.loads(path.read_text())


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
        m_year = re.match(r"^==\s*(\d{4})\s*==", line)
        if m_year:
            year = int(m_year.group(1))
            continue
        m_link = re.match(r"^\*\s*\[\[([^\]|]+)(?:\|[^\]]*)?\]\]", line)
        if m_link and year:
            title = m_link.group(1).strip()
            if title.startswith("List of"):   # 다른 연대 목록 문서로 가는 "see also" 링크는 건너뛴다
                continue
            rows.append((year, title))
    return rows


def collect_group_list() -> pd.DataFrame:
    rows = []
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for page in LIST_PAGES:
        print(f"목록 문서: {page}")
        cache = RAW_DIR / f"{page}.wikitext"
        if cache.exists():
            text = cache.read_text()
        else:
            data = api_parse(page, prop="wikitext")
            if "error" in data:
                sys.exit(f"목록 문서를 받지 못했습니다 {page}: {data['error']}")
            text = data["wikitext"]["*"]
            cache.write_text(text)
            time.sleep(1.0)
        found = parse_list_page(text)
        print(f"  그룹 {len(found)}개")
        rows += [(page, y, t) for y, t in found]
    df = pd.DataFrame(rows, columns=["list_page", "debut_year", "title"])
    # 같은 그룹이 두 번 나올 수 있다(재데뷔 등). 가장 이른 연도만 남긴다.
    df = df.sort_values("debut_year").drop_duplicates("title", keep="first")
    return df.reset_index(drop=True)


# --------------------------------------------------------------------------
# 3. 정보 상자와 분류 해석
# --------------------------------------------------------------------------
def extract_infobox_field(wikitext: str, field: str) -> str | None:
    """
    정보 상자에서 `| field = ...`의 원본 값을 돌려준다. 값이 여러 줄에 걸칠 수
    있으므로 다음 `| key =`나 닫는 `}}`가 나올 때까지 읽는다.
    """
    pattern = (r"^\|\s*" + re.escape(field) +
               r"\s*=\s*(.*?)(?=^\|\s*[a-z_]+\s*=|^\}\})")
    m = re.search(pattern, wikitext, re.M | re.S)
    if not m:
        return None
    val = m.group(1)
    val = re.sub(r"<!--.*?-->", "", val, flags=re.S)   # HTML 주석
    val = re.sub(r"<ref[^>]*/>", "", val)               # <ref name=x/>
    val = re.sub(r"<ref[^>]*>.*?</ref>", "", val, flags=re.S)
    return val.strip() or None


def clean_wikilinks(text: str | None) -> str | None:
    """[[대상|표시]] -> 표시 ; [[대상]] -> 대상 ; 틀은 걷어 낸다."""
    if text is None:
        return None
    text = re.sub(r"<br\s*/?>", "\n*", text, flags=re.I)   # <br>로 나눈 목록 -> 글머리표 목록
    text = re.sub(r"\{\{efn\|[^{}]*\}\}", "", text, flags=re.I)
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\{\{(?:hlist|flatlist|ubl|unbulleted list|plainlist)\s*\|", "", text, flags=re.I)
    text = re.sub(r"\{\{start date\|(\d{4})[^}]*\}\}", r"\1", text, flags=re.I)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)          # 남아 있는 틀은 모두 지운다
    text = text.replace("}}", "").replace("'''", "").replace("''", "")
    text = re.sub(r"\s*\n\s*\*?\s*", " | ", text)       # 글머리표 목록 -> " | "
    text = re.sub(r"\s*\|\s*", " | ", text).strip(" |")
    return re.sub(r"\s+", " ", text) or None


def count_members(text: str | None) -> int | None:
    """멤버 목록의 항목(글머리표 또는 '|'로 구분된 항목) 수를 센다."""
    cleaned = clean_wikilinks(text)
    if not cleaned:
        return 0 if text is not None else None
    return len([x for x in cleaned.split("|") if x.strip()])


def parse_years_active(text: str | None) -> dict:
    """
    years_active는 표기가 제각각이다.
        2007–2017
        {{start date|2015}}–present
        {{hlist|2014–2021|2024–2025}}
        2010–2012, 2015–present

    'YYYY–YYYY' / 'YYYY–present' 구간을 모두 뽑은 뒤 다음 값을 만든다.
        first_year   가장 이른 시작 연도
        last_year    가장 늦은 종료 연도 (아직 활동 중이면 None)
        is_active    'present'로 끝나는 구간이 하나라도 있으면 True
        n_spans      활동 구간의 수 (2 이상이면 활동 중단이나 재결합)
    """
    out = {"first_year": None, "last_year": None, "is_active": None, "n_spans": 0}
    if not text:
        return out
    # {{start date|2015}}, {{End date|df=yes|2019}}, {{start_date|2011}} -> 연도
    t = re.sub(r"\{\{(?:start|end)[ _]date\|(?:[a-z]+=[^|}]*\|)*(\d{4})[^}]*\}\}", r"\1", text, flags=re.I)
    t = re.sub(r"\{\{efn\|[^{}]*\}\}", "", t, flags=re.I)  # 항목 안에 들어 있는 주석 틀
    t = re.sub(r"\{\{(?:en|n)dash\}\}", "–", t, flags=re.I)  # {{ndash}} / {{endash}}
    t = t.replace("&ndash;", "–").replace("--", "–").replace("-", "–").replace("—", "–")
    # {{hlist|2010|2015}} = 서로 떨어진 두 해에 활동 -> 2010–2015로 취급한다
    m = re.fullmatch(r"\s*\{\{hlist\|(\d{4})\|(\d{4})\}\}\s*", t, flags=re.I)
    if m:
        t = f"{m.group(1)}–{m.group(2)}"
    spans = re.findall(r"(\d{4})\s*–\s*(\d{4}|present|current)?", t, flags=re.I)
    if not spans:
        # 연도 하나만 적혀 있으면("2008") 그 한 해 동안만 존재했다는 뜻이다.
        m = re.fullmatch(r"\s*(\d{4})\s*", t)
        if m:
            spans = [(m.group(1), m.group(1))]
        else:
            return out
    starts = [int(s) for s, _ in spans]
    ends = [e.lower() for _, e in spans]
    out["n_spans"] = len(spans)
    out["first_year"] = min(starts)
    out["is_active"] = any(e in ("present", "current", "") for e in ends)
    numeric_ends = [int(e) for e in ends if e.isdigit()]
    out["last_year"] = None if out["is_active"] else (max(numeric_ends) if numeric_ends else None)
    return out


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
    m_est = re.search(r"established in (\d{4})", joined)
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
        row["fetch_error"] = str(data["error"])
        return row
    wikitext = data["wikitext"]["*"]
    row["resolved_title"] = data.get("title", title)
    row["pageid"] = data.get("pageid")
    row["lead_chars"] = len(wikitext)
    row["has_infobox"] = bool(re.search(r"\{\{Infobox musical artist", wikitext, re.I))
    for f in INFOBOX_FIELDS:
        row[f"raw_{f}"] = extract_infobox_field(wikitext, f)
    row["genre"] = clean_wikilinks(row["raw_genre"])
    row["label"] = clean_wikilinks(row["raw_label"])
    row["origin"] = clean_wikilinks(row["raw_origin"])
    row["n_current_members"] = count_members(row["raw_current_members"])
    row["n_past_members"] = count_members(row["raw_past_members"])
    row.update(parse_years_active(row["raw_years_active"]))
    row.update(parse_categories(data.get("categories", [])))
    return row


# --------------------------------------------------------------------------
# 4. 실행
# --------------------------------------------------------------------------
def main(limit: int | None) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    groups = collect_group_list()
    groups.to_csv(RAW_DIR / "group_list.csv", index=False)
    print(f"\n목록 문서 {len(LIST_PAGES)}개에서 중복 없는 그룹 {len(groups)}개")

    if limit:
        groups = groups.head(limit)

    fetch_all_cached(groups["title"].tolist())

    rows = []
    for _, g in groups.iterrows():
        row = parse_group_page(g["title"], fetch_page_cached(g["title"]))
        row["list_page"] = g["list_page"]
        row["debut_year"] = g["debut_year"]
        rows.append(row)

    df = pd.DataFrame(rows)
    front = ["title", "debut_year", "first_year", "last_year", "is_active", "n_spans",
             "cat_gender", "label", "n_current_members", "n_past_members", "genre", "origin"]
    df = df[front + [c for c in df.columns if c not in front]]
    out = RAW_DIR / "groups_raw.csv"
    df.to_csv(out, index=False)

    print(f"\n저장: {out}  ({len(df)}행)")
    print("항목별 채워진 비율:")
    for c in ["has_infobox", "raw_years_active", "label", "cat_gender", "n_current_members"]:
        print(f"  {c:20} {df[c].notna().mean():6.1%}")
    print(f"  {'is_active == True':20} {(df['is_active'] == True).mean():6.1%}")
    print(f"  {'fetch_error':20} 문서 {df.get('fetch_error', pd.Series(dtype=object)).notna().sum()}개")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="처음 N개 그룹만 받는다")
    main(ap.parse_args().limit)
