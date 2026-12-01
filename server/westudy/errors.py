"""接口错误统一成 {code, message}。"""

from __future__ import annotations

from pydantic import BaseModel


class ErrorBody(BaseModel):
    code: str
    message: str


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def invalid(code: str, message: str) -> ApiError:
    return ApiError(422, code, message)


def not_found(message: str = "没有找到这项内容") -> ApiError:
    return ApiError(404, "not_found", message)


def forbidden(message: str = "没有权限做这个操作") -> ApiError:
    return ApiError(403, "forbidden", message)


def conflict(code: str, message: str) -> ApiError:
    return ApiError(409, code, message)
