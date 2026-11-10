# -*- coding: utf-8 -*-
"""
统一 JSON 响应（对应 Java 的 Result<T>）

所有接口都返回同一个外层结构：

    {"code": 0, "message": "ok", "data": ...}

好处：前端只写一套解析逻辑，不用为每个接口猜返回长什么样。

【为什么放在 common/】
统一响应是横切关注点 —— 它不属于数据层 / 业务层 / 控制层的任何一层，
三层都要用到它，所以独立成 common/ 目录。
数据层、业务层不感知它的存在；只有控制层负责「包一层」。
"""

from enum import IntEnum
from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class RespCode(IntEnum):
    """
    状态码。

    继承 IntEnum 是关键：它同时是 int，序列化成 JSON 时自动变成数字 0 / 400，
    而不是字符串 "SUCCESS" —— 前端 if (res.code === 0) 直接判等即可。
    """

    SUCCESS = 0              # 成功
    BAD_REQUEST = 400        # 业务错误（学号重复、id 不存在等）
    NOT_FOUND = 404          # 资源不存在
    VALIDATION_ERROR = 422   # 参数校验失败
    SERVER_ERROR = 500       # 服务器内部错误


class ApiResponse(BaseModel, Generic[T]):
    """
    统一响应外壳。data 的类型跟着泛型参数走：

        ApiResponse[list[StudentOut]]  ->  data 是学生数组
        ApiResponse[StudentOut]        ->  data 是单个学生
        ApiResponse[None]              ->  data 是 null（删除这类无返回值的接口）

    用法（控制层）：

        return ApiResponse(code=RespCode.SUCCESS, message="ok", data=students)
    """

    code: int = RespCode.SUCCESS
    message: str = "ok"
    data: T | None = None
