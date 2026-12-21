# 데이터로 본 ‘마의 7년’

아이돌 581팀의 기록으로 배우는 데이터 분석

김경욱 (20233121) · 숭실대학교 21501755 AI and Data Analysis Practice · 2026년 2학기 기말 튜토리얼

**[튜토리얼 읽기](https://gyeunguk.github.io/)** · [오프라인용 HTML](docs/index.html)

[실행한 노트북](notebooks/kpop_survival.ipynb) · [팀별 활동 기록](data/processed/survival_table.csv) · [수집 스크립트](scripts/collect_data.py) · [빌드 스크립트](scripts/build_tutorial.py)

첫 화면에서 점 하나는 한 팀입니다. 파란 점은 데뷔 2년 뒤, 코랄색 점은 7년 뒤에 첫 활동을 마친 팀입니다. 2년 뒤에는 465팀 중 50팀(10.8%), 7년 뒤에는 179팀 중 34팀(19.0%)이 멈췄습니다. 7년 뒤에는 멈춘 팀이 더 적어도 비율은 더 높습니다.

‘1년부터 10년까지 그래프로 비교하기’를 펼쳐 ‘종료 건수’와 ‘종료 비율’을 번갈아 눌러 보세요. 가장 높은 막대가 2년에서 7년으로 바뀝니다.

영어 위키백과에 기록이 있는 한국 아이돌 그룹을 살펴봤습니다. 날짜는 연도 차이로 세고, 첫 활동 구간이 끝난 뒤 다시 활동한 팀도 한 번 멈춘 것으로 기록했습니다. 7년 뒤에 멈춘 34팀 중 10팀은 이후 활동 기록이 있습니다. 팀별 계약일이나 갱신 사유는 알 수 없습니다.

## 읽는 순서

상단의 ‘목차’에서 12개 절을 골라 읽을 수 있습니다. [핵심 읽기](https://gyeunguk.github.io/#guide)는 각 단계의 ‘다음’을 눌러 일곱 단계로 따라가세요.

상단의 ‘검색’(Mac은 ⌘ K, Windows는 Ctrl K)에서 본문, 표, 그림 설명, 접힌 코드와 부록까지 찾을 수 있습니다. 검색 결과를 누르거나 방향키로 골라 Enter를 누르면 해당 위치로 이동합니다. 그룹 이름이나 초성으로 검색해 팀을 고르면 4절의 그룹 검색기에 활동 기록이 표시됩니다.

[2절 자료 수집](https://gyeunguk.github.io/#s2) → [5절 관찰 기간](https://gyeunguk.github.io/#s5) → [7절 연차 비교](https://gyeunguk.github.io/#s7) → [8절 가설검정](https://gyeunguk.github.io/#s8) → [9절 예측](https://gyeunguk.github.io/#s9) → [10절 데이터 누출](https://gyeunguk.github.io/#s10) → [11절 결론](https://gyeunguk.github.io/#s11)

| 단계 | 따라 해 볼 일 | 절 |
|---|---|---|
| 자료 수집과 정제 | 위키백과 API에서 가져온 591개 제목의 중복과 누락을 확인하고 581팀을 한 행씩 정리합니다. | 2–3 |
| 분포와 활동 기간 | 데뷔 연대별 팀 수를 집계하고, 활동 중인 팀을 관찰한 기간만큼 반영하는 방법을 배웁니다. | 4–6 |
| 7년 비교와 가설검정 | 매년 분모를 바꿔 종료 비율을 계산합니다. 별도로 7년 뒤 한 해의 집단 차이를 카이제곱 검정으로 살펴봅니다. | 7–8 |
| 예측과 데이터 누출 | 로지스틱 회귀로 5년 뒤 활동 여부를 예측하고, 미래 정보를 넣었을 때 같은 161팀의 점수가 어떻게 바뀌는지 봅니다. | 9–10 |
| 결론과 한계 | 표본의 범위, 첫 활동 종료의 의미, 관찰 기록으로 설명할 수 없는 내용을 정리합니다. | 11 |

1절은 질문의 배경을 소개합니다. 4절에는 그룹 검색기, 8절에는 생존곡선 탐색기가 있습니다. 12절에는 용어 풀이와 연습 문제 두 개가 있습니다. 부트스트랩, 이산시간 위험 모형, 로그순위 검정, Cox 모형은 부록에서 각 제목을 눌러 펼칠 수 있습니다.

## 결과를 읽을 때

- **활동 기간**은 첫 구간이 끝난 350팀만 세면 중앙값이 4년입니다. 활동 중인 231팀의 관찰 기간도 반영한 카플란–마이어 추정 중앙값은 6년입니다.
- **연차 비교**에서 7년 뒤 종료 비율은 이웃 연차(5·6·8·9년)를 합친 92/747(12.3%)보다 6.7%p 높았습니다. 같은 팀이 여러 번 들어가므로 747의 단위는 팀-연도입니다. 팀 단위 부트스트랩 95% 구간은 +0.6\~+13.0%p이고, 조건을 바꾼 일곱 가지 계산 중 네 가지에서는 구간이 0을 포함했습니다.
- **관찰 기간**에 따라 종료 건수가 가장 많은 해는 달라졌습니다. 같은 수집본에서 [2025년 말까지만 관찰하면](https://gyeunguk.github.io/#cutoff-2025) 3년 뒤(47팀)가 2년 뒤(46팀)를 앞섭니다. 종료 비율은 이때도 7년 뒤가 18.9%(32/169)로 가장 높았습니다.
- **집단 비교**에서는 7년 뒤 걸그룹 22/53(41.5%), 보이그룹 8/89(9.0%)가 멈췄습니다. 2019년 데뷔 10팀 중 2팀은 멈췄고 8팀은 2026년 10월에 관찰이 끝났습니다. 멈춘 팀만 남기면 비율이 부풀어 검정에서 10팀을 함께 뺐습니다.
- **5년 뒤 예측**은 2015년 말까지 결과를 확인한 팀으로 학습하고 이후 데뷔한 팀으로 평가했습니다. 예측 기간을 7년에서 5년으로 줄이면 학습 대상은 85팀에서 119팀, 평가 대상은 94팀에서 161팀으로 늘어납니다.
- **예측의 한계**는 실제 결과별로 나누면 잘 보입니다. 유닛 여부만으로 지속한 72팀 중 67팀(93.1%)을 찾았지만, 종료한 89팀 중에는 18팀(20.2%)만 찾았습니다. 슈퍼주니어 유닛 4팀을 학습에서 빼면 정답 수가 85팀에서 72팀으로 줄었습니다. 문서 분량과 수상 기록까지 넣고 맞힌 109팀에는 미래 정보의 영향이 섞여 있습니다.

## 다시 만들어 보기

노트북이 `data`와 `scripts`를 함께 쓰므로 저장소 전체를 받으세요. Python 3.11에서 패키지 설치를 마치면 2026년 10월 30일 수집본으로 오프라인에서 분석할 수 있습니다.

웹에서 코드를 복사해 실습할 때는 1절부터 본문의 ‘코드 보기’를 순서대로 따라가세요. 특히 [3절의 ‘분석에 쓸 열 만들기’](https://gyeunguk.github.io/#prepare-columns) 세 단계를 모두 실행한 뒤 CSV를 저장합니다. 부록과 마지막 검산까지 재현하려면 노트북의 모든 셀을 순서대로 실행하세요.

```sh
git clone https://github.com/GyeungUk/GyeungUk.github.io.git
cd GyeungUk.github.io
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/build_tutorial.py        # 노트북을 처음부터 실행하고 페이지를 다시 만든다 (1분쯤)
python -m unittest discover -s tests    # 수집·해석 함수와 빌드 결과물 검사
```

Windows PowerShell에서는 가상환경을 `py -3.11 -m venv .venv`로 만들고 `.\.venv\Scripts\Activate.ps1`로 켭니다. [uv](https://docs.astral.sh/uv/)를 쓴다면 `uv venv --python 3.11`과 `uv pip install -r requirements.txt`로 같은 환경을 만들 수 있습니다. 본문 10절까지 실행하면 12절의 두 연습 문제를 풀 수 있습니다. 심화 분석과 마지막 검산까지 포함하려면 모든 셀을 순서대로 실행하세요.

그래프에는 한글 글꼴이 필요합니다. macOS와 Windows에서는 시스템 글꼴을 찾아 쓰고, Linux에서는 나눔고딕이나 Noto Sans CJK KR을 설치하면 됩니다.

빌드 스크립트가 하는 일은 다음과 같습니다.

1. `notebooks/kpop_survival.ipynb`의 모든 셀을 새 커널에서 순서대로 실행합니다.
2. 노트북이 저장한 생존 테이블로 첫 화면의 점 그림, 연차별 막대그래프와 두 탐색기에 들어갈 숫자를 계산합니다.
3. 노트북을 `scripts/templates/`의 틀에 넣어 `docs/index.html` 한 파일로 만듭니다.
4. 실행과 변환이 끝나면 기존 세 파일을 백업한 뒤 차례로 교체합니다. 교체 중 오류가 나면 이미 바꾼 파일을 복구합니다. 복구에도 실패하면 오류 메시지에 남은 백업의 위치를 표시합니다. 전원 차단이나 프로세스 강제 종료, 동시 빌드에서는 세 파일이 서로 다른 시점의 결과일 수 있습니다.

노트북 마지막 셀은 본문의 핵심 숫자 29묶음을 실행 결과와 대조합니다. 하나라도 다르면 빌드가 멈춥니다. 셀의 경고나 오류, 그림의 대체 텍스트나 캡션 누락, 끊어진 페이지 내부 링크도 검사합니다.

읽기 경로, 코드 펼치기와 복사, 그래프 확대, 검색과 생존곡선 탐색기는 Chromium에서 별도로 확인할 수 있습니다. 아래 명령은 `uv`로 테스트용 Playwright와 브라우저를 준비합니다.

```sh
uv run --with playwright playwright install chromium --only-shell
uv run --with playwright python tests/test_browser.py -v
```

## 저장소 구조

```text
notebooks/kpop_survival.ipynb       튜토리얼 원본: 글, 코드, 실행 결과
docs/index.html                     GitHub Pages가 내보내는 페이지
scripts/collect_data.py             MediaWiki API 수집과 위키텍스트 해석
scripts/build_tutorial.py           노트북 실행, HTML 변환, 탐색기용 숫자 계산
scripts/templates/                  페이지의 틀(Jinja2), 스타일, 스크립트
data/raw/                           2026-10-30 수집본: 목록 문서, 목록 제목, 그룹별 원자료
data/processed/survival_table.csv   그룹당 한 줄인 생존 테이블
tests/                              단위 테스트
PLAN.md                             2026년 10월에 쓴 최초 기획서
```

## 데이터

| 파일 | 내용 |
|---|---|
| [`data/raw/*.wikitext`](data/raw/) | 1990\~2020년대 목록 문서 네 개의 원문 |
| [`data/raw/group_list.csv`](data/raw/group_list.csv) | 목록에서 읽은 문서 제목과 데뷔 연도 591쌍 |
| [`data/raw/groups_raw.csv`](data/raw/groups_raw.csv) | 목록 제목당 한 행, 34개 열. 정보 상자에서 꺼낸 원문(`raw_years_active`, `raw_label` 등)과 해석한 값을 함께 담았습니다. |
| [`data/processed/survival_table.csv`](data/processed/survival_table.csv) | 분석 대상 581팀, 19개 열. 노트북 3절이 만듭니다. |

생존 테이블의 주요 열은 다음과 같습니다.

| 열 | 뜻 |
|---|---|
| `title`, `name_ko`, `pageid` | 영어 위키백과 문서 제목, 한글 이름, 문서 ID |
| `debut_year`, `generation` | 목록의 데뷔 연도와 세대 구간(`1st`부터 `5th`까지) |
| `gender` | `boy`, `girl`, `mixed`, `unknown` |
| `debut_label`, `big4` | 첫 레이블로 추정한 데뷔 소속사, 빅4(SM·YG·JYP·HYBE) 여부 |
| `duration` | 데뷔 연도부터 첫 활동 구간이 끝난 해(또는 수집 시점)까지의 연도 차이. 차이가 0이면 0.5로 둡니다(데뷔한 해에 끝났거나, 2026년에 데뷔해 이어지는 팀) |
| `event` | 1 = 첫 활동 구간 종료, 0 = 수집 시점까지 이어짐(우측 중도절단) |
| `first_end_year`, `reunited` | 첫 구간이 끝난 연도, 이후 활동이 다시 기록됐는지 |
| `last_end_year`, `disband_year` | 민감도 분석에 쓰는 다른 정의의 끝: 마지막 구간의 종료 연도, 해체 분류의 연도 |
| `spinoff`, `parent_group`, `from_show` | 유닛·파생 그룹 여부와 모그룹, 방송 프로그램 출신 여부 |
| `n_members` | 수집 시점까지 명단에 등장한 인원 |

분석과 그룹 검색기에는 위키백과 목록의 연도를 일관되게 썼습니다. 예를 들어 스트레이 키즈의 데뷔 연도는 [목록 수집본](data/raw/group_list.csv)에서 2017년, [JYP 공식 연혁](https://www.jype.com/ko/JYP/History)에서 2018년입니다.

원자료의 `pageid`를 `https://en.wikipedia.org/?curid=` 뒤에 붙이면 해당 문서가 열립니다. 문서는 수집 뒤에도 계속 편집되므로, 분석은 저장소에 보관한 수집본을 기준으로 합니다.

### 수집을 다시 해 보려면

```sh
python scripts/collect_data.py --limit 20 --output-dir sample             # 앞의 20개 제목만 받아 sample/groups_sample.csv에 쓴다
python scripts/collect_data.py --limit 20 --output-dir sample --offline   # 방금 받아 둔 응답만 다시 해석한다
```

수집기는 요청 한 번에 문서 10개를 묶어 받고, 응답 원문을 `data/raw/pages/`에 보관해 같은 문서를 두 번 받지 않습니다. 이 폴더는 저장소에 올리지 않았습니다. 그래서 저장소를 새로 받은 상태에서는 문서를 API에서 지금의 내용으로 받게 되고, 그 결과는 2026년 10월 수집본과 다를 수 있습니다.

옵션 없이 실행하면 591개 제목을 모두 받아 `data/raw/groups_raw.csv`와 `group_list.csv`를 덮어씁니다. 그러면 분석의 숫자가 달라지고, 빌드는 본문에 인용한 숫자와 맞지 않는다는 이유로 멈춥니다. 공개한 결과를 그대로 재현하려면 저장소의 수집본을 그대로 두면 됩니다.

## 페이지를 만든 방식

- `docs/index.html`은 파일 하나로 열립니다. 외부 스크립트, 글꼴, 추적 코드를 쓰지 않습니다.
- 노트북에서 그린 그림은 SVG로 넣었고 그림마다 대체 텍스트와 캡션이 있습니다. 수식은 빌드할 때 MathML로 바꿉니다.
- 각 결과의 ‘코드 보기’를 누르면 그 결과를 만든 파이썬 코드가 아래에 열립니다. ‘코드 복사’로 해당 셀의 소스만 복사할 수 있습니다. 인쇄할 때는 펼쳐 둔 코드가 포함됩니다.
- 빌드할 때 생존 테이블에서 연차별 건수와 팀 기록을 읽고 `lifelines`로 조건별 생존곡선을 계산합니다. 자바스크립트를 꺼도 글과 그림을 읽고 첫 막대그래프의 집단·지표·연도를 바꿀 수 있습니다.

## 출처

자료는 [영어 위키백과의 한국 아이돌 그룹 목록](https://en.wikipedia.org/wiki/List_of_South_Korean_idol_groups)과 각 그룹 문서에서 [MediaWiki API](https://www.mediawiki.org/wiki/API:Main_page)로 가져왔습니다. 위키백과의 글은 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.ko)을 따르며, 이 저장소의 `data/` 폴더도 출처를 밝히고 같은 조건으로 공유합니다.
