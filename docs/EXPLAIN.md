# 코드 설명

## 1. 읽는 순서

1. [`models.py`](../budget_app/domain/models.py): 거래가 어떤 모양인지
2. [`commands.py`](../budget_app/cli/commands.py)의 `add`, `list_transactions`
3. [`ledger.py`](../budget_app/services/ledger.py)의 `TransactionService`
4. [`repositories.py`](../budget_app/storage/repositories.py)의 `TransactionRepository`
5. [`jsonl.py`](../budget_app/storage/jsonl.py)
6. [`decorators.py`](../budget_app/decorators.py)

## 2. `add` 하나가 저장되기까지

| 순서 | 위치                                 | 하는 일                                       |
| ---- | ------------------------------------ | --------------------------------------------- |
| 1    | `__main__.py` → `parser.main`        | 명령행을 해석해 `add`를 고름                  |
| 2    | `parser.run`                         | 로그를 준비하고 `App`(저장소와 서비스)을 만듦 |
| 3    | `commands.add`                       | `ask`로 값을 하나씩 받고, 틀리면 다시 물음    |
| 4    | `TransactionService.add`             | 등록된 카테고리인지 확인                      |
| 5    | `TransactionRepository.add_many`     | 번호를 발급해 `Transaction`을 만듦            |
| 6    | `TransactionRepository.rewrite`      | 기존 거래와 새 거래를 최신순으로 합침         |
| 7    | `jsonl.write_jsonl` → `atomic_write` | 임시 파일에 쓰고 원본과 교체                  |

계층은 `cli → commands → services → repositories → jsonl` 한 방향입니다. 아래 계층은 위를 모릅니다.

폴더도 계층을 따릅니다. `cli/`(`parser`, `commands`, `formatters`), `services/`(`ledger`, `csv_service`, `backup`), `storage/`(`repositories`, `jsonl`), 그리고 여러 계층이 함께 쓰는 `domain/`(`models`, `validators`)입니다. 예외 클래스(`errors.py`)와 데코레이터(`decorators.py`)는 `budget_app` 바로 아래에 있습니다. 스프링에 빗대면 `cli`는 controller, `services`는 service, `storage`는 repository, `domain`은 domain에 해당합니다.

| 계층           | 아는 것                                | 모르는 것            |
| -------------- | -------------------------------------- | -------------------- |
| `commands`     | 입력, 출력, 종료 코드                  | 파일 구조            |
| `services`     | "사용 중 카테고리는 못 지움" 같은 규칙 | `input()`, `print()` |
| `repositories` | 파일 이름, 정렬 순서, id               | 업무 규칙            |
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
read_jsonl → iter_newest_first → TransactionService.search → 화면 출력
```

네 단계가 연결되어 거래 하나가 화면까지 간 뒤에 다음 줄을 읽습니다. `list --limit 20`은 `itertools.islice`로 20개만 요청하므로 20줄만 읽습니다.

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

## 5. 원자적 저장

원본을 직접 열어 덮어쓰면 도중에 실패할 때 반쯤 쓴 파일이 남습니다. [`atomic_write`](../budget_app/storage/jsonl.py)는 다음 순서로 씁니다.

1. 같은 폴더에 임시 파일을 만들어 씁니다.
2. `flush`, `fsync`로 디스크에 내립니다.
3. `os.replace`로 원본과 한 번에 바꿉니다.

3번 전에 실패하면 원본이 그대로입니다.

`@contextmanager`는 함수를 `with`에서 쓸 수 있게 합니다. `yield` 앞은 `with`에 들어갈 때, 뒤는 블록이 끝날 때 실행됩니다. 블록에서 예외가 나면 `yield` 뒤를 건너뛰고 `finally`에서 임시 파일만 지웁니다.

## 6. 정렬 위치에 끼워 넣기

add, update, delete, import는 모두 [`rewrite`](../budget_app/storage/repositories.py) 하나를 씁니다. "뺄 id"를 거르고, "넣을 거래"를 `heapq.merge`로 합칩니다. `merge`는 이미 정렬된 두 줄을 앞에서부터 비교하며 큰 쪽을 먼저 내보냅니다(`reverse=True`). 전체를 다시 정렬하지 않아 메모리에 모을 필요가 없습니다.

## 7. 타입 힌트

`def find(self, transaction_id: str) -> Transaction | None`은 "문자열을 받아 거래를 주거나, 없으면 `None`"이라는 약속입니다.

- 호출하는 쪽이 `None`을 처리해야 한다는 것이 보입니다.
- `NewTransaction`(id 없음)과 `Transaction`(id 있음)을 나눠, 저장 전과 후를 헷갈리지 않습니다.
- 편집기가 자동 완성과 오류 표시를 해 줍니다.

타입 힌트는 실행 중에 검사하지 않습니다. 그래서 입력값은 [`validators.py`](../budget_app/domain/validators.py)가, 파일의 값은 `from_record`가 따로 검사합니다.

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

**add할 때마다 전체를 다시 쓰면 느리지 않나?** 10만 건에서 약 1초입니다. 대신 조회할 때 정렬이 필요 없습니다.

**파일이 최신순이 아니게 되면?** 읽다가 순서가 어긋난 줄을 만나면 오류를 내고 중단합니다.

**삭제한 id는 다시 쓰이나?** 아닙니다. 다음 번호를 `meta.json`에 저장합니다.

**서비스는 왜 `print`를 안 하나?** 규칙과 화면을 나누면 화면 문구를 바꿔도 규칙은 그대로이고, 따로 시험할 수 있습니다.

**사용 중인 카테고리를 지우면?** 거래 파일을 한 줄씩 읽어 사용 건수를 세고, 1건 이상이면 막습니다.

**왜 폴더를 나눴나?** 폴더 이름만 보고 계층을 알 수 있게 하기 위해서입니다. 대신 `..`으로 시작하는 import가 늘었습니다.
