"""사용자에게 원인과 해결 힌트를 함께 전달하는 예외."""


class AppError(Exception):
    """예상 가능한 오류. 스택트레이스 대신 message와 hint를 출력한다."""

    def __init__(self, message: str, hint: str) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class ValidationError(AppError):
    """입력값이 규칙에 맞지 않는다."""
