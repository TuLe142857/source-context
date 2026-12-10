"""Application exceptions."""

from .error_code import ErrorCode


class AppException(Exception):
    """Base exception for expected application-level failures."""

    def __init__(
        self,
        error_code: ErrorCode = ErrorCode.UNKNOWN_ERROR,
        message: str | None = None,
    ) -> None:
        self.__error_code = error_code
        if message is not None:
            self.__message = message
        else:
            self.__message = error_code.name.lower().replace("_", " ").capitalize()

        super().__init__(message)

    @property
    def error_code(self) -> ErrorCode:
        return self.__error_code

    @property
    def message(self) -> str | None:
        return self.__message
