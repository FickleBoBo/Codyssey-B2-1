# Codyssey B2-1: 나만의 용돈 기입장

## 프로젝트 개요

수입과 지출을 파일에 저장하고 조회, 검색, 월별 요약, CSV 입출력을 하는 콘솔 가계부 `budget_app`입니다. 파일에 영구 저장하면서 제너레이터(`yield`)로 한 줄씩 읽고, 데코레이터와 타입 힌트를 적용해 모듈을 나누는 것이 이 과제의 핵심입니다.

### 구현 범위

- **거래 관리**: `add`(대화형), `list`, `search`, `update`, `delete`
- **월별 집계**: `summary`(수입, 지출, 잔액, 지출 TOP N), `budget`(예산 저장, 조회, 사용률과 초과 경고)
- **카테고리**: `category add/list/remove` (사용 중인 카테고리는 삭제 차단)
- **CSV**: `import`, `export`
- **저장**: JSONL 파일 3종, 제너레이터 스트리밍, 임시 파일에 쓴 뒤 교체하는 안전한 저장

보너스 과제는 범위에서 제외했습니다.

---

## 개발 환경

| 항목        | 값                            |
| ----------- | ----------------------------- |
| OS          | macOS 27.2.1                  |
| Python      | 3.10.20                       |
| Git         | 2.56.1                        |
| 에디터      | VSCode (Ruff 0.17.8)          |
| 외부 의존성 | 없음 (표준 라이브러리만 사용) |

---

## 실행 방법

Python 3.10 이상이 필요합니다. 설치할 패키지는 없으며 저장소 최상위 폴더에서 실행합니다.

```bash
git clone https://github.com/FickleBoBo/Codyssey-B2-1.git
cd Codyssey-B2-1

python3 -m budget_app <command> [options]
python3 -m budget_app <command> --help
```

macOS 기본 `python3`(3.9)에서는 실행되지 않습니다. 이 경우 3.10 이상으로 가상환경을 만듭니다.

```bash
uv venv --python 3.10      # 또는 python3.10 -m venv .venv
source .venv/bin/activate
```

포매팅 확인:

```bash
uvx ruff format --check . && uvx ruff check .   # uv 필요
```

---

## 파일 구조

```
.
├── budget_app/
│   ├── __main__.py          # 진입점 (python -m budget_app)
│   ├── cli/
│   │   ├── parser.py        # 명령과 옵션 정의
│   │   ├── commands.py      # 명령별 입력, 검증, 출력
│   │   └── formatters.py    # 출력 형식
│   ├── services/
│   │   ├── ledger.py        # 거래, 카테고리, 예산의 업무 규칙
│   │   └── csv_service.py   # CSV import/export
│   ├── storage/
│   │   ├── repositories.py  # 저장 파일별 저장소
│   │   └── jsonl.py         # JSONL 한 줄씩 읽기와 안전한 쓰기
│   ├── domain/
│   │   ├── models.py        # dataclass
│   │   └── validators.py    # 입력 검증
│   ├── decorators.py        # 예외 처리, 실행 로그
│   └── errors.py            # 예외 클래스
├── docs/
│   ├── EXPLAIN.md       # 코드 설명
│   └── DEMO.md          # 시연 순서
└── README.md
```

호출 방향은 `parser → commands → services → repositories → jsonl`입니다. 코드 설명은 [docs/EXPLAIN.md](docs/EXPLAIN.md), 시연 순서는 [docs/DEMO.md](docs/DEMO.md)에 있습니다.

---

## 설계 결정

| 항목      | 결정                             | 이유                                         |
| --------- | -------------------------------- | -------------------------------------------- |
| 저장 포맷 | JSONL (CSV는 import/export 전용) | 한 줄씩 읽을 수 있고 태그 목록을 그대로 저장 |
| 저장 순서 | 입력한 순서, 조회할 때 정렬      | 저장이 단순함                                |
| `list`    | `heapq.nlargest`                 | 한 건씩 읽으면서 요청한 건수만 메모리에 둠   |
| `search`  | 걸러 낸 결과를 `sorted`          | 단순함. 결과가 많으면 그만큼 메모리를 씀     |
| 거래 id   | 다음 번호를 `meta.json`에 저장   | 삭제한 id를 다시 쓰지 않음                   |
| 손상된 줄 | 건너뛰지 않고 중단               | 건너뛰면 다음 저장 때 사라짐                 |
| 동시 실행 | 지원하지 않음                    | 과제 범위 밖                                 |

---

## 기능 목록

아래 명령 앞에는 `python -m budget_app`을 붙입니다.

| 명령                                                        | 설명                                                 |
| ----------------------------------------------------------- | ---------------------------------------------------- |
| `add`                                                       | 날짜, 타입, 카테고리, 금액, 메모, 태그를 차례로 입력 |
| `list --limit 3`                                            | 최신순 목록 (기본 20건)                              |
| `search --from 2024-01-01 --to 2024-01-31`                  | 기간 검색                                            |
| `search --type expense --category food --q 점심 --tag meal` | 조건 검색. 여러 조건은 모두 만족해야 함              |
| `update --id TX-000001 --amount 18000 --memo "저녁"`        | 지정한 항목만 수정                                   |
| `delete --id TX-000001`                                     | 삭제                                                 |
| `summary --month 2024-01 --top 3`                           | 월별 요약                                            |
| `budget set --month 2024-01 --amount 500000`                | 예산 저장                                            |
| `budget show --month 2024-01`                               | 예산 조회                                            |
| `category list`                                             | 카테고리 목록                                        |
| `category add --name hobby`                                 | 카테고리 추가 (`--name`을 생략하면 대화형)           |
| `category remove --name hobby`                              | 카테고리 삭제 (`--name`을 생략하면 대화형)           |
| `export --out export.csv --month 2024-01`                   | 월 단위 내보내기                                     |
| `export --out export.csv --from 2024-01-01 --to 2024-03-31` | 기간 내보내기                                        |
| `import --from export.csv`                                  | CSV 일괄 등록                                        |

### 동작 규칙

| 항목          | 규칙                                                                  |
| ------------- | --------------------------------------------------------------------- |
| 최신순        | 거래 날짜 내림차순, 같은 날짜는 id 내림차순                           |
| 입력 검증     | 대화형 입력은 틀리면 다시 묻고, 옵션 입력은 오류를 출력하고 종료      |
| 기본 카테고리 | 카테고리 파일이 없거나 비면 `food, transport, rent, salary, etc` 생성 |
| 카테고리 삭제 | 사용 중이면 차단하고 사용 건수를 알림. 마지막 1개도 차단              |
| update        | 옵션 방식. 하나 이상 지정. `--memo ""`, `--tags ""`는 비우기          |
| delete        | 확인 질문 없이 삭제. 삭제한 id는 다시 쓰지 않음                       |
| summary       | TOP 기본값 3, 금액이 같으면 이름순                                    |
| 검색          | `--q`는 메모 부분 일치(대소문자 무시), `--tag`는 정확히 일치          |

`-`로 시작하는 값은 `--memo=-할인`처럼 `=`로 붙여 씁니다.

---

## 출력 예시

### 거래 추가

```
$ python -m budget_app add
날짜(YYYY-MM-DD): 2024-01-15
타입(income/expense): expense
카테고리: food
금액(양수): -1
[오류] 금액은 1 이상의 정수여야 합니다.
[힌트] 숫자만 입력해 주세요 (최대 15자리). 예: 15000
금액(양수): 15000
메모(선택): 점심
태그(쉼표로 구분, 없으면 엔터): meal
[저장 완료] id=TX-000001
```

### 목록

```
$ python -m budget_app list
TX-000001 | 2024-01-15 | expense | food | 15000 | 점심 #meal
TX-000002 | 2024-01-10 | income | salary | 3000000 |
```

### 월별 요약

```
$ python -m budget_app budget set --month 2024-01 --amount 10000
[저장 완료] 2024-01 예산 10000원

$ python -m budget_app summary --month 2024-01
총 수입: 3000000원
총 지출: 15000원
잔액: 2985000원
예산: 10000원 (사용률 150.0%)
[경고] 예산을 5000원 초과했습니다.

지출 TOP 1
1) food 15000원
```

### 오류 처리

```
$ python -m budget_app delete --id TX-000009
[오류] 없는 데이터입니다: TX-000009
[힌트] list 또는 search로 id를 확인해 주세요.
```

---

## 데이터 파일

기본 폴더는 현재 위치의 `./data`이며 `--data-dir <폴더>`로 바꿉니다. 이 옵션은 명령 앞뒤 어디에 두어도 됩니다. 폴더와 저장 파일은 처음 실행할 때 자동으로 만들고, `meta.json`은 첫 거래를 저장할 때 만듭니다. 모두 UTF-8이고, JSONL은 한 줄에 JSON 객체 하나입니다.

| 파일                 | 내용                  | 한 줄의 형태                                                                                                             |
| -------------------- | --------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| `transactions.jsonl` | 거래 (입력한 순서)    | `{"id":"TX-000001","type":"expense","date":"2024-01-15","amount":15000,"category":"food","memo":"점심","tags":["meal"]}` |
| `categories.jsonl`   | 카테고리              | `{"name":"food"}`                                                                                                        |
| `budgets.jsonl`      | 월 예산               | `{"month":"2024-01","amount":500000}`                                                                                    |
| `meta.json`          | 다음 거래 번호        | `{"next_id":2}`                                                                                                          |
| `app.log`            | 명령, 결과, 실행 시간 | 메모 내용은 기록하지 않음                                                                                                |

- 저장 파일은 프로그램으로만 수정하는 것을 전제로 합니다. 형식이 깨진 줄을 읽으면 그 줄을 알려 주고 중단하지만, 손으로 고치다 생긴 id 중복은 검사하지 않습니다.

---

## CSV 스키마 (import / export)

UTF-8, 첫 줄은 머리글입니다. 읽을 때는 BOM이 있어도 됩니다.

| column   | required | 설명                |
| -------- | -------- | ------------------- |
| date     | Y        | YYYY-MM-DD          |
| type     | Y        | income / expense    |
| category | Y        | 등록된 카테고리     |
| amount   | Y        | 양의 정수           |
| memo     | N        | 문자열              |
| tags     | N        | 쉼표(,) 구분 문자열 |

```csv
date,type,category,amount,memo,tags
2024-01-15,expense,food,15000,점심,"meal,work"
```

- 잘못된 행은 건너뛰고 행 번호(머리글이 1행)와 사유를 출력합니다. 나머지는 저장하며 종료 코드는 0입니다.
- 필수 열이 없거나, UTF-8이 아니거나, 따옴표가 깨진 파일은 아무것도 저장하지 않고 실패합니다.
- id 열이 없으므로 중복을 검사하지 않습니다. 같은 파일을 두 번 가져오면 두 번 저장됩니다.
- export는 `--month` 또는 `--from`과 `--to`가 필요합니다. 함께 주면 겹치는 기간만 내보냅니다.
- export 파일은 데이터 폴더와 그 하위 폴더에는 만들 수 없습니다.

---

## 오류와 종료 코드

오류는 스택트레이스 없이 `[오류] 원인`과 `[힌트] 해결 방법`으로 출력합니다.

| 종료 코드 | 상황                                           |
| --------- | ---------------------------------------------- |
| 0         | 정상 (검색 결과 없음, 데이터 없는 달 포함)     |
| 1         | 입력값 오류, 없는 id, 파일 문제, 손상된 데이터 |
| 2         | 명령 사용법 오류                               |
| 130       | Ctrl+C 또는 입력 종료                          |

---

## 주의 사항

- 여러 프로세스가 동시에 쓰는 상황은 지원하지 않습니다.
- add, update, delete, import는 거래 파일 전체를 다시 쓰고, list와 search는 파일을 끝까지 읽습니다. 거래가 많아질수록 그만큼 오래 걸립니다.
- import는 CSV의 유효한 행을 메모리에 모은 뒤 한 번에 저장합니다.
- 저장 중 프로세스가 강제 종료되면 데이터 폴더에 `.tmp` 파일이 남을 수 있습니다. 원본에는 영향이 없으며 지워도 됩니다.
