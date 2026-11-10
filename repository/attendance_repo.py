# -*- coding: utf-8 -*-
"""
考勤数据层（对应 Java 的 @Repository）

本类只碰 attendance 表。事务边界在 Service 层：只 add / flush，**不 commit**。
"""

import logging
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Attendance, Student

logger = logging.getLogger(__name__)


class AttendanceRepository:
    def __init__(self, session: Session):
        self.session: Session = session

    # ------------------------------ 查 ------------------------------
    def find_student_by_no(self, student_no: str) -> Student | None:
        """按学号找学生（导入时把外部学号翻译成本库 student_id）。"""
        return self.session.scalar(select(Student).where(Student.student_no == student_no))

    def get_by_student_session(self, student_id: int, session_key: str) -> Attendance | None:
        """
        取某人在某时段已有的打卡 —— 导入幂等的判据。

        为什么查而不是靠 UNIQUE 约束报错：批量导入时一次 IntegrityError
        会让整个事务回滚，前面 100 条白导。先查再插，重复的记成 duplicated，
        其余照常入库，报告也更准确。
        """
        stmt = select(Attendance).where(
            Attendance.student_id == student_id,
            Attendance.session_key == session_key,
        )
        return self.session.scalar(stmt)

    def list_attendances(
        self,
        *,
        student_no: str | None = None,
        session_key: str | None = None,
        since: str | None = None,
        until: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[Attendance]:
        """按条件查考勤（时间正序）。"""
        stmt = select(Attendance)
        if student_no:
            stmt = stmt.where(Attendance.student_no == student_no)
        if session_key:
            stmt = stmt.where(Attendance.session_key == session_key)
        if since:
            stmt = stmt.where(Attendance.ts >= _to_dt(since))
        if until:
            stmt = stmt.where(Attendance.ts <= _to_dt(until))
        stmt = stmt.order_by(Attendance.ts).limit(limit).offset(offset)
        return list(self.session.scalars(stmt))

    def count(self) -> int:
        return self.session.scalar(select(func.count()).select_from(Attendance)) or 0

    def session_summary(self, session_key: str | None = None) -> list[tuple[str, int]]:
        """
        按时段统计打卡人数 —— 首页看板用。

        没有 session_key 时返回全部时段。返回 [(时段, 人数), ...]，按时间正序。
        """
        stmt = select(Attendance.session_key, func.count(Attendance.id))
        if session_key:
            stmt = stmt.where(Attendance.session_key == session_key)
        stmt = stmt.group_by(Attendance.session_key).order_by(Attendance.session_key)
        return [(row[0], int(row[1])) for row in self.session.execute(stmt)]

    # ------------------------------ 增 ------------------------------
    def create(self, attendance: Attendance) -> Attendance:
        """新增（不 commit）"""
        self.session.add(attendance)
        self.session.flush()
        self.session.refresh(attendance)
        return attendance


def _to_dt(value: str) -> datetime:
    """
    把 '2026-11-10' 或 '2026-11-10 08:00:00' 这类前缀转成可比较的 datetime。

    解析不了就原样抛 ValueError —— 由控制层转 400，不要静默当成「没筛选」，
    否则用户以为筛过了、其实拿到的是全量。
    """
    s = value.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    raise ValueError(f"时间格式不认识：{value!r}（支持 2026-11-10 或 2026-11-10 08:00:00）")
