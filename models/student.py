# -*- coding: utf-8 -*-
"""
学生表实体 —— 对应 data/schema.sql 里的 students 表

注意：schema.sql 是表结构的唯一权威来源（见 版本管理.txt 约定 1）。
     这个类只负责「映射」已有的表，不负责建表，字段必须和 schema.sql 严格一致。
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from typing_extensions import override

from models.base import Base, LocalDateTime

if TYPE_CHECKING:
    # 只在给编辑器/类型检查器看的时候才导入，运行时跳过，避免与 face.py 循环导入
    from models.attendance import Attendance
    from models.face import Face


class Student(Base):
    __tablename__: str = "students"

    # ---- 主键 ----
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # ---- 基本信息 ----
    student_no: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)  # 学号，唯一
    name: Mapped[str] = mapped_column(String(50), nullable=False)                     # 姓名
    gender: Mapped[str | None] = mapped_column(String(10))                            # 性别（CSV 枚举）
    class_name: Mapped[str | None] = mapped_column(String(50))                        # 班级（CSV 枚举）
    major: Mapped[str | None] = mapped_column(String(50))                             # 专业（CSV 枚举）
    age: Mapped[int | None] = mapped_column(Integer)                                  # 年龄（18~28，CHECK 约束在 schema.sql）
    phone: Mapped[str | None] = mapped_column(String(20))                             # 联系方式

    # ---- 状态位 ----
    face_status: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))

    # ---- 时间 ----
    # server_default = 默认值交给数据库填。插入时不传这两个字段，
    # SQLite 会用 schema.sql 里写的 datetime('now','localtime') 自动补上。
    created_at: Mapped[datetime] = mapped_column(
        LocalDateTime, nullable=False, server_default=text("(datetime('now', 'localtime'))")
    )
    updated_at: Mapped[datetime] = mapped_column(
        LocalDateTime, nullable=False, server_default=text("(datetime('now', 'localtime'))")
    )

    # ---- 关系 ----
    # 一个学生对应多张脸照（Java 里就是 @OneToMany）。
    # cascade="all, delete-orphan" 是 ORM 层的级联删除；
    # schema.sql 里还有数据库层的 ON DELETE CASCADE，两边都留着做双保险。
    faces: Mapped[list["Face"]] = relationship(
        back_populates="student", cascade="all, delete-orphan"
    )

    attendances: Mapped[list["Attendance"]] = relationship(
        back_populates="student", cascade="all, delete-orphan"
    )

    @override
    def __repr__(self) -> str:
        return f"<Student id={self.id} student_no={self.student_no!r} name={self.name!r}>"
