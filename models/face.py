# -*- coding: utf-8 -*-
"""
脸照表实体 —— 对应 data/schema.sql 里的 faces 表

关键约定：face_id 是桥接字段，与 Milvus 集合 face_vectors 的主键一一对应。
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from typing_extensions import override

from models.base import Base, LocalDateTime

if TYPE_CHECKING:
    from models.student import Student


class Face(Base):
    __tablename__: str = "faces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)  # 主键，自增

    # 桥接字段：与 Milvus 集合 face_vectors 的主键一一对应（唯一）
    face_id: Mapped[int] = mapped_column(Integer, nullable=False, unique=True)

    # 外键指向 students.id，ondelete="CASCADE" 表示删学生时本行跟着删
    student_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False
    )
    image_path: Mapped[str | None] = mapped_column(String(255))  # 脸照相对路径

    created_at: Mapped[datetime] = mapped_column(
        LocalDateTime, nullable=False, server_default=text("(datetime('now', 'localtime'))")
    )

    # 多对一：多张脸照 → 一个学生（Java 里就是 @ManyToOne）
    student: Mapped["Student"] = relationship(back_populates="faces")

    @override
    def __repr__(self) -> str:
        return (
            f"<Face id={self.id} face_id={self.face_id} "
            f"student_id={self.student_id} path={self.image_path!r}>"
        )
