# -*- coding: utf-8 -*-
"""
公告表实体 —— 对应 data/schema.sql 里的 notices 表
"""

from datetime import datetime

from sqlalchemy import Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column
from typing_extensions import override

from models.base import Base, LocalDateTime


class Notice(Base):
    __tablename__: str = "notices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(100), nullable=False)  # 标题
    content: Mapped[str | None] = mapped_column(Text)                # 内容
    publisher: Mapped[str | None] = mapped_column(String(50))        # 发布人

    created_at: Mapped[datetime] = mapped_column(
        LocalDateTime, nullable=False, server_default=text("(datetime('now', 'localtime'))")
    )

    @override
    def __repr__(self) -> str:
        return f"<Notice id={self.id} title={self.title!r}>"
