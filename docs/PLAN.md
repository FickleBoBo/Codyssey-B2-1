# budget_app 설계 및 구현 계획

Codyssey B2-1 "나만의 용돈 기입장" 미션의 설계 문서다. 상태: **승인** (2026-12-21), M1~M8 구현 완료. 보너스 중 반복 내역은 미구현.

## 1. 미션 해석

평가의 중심은 기능 개수가 아니라 다음 다섯 가지다.

1. 예외 상황에서 데이터가 깨지거나 사라지지 않는다.
2. 거래 파일을 제너레이터로 스트리밍한다.
3. 공통 관심사를 데코레이터로 분리한다.
4. 타입 힌트와 모듈 계층이 분명하다.
5. 학습자가 위 선택의 이유를 설명할 수 있다.

제약: Python 3.10 이상, 표준 라이브러리만 사용, 오류 시 스택트레이스 없이 원인과 힌트를 출력하고 0이 아닌 코드로 종료.

개발 환경: 레포의 `.venv` 가상환경(Python 3.10)에서 개발하고 테스트한다. `uv venv --python 3.10`으로 만들고 `.venv/`는 `.gitignore`에 넣는다. 외부 패키지는 설치하지 않으며(포매팅은 `uvx ruff`), 실행하는 사람은 가상환경 없이 Python 3.10 이상만 있으면 된다.

## 2. 스펙이 정해 주지 않은 것에 대한 결정

| 항목                     | 결정                                                               | 이유                                |
| ------------------------ | ------------------------------------------------------------------ | ----------------------------------- |
| 저장 포맷                | JSONL (CSV는 import/export 전용)                                   | 태그 목록과 선택 필드를 그대로 표현 |
| "최신순"                 | 거래 **날짜** 내림차순, 같은 날짜는 id 내림차순                    | 지난 날짜를 입력해도 결과가 맞음    |
| 빈 카테고리              | 안 A: 파일이 없거나 비면 `food, transport, rent, salary, etc` 생성 | 바로 사용 가능                      |
| update 방식              | 안 A: 옵션 기반. 최소 1개 필드 필수, 빈 문자열은 memo/tags 비우기  | delete와 일관                       |
| 사용 중 카테고리 삭제    | 차단하고 사용 건수를 알림                                          | 스펙이 허용하는 가장 단순한 방식    |
| 마지막 카테고리 삭제     | 차단                                                      | 비우면 기본 카테고리가 다시 생겨 지운 것이 되살아남 |
| 카테고리 add/remove 입력 | 대화형, `--name`도 허용                                            | 기본 입력 방식이 대화형             |
| 예산 조회                | `budget set`과 `budget show --month`                               | 최종 결과물의 "설정/조회" 충족      |
| list 기본 limit          | 20                                                                 |                                     |
| summary 기본 top         | 3, 금액이 같으면 이름순                                            |                                     |
| export 조건              | `--month`, 또는 `--from`과 `--to` 둘 다. 함께 주면 교집합          |                                     |
| export 정렬              | 날짜 오름차순                                                      | 장부 순서, 재import에 자연스러움    |
| import 실패 행           | 건너뛰고 행 번호와 사유 출력, 종료 코드 0                          | 부분 성공을 명시                    |
| import 중복              | 검사하지 않음 (README에 명시)                                      | CSV 스키마에 id가 없음              |
| 손상된 저장 줄           | 작업을 중단하고 파일과 내용을 알림. 건너뛰지 않음                  | 건너뛴 줄은 재작성 때 사라짐        |
| 동시 실행                | 지원하지 않음 (README에 명시)                                      | 과제 범위 밖                        |

## 3. 핵심 설계: 거래 파일을 항상 정렬 상태로 유지

`transactions.jsonl`은 `(date, id 번호)` 오름차순을 불변식으로 둔다.

| 방식                       | add 비용    | list                       | search                 | 판단                                           |
| -------------------------- | ----------- | -------------------------- | ---------------------- | ---------------------------------------------- |
| 끝에 덧붙이고 조회 때 정렬 | O(1)        | 전체 스캔, 메모리 O(limit) | 일치 건수만큼 메모리   | 검색 결과가 많으면 스트리밍 의미가 약해짐      |
| **정렬 상태 유지 (채택)**  | O(N) 재작성 | 끝에서 limit건만 읽음      | 메모리 일정, 바로 출력 | 쓰기가 느려지는 대신 모든 조회가 진짜 스트리밍 |

개인 가계부 규모에서는 add의 O(N)이 문제되지 않는다고 보며, 10만 건(13.3MB)에서 측정한 결과(M3, Python 3.10) add 1.0초, 최신 20건 조회 0.1ms, 전체 스캔 0.36초, 메모리 최고치 약 35KiB였다.

### 쓰기는 하나의 연산으로 통일

```
rewrite(drop_ids, insert) =
    heapq.merge(기존 스트림에서 drop_ids 제외, sorted(insert), key=(date, id))
    → 같은 폴더의 임시 파일에 기록 → flush + fsync → os.replace
```

| 명령   | 호출                                 |
| ------ | ------------------------------------ |
| add    | insert=[새 거래]                     |
| import | insert=유효한 행 전체 (한 번의 교체) |
| update | drop_ids={id}, insert=[수정본]       |
| delete | drop_ids={id}                        |

어느 시점에 죽어도 원본은 이전 상태나 새 상태 중 하나다.

### 읽기

- `iter_forward()`: 한 줄씩 읽는다. summary, export, 재작성에 사용.
- `iter_newest_first()`: 파일 끝에서 블록 단위로 읽어 줄을 거꾸로 yield한다. list, search에 사용. 바이트 단위로 줄을 나눈 뒤 디코딩해 한글이 블록 경계에서 잘리지 않게 한다.
- 두 방향 모두 정렬 순서가 어긋난 줄을 만나면 손상으로 처리한다.
- search의 `--from`과 export의 `--to`는 범위를 벗어나는 순간 읽기를 멈춘다.

### id

`TX-000001` 형식, 숫자로 비교한다. 다음 번호는 `data/meta.json`에 저장해 삭제한 id가 재사용되지 않게 한다. 번호를 거래보다 먼저 저장하므로 중간에 죽으면 번호가 비고, 중복되지는 않는다. `meta.json`이 없으면 거래 파일의 최대값으로 복구한다.

## 4. 데이터와 파일

```
data/
  transactions.jsonl  {"id","type","date","amount","category","memo","tags":[]}
  categories.jsonl    {"name"}
  budgets.jsonl       {"month","amount"}
  meta.json           {"next_id"}
  app.log
```

categories와 budgets는 작아서 전체를 읽는다. 재작성은 거래와 같은 원자 교체를 쓴다. 모두 UTF-8. `data/`는 `.gitignore`에 넣는다.

## 5. 구조

```
budget_app/
  __main__.py      진입점
  cli.py           argparse, input(), 출력, 종료 코드
  models.py        Transaction, Budget (frozen dataclass)
  validators.py    문자열 → 검증된 값
  storage.py       JSONL 양방향 리더, 원자 쓰기
  repositories.py  TransactionRepository, CategoryStore, BudgetStore
  services.py      TransactionService, CategoryService, BudgetService
  csv_service.py   CsvService
  backup.py        create_backup
  decorators.py    @handle_errors, @logged
  errors.py        AppError(message, hint)와 하위 클래스
  formatters.py    표 정렬
tests/
README.md
```

의존 방향은 `cli → services → repositories → storage` 한쪽이다. models, validators, errors는 어디서나 쓴다. 저장소는 업무 규칙을 모르고, 서비스는 `input()`과 `print()`를 쓰지 않는다.

## 6. 검증 규칙

| 값             | 규칙                                                                               |
| -------------- | ---------------------------------------------------------------------------------- |
| date           | `\d{4}-\d{2}-\d{2}` 확인 후 실제 날짜인지 검사 (`strptime`만 쓰면 `2024-1-5` 통과) |
| month          | `\d{4}-\d{2}`, 01~12                                                               |
| amount         | ASCII 숫자만, 0보다 큼 (`int()`만 쓰면 `1_000` 통과)                               |
| type           | income, expense                                                                    |
| category       | 앞뒤 공백 제거 후 등록 목록과 정확히 일치                                          |
| tags           | 쉼표 분리, 공백 제거, 빈 값과 중복 제거                                            |
| --limit, --top | 1 이상의 정수                                                                      |
| --from, --to   | from ≤ to                                                                          |

대화형 입력은 오류와 힌트를 보여 주고 그 항목을 다시 묻는다. 옵션 입력은 바로 종료한다.

## 7. 오류, 종료 코드, 로그

| 상황                                         | 종료 코드 |
| -------------------------------------------- | --------- |
| 정상 (검색 결과 없음, 데이터 없는 달 포함)   | 0         |
| 검증 실패, 없는 id, 파일 문제, 손상된 데이터 | 1         |
| 명령 사용법 오류                             | 2         |
| Ctrl+C, 입력 종료(EOF)                       | 130       |

- argparse 오류도 `[오류]`와 `[힌트]` 형식으로 맞춘다.
- `| head`로 출력이 끊겨도 스택트레이스를 내지 않는다.
- 예상 못 한 예외는 화면에 일반 메시지를, 상세 내용은 `app.log`에 남긴다.
- `@logged`는 명령 이름, 결과, 실행 시간을 기록한다. 메모 내용은 기록하지 않는다.

## 8. 함정과 대응

- `--data-dir`은 명령 앞뒤 모두에서 받는다. 공통 파서의 기본값을 `argparse.SUPPRESS`로 둔다.
- `--from`은 파이썬 예약어라 `dest="date_from"`을 지정한다.
- CSV는 `newline=""`로 열고, 읽을 때 `utf-8-sig`로 엑셀 BOM을 허용한다.
- `export --out`이 데이터 폴더 안을 가리키면 거부한다 (원본 덮어쓰기 방지). export도 원자적으로 쓴다.
- CSV 필수 헤더가 없으면 아무것도 저장하지 않고 실패한다.
- 메모의 줄바꿈은 목록 출력에서 공백으로 바꾼다.

## 9. 구현 단계

각 단계는 테스트(`python -m unittest`)와 `uvx ruff format`, `uvx ruff check`를 통과한 뒤 커밋한다.

| 단계 | 내용                                      | 완료 기준                                                                       |
| ---- | ----------------------------------------- | ------------------------------------------------------------------------------- |
| M1   | errors, models, validators                | 6장의 경계값 테스트                                                             |
| M2   | storage                                   | 블록 경계의 한글, 빈 파일, 마지막 개행 없음, 손상 줄, 교체 중 실패 시 원본 보존 |
| M3   | repositories, id                          | 과거 날짜 삽입 순서, id 재사용 없음, 10만 건 시간 측정                          |
| M4   | CLI 골격, 데코레이터, category, add, list | 모든 `--help`, 종료 코드, 로그                                                  |
| M5   | search, update, delete                    | 필터 조합, 없는 id                                                              |
| M6   | budget, summary                           | 데이터 없는 달, 예산 정확히 100%와 초과                                         |
| M7   | import, export                            | 왕복 일치, BOM, 잘못된 행, 헤더 누락                                            |
| M8   | 보너스, README, 설명 자료                 | 10장 점검표 전체                                                                |

보너스: 원자 저장은 설계에 포함된다. 표 정렬(한글 폭은 `unicodedata.east_asian_width`)과 `backup`은 M8에서 구현한다. 반복 내역은 저장 파일과 명령이 따로 필요하므로 필수 완료 후 결정한다.

M8의 설명 자료(`docs/EXPLAIN.md`)는 3장의 과제 목표 5개를 실제 코드 위치와 함께 정리한다.

## 10. 제출 전 점검표

- [x] 10개 기능 동작
- [x] 모든 명령과 하위 명령의 `--help`
- [x] 거래 파일을 `read()`, `readlines()`, `list()`로 통째로 올리는 코드 없음
- [x] transactions, categories, budgets 파일 분리
- [x] 어떤 입력에도 스택트레이스 없음, 오류 시 0이 아닌 종료 코드
- [x] Python 3.10에서 테스트 통과
- [x] 표준 라이브러리만 import
- [x] README: 실행 방법, 저장 위치와 형식, 명령 예시, CSV 스키마, 2장의 결정 사항
