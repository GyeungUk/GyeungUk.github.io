# ‘마의 7년’은 진짜일까?

K-pop 아이돌 그룹 581팀의 기록으로 배우는 생존 분석

김경욱 (20233121) · 숭실대학교 21501755 AI and Data Analysis Practice · 2026년 2학기 기말 튜토리얼

**[튜토리얼 읽기](https://gyeunguk.github.io/)** · [오프라인용 HTML](docs/index.html)

[실행 결과가 담긴 노트북](notebooks/kpop_survival.ipynb) · [정제한 생존 테이블](data/processed/survival_table.csv) · [수집 스크립트](scripts/collect_data.py) · [빌드 스크립트](scripts/build_tutorial.py)

데뷔 1년 후부터 10년 후까지 첫 활동을 마친 팀 수는 2년 후가 50팀으로 가장 많았지만, 그해까지 온 팀 중 멈춘 비율은 7년 후가 가장 높았습니다. 영어 위키백과에 문서가 있는 한국 아이돌 그룹 581팀의 기록으로 이 차이를 생존 분석으로 설명한 튜토리얼입니다.

첫 화면의 ‘핵심 읽기’는 본문 다섯 곳(중도절단, 7년 차와 이웃 연차의 차이, 보이그룹과 걸그룹의 차이, 데이터 누출, 결론)만 이어서 읽는 순서입니다. 12절에는 노트북에서 실행해 볼 연습 문제 두 개와 해설이 있습니다.

## 주요 결과

| 질문 | 답 | 절 |
|---|---|---|
| 첫 활동은 보통 얼마나 이어졌나? | 첫 구간이 끝난 350팀의 중앙값은 4년입니다. 활동 중인 팀도 관찰한 기간만큼 반영한 카플란–마이어 추정 중앙값은 6년입니다. | 6 |
| 7년 차에 멈출 위험이 높았나? | 179팀 중 34팀(19.0%)이 멈췄습니다. 5·6·8·9년 차를 합치면 747팀-연도 중 92건(12.3%)입니다. 차이는 +6.7%p, 팀 단위 부트스트랩 95% 구간은 +0.6 \~ +13.0%p입니다. 조건을 하나씩 바꾼 일곱 가지 계산 가운데 넷은 구간이 0을 포함합니다. | 7 |
| 어느 집단에서 두드러졌나? | 같은 집단의 이웃 연차와 비교한 차이는 걸그룹 +19.3%p, 보이그룹 +0.7%p입니다. 2009년부터 데뷔한 걸그룹에서 +29.1%p로 가장 컸지만, 자료를 본 뒤 나눈 집단이고 7년 차까지 관찰한 팀은 45팀입니다. | 8 |
| 소속사에 따른 차이는 일정했나? | 성별과 세대를 보정한 빅4의 다른 소속사 대비 종료 위험비는 초반(데뷔한 해와 1년 차) 2.12, 2\~4년 차 0.34, 5\~10년 차 0.46입니다. 초반 종료 14팀 중 9팀에 유닛·파생 그룹 표시가 있습니다. | 9 |
| 데뷔할 때 5년 뒤 활동을 예측할 수 있나? | 데뷔 당시 알 수 있었다고 가정한 정보로 나중에 데뷔한 283팀을 채점한 ROC-AUC는 0.60\~0.64입니다. 유닛·파생 그룹과 방송 출신을 제외한 231팀에서는 0.56\~0.59입니다. | 10 |

여기서 7년 차는 데뷔 연도에 7을 더한 해입니다. 7년 차에 첫 구간이 끝난 34팀 중 10팀은 이후 활동이 다시 기록됐습니다. 계약 만료일과 종료 사유가 없어 재계약이 원인인지 알 수 없습니다.

## 튜토리얼의 구성

| 단계 | 절 | 내용 |
|---|---|---|
| 동기 | 1 | 속설의 배경(표준전속계약서)과 이것이 데이터 과학 문제인 이유 |
| 개념 | 2 | 열 팀짜리 예제로 익히는 중도절단, 위험집합, 카플란–마이어 추정 |
| 수집 | 3 | MediaWiki API로 목록 문서 4개와 그 안의 제목 591개에 연결된 그룹 문서 받기, 위키텍스트 정보 상자 해석 |
| 정제·관리 | 4 | 사건과 기간의 정의, 소속사·세대·유닛 표시, 그룹당 한 줄인 생존 테이블 |
| 탐색 | 5–6 | 표본의 구성, 위험집합의 크기, 생존곡선과 중앙값 |
| 가설 검정 | 7–9 | 7년 지점의 초과 위험과 부트스트랩 구간, 조건을 하나씩 바꾼 일곱 가지 계산, 다른 연차에 같은 검사를 해 보는 비교, 이산시간 위험 모형, 성별과 데뷔 시기로 나눠 보기, 로그순위 검정, Cox 비례위험 모형 |
| 머신러닝 | 10 | 워크포워드 평가, 중도절단을 반영한 예측, ROC 곡선, 모형 간 AUC 차이의 재표집 구간, 변수별 기여, 데이터 누출 실험 |
| 해석 | 11 | 다섯 질문의 답과 한계 |
| 참고 | 12 | 용어 풀이, 더 읽을거리, 연습 문제 두 개 |

첫 화면의 막대그래프에서는 종료 건수와 종료 위험을 바꿔 볼 수 있습니다. 연도를 고르면 그때까지 활동한 팀 수가 표시됩니다. 5절의 그룹 검색기는 이름과 초성으로 581팀의 첫 활동 기록을 찾습니다. 8절의 생존곡선 탐색기에서는 그룹 분류·소속사·유닛 포함 여부를 바꿔 곡선을 비교할 수 있습니다.

## 다시 만들어 보기

Python 3.11에서 저장소 루트에 서서 실행합니다. 패키지를 설치할 때만 인터넷이 필요하고, 분석은 저장소에 들어 있는 2026년 10월 30일 수집본으로 돌아갑니다.

```sh
git clone https://github.com/GyeungUk/GyeungUk.github.io.git
cd GyeungUk.github.io
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/build_tutorial.py        # 노트북을 처음부터 실행하고 페이지를 다시 만든다 (1분쯤)
python -m unittest discover -s tests    # 수집·해석 함수와 빌드 결과물 검사
```

Windows PowerShell에서는 가상환경을 `py -3.11 -m venv .venv`로 만들고 `.\.venv\Scripts\Activate.ps1`로 켭니다. [uv](https://docs.astral.sh/uv/)를 쓴다면 `uv venv --python 3.11`과 `uv pip install -r requirements.txt`로 같은 환경을 만들 수 있습니다. macOS와 Python 3.11.4에서 동일한 원자료로 두 번 빌드해 생존 테이블, 노트북, 페이지가 바이트 단위로 일치하는지 확인했습니다.

그래프에는 한글 글꼴이 필요합니다. macOS와 Windows에서는 시스템 글꼴을 찾아 쓰고, Linux에서는 나눔고딕이나 Noto Sans CJK KR을 설치하면 됩니다.

빌드 스크립트가 하는 일은 다음과 같습니다.

1. `notebooks/kpop_survival.ipynb`의 모든 셀을 새 커널에서 순서대로 실행합니다.
2. 노트북이 저장한 생존 테이블로 페이지의 위험 그래프와 두 탐색기에 들어갈 숫자를 계산합니다.
3. 노트북을 `scripts/templates/`의 틀에 넣어 `docs/index.html` 한 파일로 만듭니다.
4. 실행과 변환이 끝나면 기존 세 파일을 백업한 뒤 차례로 교체합니다. 교체 중 오류가 나면 이미 바꾼 파일을 복구합니다. 복구에도 실패하면 오류 메시지에 남은 백업의 위치를 표시합니다. 전원 차단이나 프로세스 강제 종료, 동시 빌드에서는 세 파일이 서로 다른 시점의 결과일 수 있습니다.

다음 경우에는 빌드가 멈춥니다. 셀이 경고나 오류를 출력했을 때, 그림에 대체 텍스트나 캡션이 없을 때, 페이지 안의 링크가 가리키는 곳이 없을 때, 그리고 노트북의 마지막 셀이 본문에 인용한 핵심 숫자 33묶음을 실행 결과와 대조해 하나라도 다를 때입니다.

읽기 경로, 코드 표시, 그래프 확대, 검색과 생존곡선 탐색기는 Chromium에서 별도로 확인할 수 있습니다. 아래 명령은 `uv`로 테스트용 Playwright와 브라우저를 준비합니다.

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
| [`data/processed/survival_table.csv`](data/processed/survival_table.csv) | 분석 대상 581팀, 19개 열. 노트북 4절이 만듭니다. |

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
- 그림은 SVG로 넣었고 그림마다 대체 텍스트와 캡션이 있습니다. 수식은 빌드할 때 MathML로 바꿉니다.
- 상단에서 ‘핵심 코드’, ‘코드 모두 접기’, ‘코드 모두 펼치기’를 선택할 수 있습니다. 추가 분석은 ‘더 보기’에서 열립니다.
- 빌드할 때 생존 테이블에서 연차별 건수와 팀 기록을 읽고 `lifelines`로 조건별 생존곡선을 계산합니다. 자바스크립트를 꺼도 글과 그림을 읽고 첫 막대그래프의 집단·지표·연도를 바꿀 수 있습니다.

## 출처

자료는 [영어 위키백과의 한국 아이돌 그룹 목록](https://en.wikipedia.org/wiki/List_of_South_Korean_idol_groups)과 각 그룹 문서에서 [MediaWiki API](https://www.mediawiki.org/wiki/API:Main_page)로 가져왔습니다. 위키백과의 글은 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.ko)을 따르며, 이 저장소의 `data/` 폴더도 출처를 밝히고 같은 조건으로 공유합니다.
