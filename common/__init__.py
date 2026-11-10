# -*- coding: utf-8 -*-
"""
横切层（通用件）

这里存放「不属于数据层 / 业务层 / 控制层任何一层」的横切关注点，
供所有层共用：

    response.py    —— RespCode 状态码枚举 + ApiResponse 统一响应模型
    exceptions.py  —— 全局异常处理器（三层兜底）+ register_exceptions 装配函数
"""

from common.response import ApiResponse, RespCode

__all__ = ["ApiResponse", "RespCode"]
