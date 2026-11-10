# -*- coding: utf-8 -*-
r"""
全局异常处理器（横切关注点）

目标：对外**永远**只有一个 {code, message, data} 结构，
      库内部自己的报错信息（表名、字段名、SQL、traceback）绝不泄露给前端。

【三层兜底】
  ① HTTPException           —— 我们主动抛的业务异常（学号重复 / id 不存在）
                               → 原样把中文提示给前端
  ② RequestValidationError  —— pydantic 自动抛的参数校验异常
                               → 英文报错翻译成中文
  ③ Exception               —— 库内部异常、代码 bug 等一切没预料到的
                               → 真实信息只进日志，前端只看到「服务器内部错误」

【为什么放在 common/】
和 response.py 同理：异常处理横跨所有层，不属于任何一层，所以独立成 common/。

【怎么用】
main.py 里一行装配，不写具体逻辑：

    from common.exceptions import register_exceptions
    register_exceptions(app)
"""

import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from common.response import RespCode

logger = logging.getLogger(__name__)

# 参数校验报错里 loc 的第一段是「参数来自哪里」，对用户没有意义，展示时去掉
_LOC_SOURCES = ("body", "query", "path", "header", "cookie")


def _error(code: int, message: str) -> JSONResponse:
    """
    错误也走统一结构。

    注意：HTTP 状态码同时设成 code —— 这样浏览器 / axios 能正确识别为失败请求，
    前端既能靠 HTTP 状态码走 catch，也能读到 body 里的 message。
    """
    return JSONResponse(
        status_code=code,
        content={"code": code, "message": message, "data": None},
    )


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """
    ① 业务异常：我们自己 raise HTTPException(...) 抛出来的。
    detail 就是写好的中文，原样转成统一格式即可。
    """
    return _error(exc.status_code, str(exc.detail))


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """
    ② 参数校验异常：pydantic 自动抛的，原始报错是英文数组，
    这里逐条翻译成中文，再用「；」拼成一句话。

    覆盖的常见类型：
        int_parsing          —— 该传整数却传了 "abc"
        missing              —— 必填参数没传
        greater_than_equal   —— 小于下限（如 skip >= 0）
        less_than_equal      —— 大于上限（如 limit <= 200）
        value_error          —— 自定义校验器抛的 ValueError（如「性别只能是「男」或「女」」）
    """
    msgs: list[str] = []
    for e in exc.errors():
        loc = [str(x) for x in e.get("loc", ())]
        if loc and loc[0] in _LOC_SOURCES:
            loc = loc[1:]
        field = ".".join(loc) or "参数"
        err_type = str(e.get("type", ""))

        if err_type == "int_parsing":
            msgs.append(f"参数「{field}」必须是整数")
        elif err_type == "missing":
            msgs.append(f"参数「{field}」不能为空")
        elif err_type in ("greater_than_equal", "less_than_equal"):
            msgs.append(f"参数「{field}」超出范围")
        elif err_type in ("string_too_long", "string_too_short"):
            msgs.append(f"参数「{field}」长度不符合要求")
        elif err_type == "int_type":
            msgs.append(f"参数「{field}」必须是整数")
        elif err_type == "value_error":
            # 自定义校验器抛的 ValueError：pydantic 会把消息包成 "Value error, xxx"，
            # 这里剥掉前缀，直接把中文原因给前端（如「性别只能是「男」或「女」」）。
            reason = str(e.get("msg", "")).removeprefix("Value error, ").strip()
            msgs.append(reason or f"参数「{field}」校验失败")
        else:
            msgs.append(f"参数「{field}」校验失败")

    return _error(RespCode.VALIDATION_ERROR, "；".join(msgs))


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    ③ 兜底：IntegrityError、连接失败、代码 bug 全落在这里。

    真实错误（含 traceback）只进日志，前端只看到一句「服务器内部错误」——
    防止 SQL、表名、字段名、堆栈泄露出去。
    """
    logger.error("未预期异常: %s", exc, exc_info=True)
    return _error(RespCode.SERVER_ERROR, "服务器内部错误")


def register_exceptions(app: FastAPI) -> None:
    """把三层异常处理器挂到应用上。main.py 只调这一句。"""
    app.add_exception_handler(HTTPException, http_exception_handler)      # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_exception_handler)     # type: ignore[arg-type]
