# papers

논문 작성 오케스트레이션 플랫폼. 첫 기능은 원고 검증 도구 `papercheck`다.

## papercheck: 원고 수치·판 일치 검사

원고 문장은 고치지 않고, 결과 파일·코딩표·다른 판과 어긋난 곳만 표로 보고한다. 판정과 수정은 저자가 한다.

| 검사 | 하는 일 |
|---|---|
| 소수 수치 | 원고의 소수 셋째 자리 수치(0.971 등)가 결과 파일에 있는지 |
| 프로그램 버전 | 원고에 적은 R·QCA 버전이 결과 파일 머리의 기록과 같은지 |
| 미확인 표시 | "확인 예정", "확인 필요", TODO 같은 표시가 남았는지 |
| 건수 | "취소 19건", "네덜란드 12건" 같은 건수를 코딩표에서 다시 센 값과 대조 |
| 집합 주장 | "상업 규모로 성립한 10건은 모두 …을 갖췄다", "200MW 이하" 같은 주장을 사례별 소속값·용량과 대조 |
| 판 간 일치 | 같은 주제를 말하는 문장의 건수를 모든 판(한글·영문·원 논문·소개 페이지)에서 모아 다른 값이 있는지 |

읽는 형식: PDF, HWPX, DOCX, HTML, Markdown, TXT.

### 실행

```bash
pip install -r requirements.txt          # PDF는 poppler의 pdftotext를 쓰면 더 정확하다
# <base> 아래에 h2study, hydrogen 저장소와 manuscripts/(저자가 올린 원고)를 둔다
python -m papercheck projects/h2study.yaml --base <base> --out reports/h2study
```

`reports/h2study/report.md`(요약과 불일치 표)와 `findings.csv`(일치 포함 전체)가 생긴다.

### 설정 (`projects/*.yaml`)

대조 기준은 저자가 설정 파일에 적는다. 도구는 적힌 기준대로 세기만 한다.

- `documents`: 대조할 원고와 판 이름
- `results`, `cases`: 결과 파일, 코딩표(fsQCA 입력 CSV + 코딩표 xlsx 결합)
- `sets`: 원고가 가리키는 사업 묶음과 그 별칭(예: 상업 규모 성립 10건)
- `conditions`: 조건 이름과 한·영 별칭. `membership_cut`(기본 0.5)를 넘으면 조건을 갖춘 것으로 본다
- `counts`: "<이름> N건" 패턴과 코딩표 질의
- `topics`: 판 간 비교할 주제와 한·영 키워드
- `verified_decimals`: 결과 파일에 없지만 저자가 따로 확인한 값

### 시험

```bash
python -m pytest -q tests
```
