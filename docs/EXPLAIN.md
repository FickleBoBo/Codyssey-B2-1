# 과제 목표별 설명

과제 목표 5개를 이 저장소의 코드로 설명합니다.

## 1. 파일 저장과 CRUD, 검색, 요약, 입출력

거래, 카테고리, 예산을 각각 JSONL 파일에 저장합니다. JSONL은 한 줄이 객체 하나라 한 줄씩 읽을 수 있고, 태그 목록을 그대로 표현합니다. CSV는 외부와 주고받는 용도로만 씁니다.

파일은 중간의 한 줄만 고칠 수 없으므로 add, update, delete, import를 모두 [`TransactionRepository.rewrite`](../budget_app/repositories.py) 하나로 처리합니다. "뺄 id"를 거르고 "넣을 거래"를 `heapq.merge`로 정렬 위치에 끼워 다시 씁니다.

쓰기는 [`atomic_write`](../budget_app/storage.py)를 거칩니다.

1. 같은 폴더에 임시 파일을 만들어 씁니다.
2. `flush`와 `fsync`로 디스크에 내립니다.
3. `os.replace`로 원본과 바꿉니다.

원본을 직접 열어 덮어쓰면 도중에 실패할 때 반쯤 쓴 파일이 남습니다. 이 방식에서는 3번 전에 실패하면 원본이 그대로이고, 3번은 나뉘지 않는 연산이라 중간 상태가 없습니다. 같은 폴더에 만드는 이유는 다른 파일시스템 사이에서는 `os.replace`가 원자적이지 않기 때문입니다.

## 2. 계층별 책임

```
cli → services → repositories → storage
```

| 계층 | 아는 것 | 모르는 것 |
| --- | --- | --- |
| [`models.py`](../budget_app/models.py) | 데이터의 형태 | 파일, 화면 |
| [`storage.py`](../budget_app/storage.py) | 줄 단위 JSON, 원자적 쓰기 | 거래가 무엇인지 |
| [`repositories.py`](../budget_app/repositories.py) | 파일 이름, 정렬 불변식, id 발급 | "사용 중이면 삭제 불가" 같은 규칙 |
| [`services.py`](../budget_app/services.py) | 업무 규칙 | `input()`, `print()` |
| [`cli.py`](../budget_app/cli.py) | 옵션, 입력, 출력, 종료 코드 | 파일 구조 |

[`csv_service.py`](../budget_app/csv_service.py)는 서비스 계층이지만 CSV 파일을 직접 읽고 씁니다. CSV는 저장소가 아니라 외부와 주고받는 형식이기 때문입니다. [`backup.py`](../budget_app/backup.py)는 업무 규칙 없이 데이터 파일을 묶기만 해서 CLI가 바로 호출합니다.

예를 들어 저장 포맷을 바꾸면 `storage.py`와 `repositories.py`만, 문구를 바꾸면 `cli.py`와 `formatters.py`만 고치면 됩니다. 서비스가 `print()`를 쓰지 않으므로 화면 없이 시험할 수 있습니다.

## 3. yield 제너레이터 스트리밍

[`read_jsonl`](../budget_app/storage.py)은 한 줄을 읽어 `yield`하고 멈춥니다. 호출한 쪽이 다음 값을 요청해야 다음 줄을 읽습니다. 따라서 메모리에는 파일 크기와 관계없이 현재 처리 중인 줄만 있습니다.

```
read_jsonl → TransactionRepository._ordered → TransactionService.search → cli 출력
```

각 단계가 제너레이터라 거래 하나가 파일에서 화면까지 간 뒤 다음 거래를 읽습니다.

최신순 조회는 [`_lines_backward`](../budget_app/storage.py)가 파일 끝에서 8KB 블록씩 읽어 줄을 거꾸로 넘깁니다. 한글은 3바이트라 블록 경계에서 잘릴 수 있으므로, 바이트 상태에서 개행으로 나누고 완성된 줄만 디코딩합니다. 블록 앞쪽의 미완성 조각은 다음 블록에 붙입니다.

파일을 항상 정렬해 두었기 때문에 다음이 가능합니다.

- `list --limit 20`은 끝의 20줄만 읽습니다 (`itertools.islice`).
- `search --from`은 시작 날짜보다 과거가 나오면 읽기를 멈춥니다.
- 정렬하려고 결과를 모을 필요가 없습니다.

대가는 쓰기마다 전체를 다시 쓰는 것입니다. 10만 건(13.3MB)에서 측정한 값은 add 1.0초, 최신 20건 0.1ms, 전체 스캔 0.36초, 메모리 최고치 약 35KiB입니다. 가계부는 쓰기보다 조회가 잦고 규모가 작아 이쪽을 골랐습니다.

예외가 두 곳 있습니다. 카테고리와 예산 파일은 작아서 전체를 읽고, import는 한 번의 교체로 저장하려고 유효한 CSV 행을 모읍니다.

## 4. 데코레이터로 공통 관심사 분리

[`decorators.py`](../budget_app/decorators.py)에 두 개가 있습니다.

- `handle_errors`: 예외를 `[오류]`, `[힌트]` 메시지와 종료 코드로 바꿉니다. 진입점 `cli.run` 하나에 적용합니다.
- `logged`: 명령 이름, 결과, 실행 시간을 `app.log`에 남깁니다. 각 명령 함수에 적용합니다.

데코레이터가 없으면 명령 함수마다 같은 `try/except`와 시간 측정 코드를 반복해야 합니다. 지금은 명령 함수가 정상 흐름만 담고, 오류는 `raise`만 합니다.

`logged`는 예외를 기록한 뒤 다시 던지고, 바깥의 `handle_errors`가 처리합니다. `functools.wraps`는 원래 함수 이름을 유지해 로그에 `add`, `search`가 찍히게 합니다. `ParamSpec`은 감싼 뒤에도 원래 함수의 인자 타입이 유지되게 합니다.

## 5. 타입 힌트의 이점

**받는 값이 검증을 마쳤다는 계약.** `TransactionService.add(new: NewTransaction) -> Transaction`은 문자열 dict가 아니라 검증된 객체를 받고, id가 있는 객체를 돌려줍니다. id가 없는 상태(`NewTransaction`)와 있는 상태(`Transaction`)를 다른 타입으로 나눠, 저장 전의 값을 저장된 거래처럼 쓰면 편집기가 알려 줍니다.

**"없음"이 보입니다.** `find(...) -> Transaction | None`을 보면 호출하는 쪽이 `None`을 처리해야 한다는 것을 알 수 있습니다. `TransactionChanges`의 `str | None`은 "`None`이면 안 바꿈, `""`이면 비움"을 구분합니다.

**제네릭.** `ask(label: str, parse: Callable[[str], T]) -> T`는 `parse_amount`를 넘기면 결과가 `int`, `parse_tags`를 넘기면 `tuple[str, ...]`임을 표현합니다.

타입 힌트는 실행 중에 값을 검사하지 않습니다. 그래서 외부에서 들어오는 값은 [`validators.py`](../budget_app/validators.py)가, 파일에서 읽는 값은 `from_record`가 따로 검사합니다.
