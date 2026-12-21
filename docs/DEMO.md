# 시연 시나리오

위에서부터 순서대로 복사해 붙여넣습니다. 전체 흐름은 준비 → 추가 → 일괄 등록 → 조회 → 수정과 삭제 → 카테고리 → 예산과 요약 → CSV와 백업 → 오류 처리 → 코드 설명입니다.

## 0. 준비

임시 폴더에서 실행하므로 `./data`가 항상 빈 상태에서 시작하고 저장소에는 파일이 생기지 않습니다. 다시 시연할 때도 이 블록부터 실행합니다.

```bash
cd ~/Desktop/github/Codyssey/Codyssey-B2-1
source .venv/bin/activate
export PYTHONPATH="$PWD"
cd "$(mktemp -d)"
python --version
python -m budget_app --help
```

보여 줄 것: Python 3.10, 명령 목록.

## 1. 거래 추가 (대화형)

```bash
python -m budget_app add
```

질문이 나오면 아래 값을 입력합니다. `abc`와 `-1`은 일부러 틀린 값입니다.

| 질문     | 입력                 |
| -------- | -------------------- |
| 날짜     | `abc` → `2024-01-15` |
| 타입     | `expense`            |
| 카테고리 | `food`               |
| 금액     | `-1` → `15000`       |
| 메모     | `점심`               |
| 태그     | `meal,work`          |

```bash
python -m budget_app add
```

| 질문     | 입력         |
| -------- | ------------ |
| 날짜     | `2024-01-10` |
| 타입     | `income`     |
| 카테고리 | `salary`     |
| 금액     | `3000000`    |
| 메모     | (엔터)       |
| 태그     | (엔터)       |

저장된 파일을 보여 줍니다. 한 줄이 거래 하나이고 최신순입니다.

```bash
ls data
cat data/transactions.jsonl
```

## 2. CSV 일괄 등록

마지막 행은 날짜가 틀려 건너뜁니다.

```bash
cat > sample.csv <<'EOF'
date,type,category,amount,memo,tags
2024-01-20,expense,transport,1400,버스,commute
2024-01-25,expense,rent,500000,월세,
2024-02-03,expense,food,9000,저녁,meal
2024-13-01,expense,food,100,잘못된 날짜,
EOF
python -m budget_app import --from sample.csv
```

보여 줄 것: `[건너뜀] 5행`, `imported=3, skipped=1`.

## 3. 목록과 검색

```bash
python -m budget_app list
python -m budget_app list --limit 2
python -m budget_app search --from 2024-01-01 --to 2024-01-31 --type expense
python -m budget_app search --category food --tag meal
python -m budget_app search --q 버스
```

설명: 파일이 최신순이라 `list --limit 2`는 앞의 두 줄만 읽고 끝납니다.

## 4. 수정과 삭제

`TX-000001`은 1번에서 처음 추가한 점심 거래입니다.

```bash
python -m budget_app update --id TX-000001 --amount 18000 --memo "회식"
python -m budget_app list
python -m budget_app delete --id TX-000001
python -m budget_app list
```

## 5. 카테고리

```bash
python -m budget_app category add --name hobby
python -m budget_app category list
python -m budget_app category remove --name hobby
python -m budget_app category remove --name rent
```

보여 줄 것: 마지막 명령은 사용 중이라 차단됩니다.

## 6. 예산과 월별 요약

```bash
python -m budget_app budget set --month 2024-01 --amount 600000
python -m budget_app summary --month 2024-01
python -m budget_app budget set --month 2024-01 --amount 400000
python -m budget_app budget show --month 2024-01
python -m budget_app summary --month 2024-01 --top 1
python -m budget_app summary --month 2023-12
```

보여 줄 것: 사용률, 예산 초과 경고, `데이터 없음`.

## 7. CSV 내보내기와 백업

```bash
python -m budget_app export --out january.csv --month 2024-01
cat january.csv
python -m budget_app backup
ls data/backups
```

## 8. 오류 처리와 종료 코드

```bash
python -m budget_app delete --id TX-999999
echo $?
python -m budget_app export --out all.csv
echo $?
python -m budget_app list --limit 0
echo $?
python -m budget_app unknown
echo $?
```

보여 줄 것: 스택트레이스 없이 `[오류]`와 `[힌트]`가 나오고, 종료 코드는 차례로 1, 1, 1, 2입니다.

실행 기록도 보여 줍니다.

```bash
tail -5 data/app.log
```

## 9. 코드 설명

저장소로 돌아갑니다.

```bash
cd "$PYTHONPATH"
grep -n "yield" budget_app/storage/jsonl.py budget_app/storage/repositories.py budget_app/services/ledger.py
grep -rn -E "@(logged|handle_errors)" budget_app
python -m unittest
```

| 주제        | 열 파일과 함수                                                               | 한 문장 설명                                                 |
| ----------- | ---------------------------------------------------------------------------- | ------------------------------------------------------------ |
| 계층        | `cli/commands.py`의 `add` → `services/ledger.py` → `storage/repositories.py` | 입출력, 업무 규칙, 파일 저장을 나눴습니다                    |
| 제너레이터  | `storage/jsonl.py`의 `read_jsonl`                                            | 한 줄씩 읽어 넘겨서 파일이 커도 메모리가 늘지 않습니다       |
| 데코레이터  | `decorators.py`의 `handle_errors`, `logged`                                  | 예외 처리와 실행 기록을 명령마다 반복하지 않습니다           |
| 타입 힌트   | `storage/repositories.py`의 `find`                                           | `Transaction \| None`이라 없는 경우를 처리해야 함이 보입니다 |
| 원자적 저장 | `storage/jsonl.py`의 `atomic_write`                                          | 임시 파일에 다 쓴 뒤 한 번에 교체합니다                      |

더 자세한 설명과 예상 질문은 [EXPLAIN.md](EXPLAIN.md)에 있습니다.
