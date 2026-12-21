# 코드 설명

## 1. 읽는 순서

1. [`models.py`](../budget_app/domain/models.py): 거래가 어떤 모양인지
2. [`commands.py`](../budget_app/cli/commands.py)의 `add`, `list_transactions`
3. [`ledger.py`](../budget_app/services/ledger.py)의 `TransactionService`
4. [`repositories.py`](../budget_app/storage/repositories.py)의 `TransactionRepository`
5. [`jsonl.py`](../budget_app/storage/jsonl.py)
6. [`decorators.py`](../budget_app/decorators.py)

## 2. `add` 하나가 저장되기까지

| 순서 | 위치                             | 하는 일                                       |
| ---- | -------------------------------- | --------------------------------------------- |
| 1    | `__main__.py` → `parser.main`    | 명령행을 해석해 `add`를 고름                  |
| 2    | `parser.run`                     | 로그를 준비하고 `App`(저장소와 서비스)을 만듦 |
| 3    | `commands.add`                   | `ask`로 값을 하나씩 받고, 틀리면 다시 물음    |
| 4    | `TransactionService.add`         | 등록된 카테고리인지 확인                      |
| 5    | `TransactionRepository.add_many` | 번호를 발급해 `Transaction`을 만듦            |
| 6    | `TransactionRepository._save`    | 기존 거래 뒤에 새 거래를 붙여 다시 씀         |
| 7    | `jsonl.write_jsonl`              | 임시 파일에 쓰고 원본과 교체                  |

계층은 `parser → commands → services → repositories → jsonl` 한 방향입니다. 아래 계층은 위를 모릅니다.

폴더도 계층을 따릅니다. `cli/`(`parser`, `commands`, `formatters`), `services/`(`ledger`, `csv_service`), `storage/`(`repositories`, `jsonl`), 그리고 여러 계층이 함께 쓰는 `domain/`(`models`, `validators`)입니다. 예외 클래스(`errors.py`)와 데코레이터(`decorators.py`)는 `budget_app` 바로 아래에 있습니다. 스프링에 빗대면 `cli`는 controller, `services`는 service, `storage`는 repository, `domain`은 domain에 해당합니다.

| 계층           | 아는 것                                | 모르는 것            |
| -------------- | -------------------------------------- | -------------------- |
| `commands`     | 입력, 출력, 종료 코드                  | 파일 구조            |
| `services`     | "사용 중 카테고리는 못 지움" 같은 규칙 | `input()`, `print()` |
| `repositories` | 파일 이름, id                          | 업무 규칙            |
| `jsonl`        | 한 줄에 JSON 하나                      | 거래가 무엇인지      |

`csv_service.py`는 서비스 계층이지만 CSV 파일은 직접 읽고 씁니다. CSV는 저장소가 아니라 외부와 주고받는 형식이기 때문입니다.

## 3. 제너레이터 (`yield`)

`return`은 값을 주고 함수를 끝냅니다. `yield`는 값을 주고 **그 자리에서 멈췄다가**, 다음 값을 달라고 하면 이어서 실행합니다.

```python
def numbers():
    yield 1  # 첫 요청에서 여기까지 실행
    yield 2  # 다음 요청에서 여기까지 실행
```

[`read_jsonl`](../budget_app/storage/jsonl.py)은 파일을 한 줄 읽고 `yield`합니다. 그래서 파일이 아무리 커도 메모리에는 지금 처리하는 한 줄만 있습니다. 반대로 `file.readlines()`는 모든 줄을 메모리에 올립니다.

```
read_jsonl → TransactionRepository.iter_all → 조건 검사, 합산
```

거래가 한 건씩 흘러갑니다. 받는 쪽이 무엇을 들고 있느냐에 따라 메모리 사용량이 정해집니다.

| 명령      | 메모리에 남는 것                    |
| --------- | ----------------------------------- |
| `list`    | `nlargest`가 고른 `--limit`건       |
| `summary` | 합계와 카테고리별 합계              |
| `search`  | 조건에 맞는 거래 전부 (정렬에 필요) |

카테고리와 예산 파일은 작아서 전체를 읽습니다.

## 4. 데코레이터

함수를 받아 **앞뒤에 일을 덧붙인 새 함수**를 돌려주는 함수입니다. `@logged`를 붙인 것은 `add = logged(add)`와 같습니다.

```python
def logged(func):
    def wrapper(*args, **kwargs):  # 어떤 인자든 받아서
        started = time.perf_counter()
        try:
            return func(*args, **kwargs)  # 원래 함수에 그대로 전달
        finally:
            ...  # 성공하든 실패하든 시간을 기록

    return wrapper
```

- `logged`: 명령 이름, 결과, 실행 시간을 `app.log`에 기록합니다. 각 명령에 붙습니다.
- `handle_errors`: 예외를 `[오류]`, `[힌트]`와 종료 코드로 바꿉니다. `parser.run` 한 곳에 붙습니다.

데코레이터가 없으면 명령마다 `try`와 시간 측정을 반복해야 합니다. `functools.wraps`는 원래 함수 이름을 유지해 로그에 `add`가 찍히게 합니다.

## 5. 안전하게 저장하기

원본을 직접 열어 덮어쓰면 도중에 실패할 때 반쯤 쓴 파일이 남습니다. [`write_jsonl`](../budget_app/storage/jsonl.py)은 다음 순서로 씁니다.

1. 같은 폴더의 임시 파일(`.tmp`)에 모두 씁니다.
2. `temp.replace(path)`로 원본과 한 번에 바꿉니다.

2번 전에 실패하면 원본이 그대로입니다. 임시 파일은 남을 수 있고, 다음 저장 때 덮어씁니다.

## 6. 최신순 만들기

거래 파일은 **입력한 순서**로 저장하고, 조회할 때 `(날짜, id 번호)` 순으로 정렬합니다. 이 값이 `Transaction.sort_key`입니다.

- `list`: [`heapq.nlargest(limit, 거래들)`](../budget_app/services/ledger.py)는 한 건씩 받으면서 가장 큰 `limit`건만 남깁니다.
- `search`: 조건에 맞는 것만 거른 뒤 `sorted(..., reverse=True)`로 정렬합니다.

add, update, delete, import는 [저장소](../budget_app/storage/repositories.py)의 `_save` 하나로 파일을 다시 씁니다. `itertools.chain`은 기존 거래 뒤에 새 거래를 이어 붙입니다.

## 7. 타입 힌트

`def find(self, transaction_id: str) -> Transaction | None`은 "문자열을 받아 거래를 주거나, 없으면 `None`"이라는 약속입니다.

- 호출하는 쪽이 `None`을 처리해야 한다는 것이 보입니다.
- 거래를 `dict`가 아니라 `Transaction`으로 다뤄, 어떤 필드가 어떤 타입인지 바로 보입니다.
- 편집기가 자동 완성과 오류 표시를 해 줍니다.

타입 힌트는 실행 중에 검사하지 않습니다. 그래서 사용자 입력과 CSV 값은 [`validators.py`](../budget_app/domain/validators.py)가 검사합니다. 저장 파일은 프로그램이 검사한 값만 쓰므로, 읽을 때는 JSON 형식과 필드 구성만 확인합니다.

`T`(`ask`에서 사용)는 "넘긴 함수가 돌려주는 타입이 곧 결과 타입"이라는 뜻입니다. `parse_amount`를 넘기면 `int`가 됩니다.

## 8. 자주 나오는 문법

| 문법                         | 뜻                                                           |
| ---------------------------- | ------------------------------------------------------------ |
| `@dataclass(frozen=True)`    | 필드만 적으면 생성자를 만들어 주고, 만든 뒤에는 값을 못 바꿈 |
| `@property`                  | `tx.sort_key`처럼 괄호 없이 부르는 메서드                    |
| `@classmethod`               | 객체 없이 `Transaction.from_record(...)`로 부르는 생성 함수  |
| `[x for x in items if 조건]` | 조건에 맞는 것만 모은 리스트                                 |
| `(x for x in items)`         | 같은 모양이지만 하나씩 만드는 제너레이터                     |
| `lambda tx: tx.sort_key`     | 이름 없는 짧은 함수                                          |
| `*args, **kwargs`            | 개수와 이름에 상관없이 인자를 받음                           |
| `raise X from None`          | 원래 오류를 감추고 `X`를 던짐                                |

## 9. 예상 질문

**왜 JSONL인가?** 한 줄이 객체 하나라 한 줄씩 읽을 수 있고, 태그 목록을 그대로 저장합니다.

**add할 때마다 전체를 다시 쓰면 느리지 않나?** 거래가 많을수록 느려집니다. 파일 끝에 덧붙이면 빠르지만, 도중에 실패할 때 반쯤 쓴 줄이 남을 수 있어 임시 파일에 전체를 쓴 뒤 교체합니다.

**파일을 정렬해 두지 않으면 조회가 느리지 않나?** `list`와 `search`는 파일을 끝까지 읽으므로 거래가 많을수록 느려집니다. 저장할 때 정렬해 두는 방식보다 코드가 단순해서 골랐습니다.

**삭제한 id는 다시 쓰이나?** 아닙니다. 다음 번호를 `meta.json`에 저장합니다.

**서비스는 왜 `print`를 안 하나?** 규칙과 화면을 나누면 화면 문구를 바꿔도 규칙은 그대로이고, 다른 화면에서도 같은 규칙을 쓸 수 있습니다.

**사용 중인 카테고리를 지우면?** 거래 파일을 한 줄씩 읽어 사용 건수를 세고, 1건 이상이면 막습니다.

**왜 폴더를 나눴나?** 폴더 이름만 보고 계층을 알 수 있게 하기 위해서입니다. 대신 `..`으로 시작하는 import가 늘었습니다.
