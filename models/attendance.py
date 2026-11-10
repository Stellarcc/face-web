# -*- coding: utf-8 -*-
"""
考勤记录实体 —— 对应 data/schema.sql 里的 attendance 表（v2 新增）

数据来源：桌面识别引擎（D:\\face）导出的 attendance.v1 JSON，
由 POST /api/attendance/import 导入。

注意：schema.sql 是表结构的唯一权威来源（见 版本管理.txt 约定 1）。
     这个类只负责「映射」已有的表，不负责建表。
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Float, ForeignKey, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from typing_extensions import override

from models.base import Base, LocalDateTime

if TYPE_CHECKING:
    from models.student import Student


class Attendance(Base):
    __tablename__: str = "attendance"
    __table_args__ = (
        # 同一人同一时段只算一次 —— 导入幂等的唯一保障。
        # 与桌面端 attendance 表的 UNIQUE(person_id, session_key) 口径一致，
        # 所以同一份数据在两边都不会重复计数。
        UniqueConstraint("student_id", "session_key", name="uq_attendance_student_session"),
    )

    # ---- 主键 ----
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # ---- 归属 ----
    # 删学生时级联删掉他的考勤（schema.sql 里有 ON DELETE CASCADE，
    # ORM 层这里的 cascade 是双保险，和 Student.faces 的处理方式一致）。
    student_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False
    )
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)  # 冗余：导入源学号，便于对账

    # ---- 打卡本体 ----
    ts: Mapped[datetime] = mapped_column(LocalDateTime, nullable=False)      # 打卡时间
    session_key: Mapped[str] = mapped_column(String(32), nullable=False)     # 2026-11-10-AM
    method: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'face'")
    )

    # ---- 相似度与门控诊断（决定「为什么没识别出来」就看这几个数） ----
    similarity: Mapped[float | None] = mapped_column(Float)       # 1:N 最高相似度
    runner_up_sim: Mapped[float | None] = mapped_column(Float)    # 次高
    gap: Mapped[float | None] = mapped_column(Float)              # similarity - runner_up_sim
    sharpness: Mapped[float | None] = mapped_column(Float)        # 清晰度（归一化后拉普拉斯方差）
    brightness: Mapped[float | None] = mapped_column(Float)       # 亮度（灰度均值）

    # ---- 溯源 ----
    source: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'desktop'")
    )
    imported_at: Mapped[datetime] = mapped_column(
        LocalDateTime, nullable=False, server_default=text("(datetime('now', 'localtime'))")
    )

    # ---- 关系 ----
    student: Mapped["Student"] = relationship(back_populates="attendances")

    @override
    def __repr__(self) -> str:
        return (
            f"<Attendance id={self.id} student_no={self.student_no!r} "
            f"session={self.session_key!r} ts={self.ts}>"
        )
