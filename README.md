# K-pop 그룹은 정말 7년 차에 무너질까?

한국 아이돌 그룹 587팀의 생존 분석. *21501755 AI and Data Analysis Practice*
(숭실대학교, 2026년 2학기) 기말 튜토리얼로 만들었습니다.

**튜토리얼 읽기:** https://gyeunguk.github.io/

## 구성

| 경로 | 내용 |
|---|---|
| `docs/index.html` | 렌더링된 튜토리얼. GitHub Pages가 이 파일을 서비스합니다 |
| `notebooks/kpop_survival.ipynb` | 튜토리얼 원본: 마크다운 본문 + Python 코드 (실행 결과 포함) |
| `scripts/collect_data.py` | Wikipedia API에서 데뷔·해체·소속사·멤버 정보를 수집하는 스크립트 |
| `data/raw/groups_raw.csv` | 수집 스크립트가 만든 원자료. 그룹 하나가 한 줄 (591행) |
| `data/processed/survival_table.csv` | 분석에 쓰는 정제된 생존 테이블 (587행) |
| `PLAN.md` | 프로젝트 기획서: 연구 질문, 가설, 일정 |

문서별 API 응답 캐시(`data/raw/pages/`, 약 25MB)는 저장소에 올리지 않았습니다.
수집 스크립트를 한 번 실행하면 다시 만들어집니다.

## 재현 방법

```bash
pip install -r requirements.txt
python scripts/collect_data.py              # 약 2분. data/raw/groups_raw.csv를 새로 받습니다 (생략 가능)
jupyter nbconvert --to notebook --execute --inplace notebooks/kpop_survival.ipynb
jupyter nbconvert --to html notebooks/kpop_survival.ipynb --output ../docs/index.html
```

수집 스크립트를 다시 실행하면 *오늘의* Wikipedia를 받아 오므로, 튜토리얼에 적힌 숫자
(2026년 10월 30일 수집)와 조금 달라질 수 있습니다. 저장소의 CSV를 그대로 쓰면 같은 숫자가 나옵니다.

그래프에 한글이 들어가므로 한글 글꼴이 필요합니다. macOS와 Windows는 기본 글꼴을 자동으로 찾고,
Linux에서는 나눔고딕이나 Noto Sans CJK KR을 설치하면 됩니다.

## 주요 결과

- **7년 징크스는 실재합니다.** 7년 차를 맞은 그룹이 그해에 활동을 끝낼 확률은 18.5%로 모든 연차
  가운데 가장 높습니다(앞뒤 연차는 평균 12.5%).
- **그러나 모두의 징크스는 아닙니다.** 7년 차 위험이 걸그룹은 39%, 보이그룹은 10%이고,
  2009년 표준전속계약서 이후에 데뷔한 그룹에서만 봉우리가 나타납니다.
- 수명의 중앙값은 **6년**이고, 해체의 58%는 계약 만료 전인 4년 차까지 일어납니다.
- **걸그룹**의 해체 위험은 보이그룹의 약 1.6배(5년 차 이후에 집중), **빅4** 소속 그룹은 절반 수준,
  **멤버가 많은 그룹**일수록 낮습니다.
- 데뷔 시점 정보만으로는 5년 생존을 약하게만 예측할 수 있습니다(ROC-AUC ≈ 0.7).
