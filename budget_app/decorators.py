"""공통 관심사: 예외를 종료 코드로 바꾸기, 실행 로그와 시간 측정."""

import functools
import logging
import os
import sys
import time
from collections.abc import Callable

from .errors import AppError

logger = logging.getLogger("budget_app")
# 로그 파일을 열기 전에 실패해도 화면에 스택트레이스가 찍히지 않게 한다.
logger.addHandler(logging.NullHandler())

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_INTERRUPTED = 130


def print_error(message: str, hint: str) -> None:
    print(f"[오류] {message}", file=sys.stderr)
    print(f"[힌트] {hint}", file=sys.stderr)


def handle_errors(func: Callable[..., int]) -> Callable[..., int]:
    """어떤 예외도 스택트레이스 없이 메시지와 종료 코드로 바꾼다."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs) -> int:
        try:
            code = func(*args, **kwargs)
            sys.stdout.flush()
            return code
        except AppError as error:
            print_error(error.message, error.hint)
            return EXIT_ERROR
        except (KeyboardInterrupt, EOFError):
            print("\n[중단] 입력이 중단되었습니다.", file=sys.stderr)
            return EXIT_INTERRUPTED
        except BrokenPipeError:
            # `list | head`처럼 읽는 쪽이 먼저 닫힌 경우. 종료할 때 남은 출력을
            # 내보내다 다시 오류가 나지 않도록 표준 출력을 빈 곳으로 돌린다.
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            return EXIT_OK
        except OSError as error:
            logger.exception("파일 오류")
            print_error(
                f"파일을 처리할 수 없습니다: {error.filename or error.strerror}",
                f"경로와 권한, 디스크 공간을 확인해 주세요. ({error.strerror})",
            )
            return EXIT_ERROR
        except Exception:
            logger.exception("예상하지 못한 오류")
            print_error(
                "예상하지 못한 오류가 발생했습니다.",
                "데이터 폴더의 app.log를 확인해 주세요.",
            )
            return EXIT_ERROR

    return wrapper


def logged(func: Callable[..., int]) -> Callable[..., int]:
    """명령 이름, 결과, 실행 시간을 기록한다. 입력 내용은 남기지 않는다."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs) -> int:
        started = time.perf_counter()
        outcome = "ok"
        try:
            return func(*args, **kwargs)
        except BaseException as error:
            outcome = type(error).__name__
            raise
        finally:
            elapsed = (time.perf_counter() - started) * 1000
            logger.info("%s result=%s %.1fms", func.__name__, outcome, elapsed)

    return wrapper
