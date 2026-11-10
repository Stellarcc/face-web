# -*- coding: utf-8 -*-
"""
公告 DTO（对应 Java 的 DTO / VO）
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class NoticeBase(BaseModel):
    """公共字段"""

    title: str = Field(..., max_length=100, description="标题")
    content: str | None = Field(None, description="内容")
    publisher: str | None = Field(None, max_length=50, description="发布人")


class NoticeCreate(NoticeBase):
    """发布公告：id / created_at 由系统生成"""


class NoticeUpdate(BaseModel):
    """修改公告：所有字段可选，只传要改的"""

    title: str | None = Field(None, max_length=100, description="标题")
    content: str | None = Field(None, description="内容")
    publisher: str | None = Field(None, max_length=50, description="发布人")


class NoticeOut(NoticeBase):
    """返回给前端的数据"""

    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
