# budget_app: 콘솔 용돈 기입장

수입과 지출을 JSONL 파일에 저장하고 조회, 검색, 요약, CSV 입출력을 하는 콘솔 프로그램입니다.

## 실행 방법

Python 3.10 이상만 있으면 됩니다. 설치할 패키지는 없습니다. 저장소 최상위 폴더에서 실행합니다.

```bash
python -m budget_app <command> [options]
python -m budget_app --help
python -m budget_app <command> --help
```

`python`이 3.10 미만이라면 `python3.10`처럼 버전을 지정하거나, `uv venv --python 3.10`으로 가상환경을 만들어 `.venv/bin/python`을 사용합니다.

## 주요 명령

```bash
# 거래 추가 (대화형: 날짜, 타입, 카테고리, 금액, 메모, 태그)
python -m budget_app add

# 목록과 검색 (최신순)
python -m budget_app list --limit 3
python -m budget_app search --from 2024-01-01 --to 2024-01-31 --type expense
python -m budget_app search --category food --q 점심 --tag meal

# 수정과 삭제
python -m budget_app update --id TX-000001 --amount 18000 --memo "저녁"
python -m budget_app delete --id TX-000001

# "-"로 시작하는 값은 "="로 붙여 씁니다
python -m budget_app update --id TX-000001 --memo=-할인

# 예산과 월별 요약
python -m budget_app budget set --month 2024-01 --amount 500000
python -m budget_app budget show --month 2024-01
python -m budget_app summary --month 2024-01 --top 3

# 카테고리 (--name을 생략하면 대화형)
python -m budget_app category list
python -m budget_app category add --name hobby
python -m budget_app category remove --name hobby

# CSV 입출력과 백업
python -m budget_app export --out export.csv --month 2024-01
python -m budget_app export --out export.csv --from 2024-01-01 --to 2024-03-31
python -m budget_app import --from export.csv
python -m budget_app backup
```

출력 예시:

```
TX-000001 | 2024-01-15 | expense | food      |      15000 | 점심 #meal
TX-000002 | 2024-01-10 | income  | salary    |    3000000 |
```

## 저장 위치와 형식

기본 폴더는 현재 위치의 `./data`이며 `--data-dir <폴더>`로 바꿉니다. 이 옵션은 명령 앞뒤 어디에 두어도 됩니다. 폴더와 파일은 처음 실행할 때 자동으로 만듭니다. 모두 UTF-8이고, JSONL은 한 줄에 JSON 객체 하나입니다.

| 파일 | 내용 | 한 줄의 형태 |
| --- | --- | --- |
| `transactions.jsonl` | 거래 | `{"id":"TX-000001","type":"expense","date":"2024-01-15","amount":15000,"category":"food","memo":"점심","tags":["meal"]}` |
| `categories.jsonl` | 카테고리 | `{"name":"food"}` |
| `budgets.jsonl` | 월 예산 | `{"month":"2024-01","amount":500000}` |
| `meta.json` | 다음 거래 번호 | `{"next_id":2}` |
| `app.log` | 명령, 결과, 실행 시간 | 메모 내용은 기록하지 않음 |
| `backups/` | `backup` 명령의 결과 | 위 데이터 파일을 묶은 `backup-YYYYMMDD-HHMMSS.zip` |

복구하려면 백업 zip을 데이터 폴더에 풀어 덮어씁니다.

`transactions.jsonl`은 항상 최신순(날짜, id 번호 내림차순)으로 저장합니다. 직접 고쳐서 순서가 어긋나거나 형식이 깨지면 프로그램은 그 줄을 알려 주고 중단합니다. 건너뛰면 다음 저장 때 그 줄이 사라지기 때문입니다.

## CSV 스키마 (import / export)

UTF-8, 첫 줄은 머리글입니다. 읽을 때는 BOM이 있어도 됩니다.

| column | required | 설명 |
| --- | --- | --- |
| date | Y | YYYY-MM-DD |
| type | Y | income / expense |
| category | Y | 등록된 카테고리 |
| amount | Y | 양의 정수 |
| memo | N | 문자열 |
| tags | N | 쉼표(,) 구분 문자열 |

```csv
date,type,category,amount,memo,tags
2024-01-15,expense,food,15000,점심,"meal,work"
```

- 잘못된 행은 건너뛰고 행 번호(머리글이 1행)와 사유를 출력합니다. 나머지는 저장하며 종료 코드는 0입니다.
- 필수 열이 없거나, UTF-8이 아니거나, 따옴표가 깨진 파일은 아무것도 저장하지 않고 실패합니다.
- id 열이 없으므로 중복을 검사하지 않습니다. 같은 파일을 두 번 가져오면 두 번 저장됩니다.
- export는 최신순이며 데이터 폴더에는 만들 수 없습니다. `--month`와 `--from`/`--to`를 함께 주면 겹치는 기간만 내보냅니다.

## 동작 규칙

| 항목 | 규칙 |
| --- | --- |
| 최신순 | 거래 날짜 내림차순, 같은 날짜는 id 내림차순 |
| 기본 카테고리 | 카테고리 파일이 없거나 비면 `food, transport, rent, salary, etc` 생성 |
| 카테고리 삭제 | 사용 중이면 차단하고 사용 건수를 알림. 마지막 1개도 차단 |
| update | 옵션 방식. 하나 이상 지정. `--memo ""`, `--tags ""`는 비우기 |
| delete | 확인 질문 없이 삭제. 삭제한 id는 다시 쓰지 않음 |
| list 기본값 | 20건 |
| summary 기본값 | TOP 3, 금액이 같으면 이름순 |
| 검색 | `--q`는 메모 부분 일치(대소문자 무시), `--tag`는 정확히 일치 |

## 오류와 종료 코드

오류는 스택트레이스 없이 `[오류] 원인`과 `[힌트] 해결 방법`으로 출력합니다.

| 종료 코드 | 상황 |
| --- | --- |
| 0 | 정상 (검색 결과 없음, 데이터 없는 달 포함) |
| 1 | 입력값 오류, 없는 id, 파일 문제, 손상된 데이터 |
| 2 | 명령 사용법 오류 |
| 130 | Ctrl+C 또는 입력 종료 |

## 제한 사항

- 여러 프로세스가 동시에 쓰는 상황은 지원하지 않습니다.
- add, update, delete, import는 거래 파일 전체를 다시 씁니다(10만 건에서 약 1초).
- import는 CSV의 유효한 행을 메모리에 모은 뒤 한 번에 저장합니다.
- 저장 중 프로세스가 강제 종료되면 데이터 폴더에 `.tmp` 파일이 남을 수 있습니다. 원본에는 영향이 없으며 지워도 됩니다.

## 구조와 테스트

```
budget_app/
  cli.py           명령과 옵션 정의
  commands.py      명령별 입력, 검증, 출력
  services.py      거래, 카테고리, 예산의 업무 규칙
  csv_service.py   CSV import/export
  backup.py        백업
  repositories.py  저장 파일별 저장소
  storage.py       JSONL 한 줄씩 읽기와 원자적 쓰기
  models.py        dataclass
  validators.py    입력 검증
  formatters.py    표 정렬
  decorators.py    예외 처리, 실행 로그
  errors.py        예외 클래스
```

```bash
python -m unittest
uvx ruff format --check . && uvx ruff check .   # 개발용 (uv 필요)
```

설계 결정은 [docs/DESIGN.md](docs/DESIGN.md), 코드 설명은 [docs/EXPLAIN.md](docs/EXPLAIN.md)에 있습니다.
