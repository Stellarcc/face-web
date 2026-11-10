# -*- coding: utf-8 -*-
"""
考勤业务层（对应 Java 的 @Service）

职责：
    1. 接收桌面识别引擎导出的 attendance.v1 数据，转成本库的 attendance 记录
    2. 查询 / 统计

【为什么导入要分「重复」「对不上」「非法」三类，而不是一个 errors】

    这三件事的处理方式完全不同，混在一起会把人带偏：

    · 重复（duplicated）：正常的。同一份文件导第二次，或者两个时段的文件有重叠。
      不需要任何动作。
    · 对不上（unmatched）：学号在库里没有 —— 通常是「这个学生还没在 Web 端建档」，
      也可能是学号写错了。要去补学生，不是去改文件格式。
    · 非法（invalid）：字段本身有问题（时间格式、时段为空）。

    所以三者在报告里分开列，并且 unmatched 会把学号带回来，让人能直接照着补。

【幂等怎么保证】

    靠 (student_id, session_key) 唯一 —— 不是靠"导完再查一遍"。
    导入前先按这两个字段查一次：有就记 duplicated 跳过，没有才插。
    这样判断和插入之间即使有并发，也会被数据库的唯一约束兜住（宁可报错也不重复计数）。
"""

import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import Attendance
from repository import AttendanceRepository, StudentRepository
from schemas import (
    AttendanceImportIn,
    AttendanceImportResult,
    AttendanceOut,
    SUPPORTED_SCHEMA,
)

logger = logging.getLogger(__name__)

# 报告里最多列多少个对不上的学号 / 非法原因（防止一次导 5000 条把响应撑爆）
MAX_REPORT_ITEMS = 50


class AttendanceService:
    def __init__(self, repo: AttendanceRepository, student_repo: StudentRepository | None = None):
        # student_repo 目前不直接用（查学生走 repo.find_student_by_no），
        # 保留这个参数是为了将来"导入后回写 student 状态"这类需求不必改装配代码。
        self.repo: AttendanceRepository = repo
        self.student_repo: StudentRepository | None = student_repo

    # ------------------------------------------------------------------
    # 导入
    # ------------------------------------------------------------------
    def import_attendance(self, payload: AttendanceImportIn) -> AttendanceImportResult:
        """
        批量导入考勤记录。

        Raises:
            ValueError: schema 版本不支持（由控制层转 400）。
        """
        if payload.schema_name != SUPPORTED_SCHEMA:
            raise ValueError(
                f"不支持的格式版本 {payload.schema_name!r}，当前只支持 {SUPPORTED_SCHEMA}"
            )

        imported = duplicated = unmatched = invalid = 0
        unmatched_nos: list[str] = []
        invalid_reasons: list[str] = []

        for rec in payload.records:
            student = self.repo.find_student_by_no(rec.student_no)
            if student is None:
                unmatched += 1
                # 计数按「条」算（3 条记录对不上就是 3），但报出来的学号要按「人」去重 ——
                # 一个人在两个时段都没匹配上，不该让他在清单里出现两次。
                if len(unmatched_nos) < MAX_REPORT_ITEMS and rec.student_no not in unmatched_nos:
                    unmatched_nos.append(rec.student_no)
                continue

            if not rec.session_key.strip():
                invalid += 1
                if len(invalid_reasons) < 10:
                    invalid_reasons.append(f"{rec.student_no}: 时段为空")
                continue

            existing = self.repo.get_by_student_session(student.id, rec.session_key)
            if existing is not None:
                duplicated += 1
                continue

            # gap 桌面端通常已经算好；没带就自己补，避免库里一半有一半没有
            gap = rec.gap
            if gap is None and rec.similarity is not None and rec.runner_up_sim is not None:
                gap = round(rec.similarity - rec.runner_up_sim, 4)

            self.repo.create(Attendance(
                student_id=student.id,
                student_no=student.student_no,
                ts=rec.ts,
                session_key=rec.session_key.strip(),
                method=rec.method or "face",
                similarity=rec.similarity,
                runner_up_sim=rec.runner_up_sim,
                gap=gap,
                sharpness=rec.sharpness,
                brightness=rec.brightness,
                source="desktop",
            ))
            imported += 1

        try:
            self.repo.session.commit()
        except IntegrityError:
            # 理论上走不到（查过一遍了），但并发下可能撞唯一约束 —— 宁可整批回滚报错，
            # 也不要出现"报告说导了 8 条、库里只有 6 条"。调用方重跑一次即可（幂等）。
            self.repo.session.rollback()
            raise

        logger.info(
            "考勤导入：提交 %s，入库 %s，重复 %s，对不上 %s，非法 %s",
            len(payload.records), imported, duplicated, unmatched, invalid,
        )

        return AttendanceImportResult(
            schema_version=payload.schema_name,
            total=len(payload.records),
            imported=imported,
            duplicated=duplicated,
            unmatched=unmatched,
            invalid=invalid,
            unmatched_student_nos=unmatched_nos,
            invalid_reasons=invalid_reasons,
        )

    # ------------------------------------------------------------------
    # 查询
    # ------------------------------------------------------------------
    def list_attendances(
        self,
        *,
        student_no: str | None = None,
        session_key: str | None = None,
        since: str | None = None,
        until: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[AttendanceOut]:
        rows = self.repo.list_attendances(
            student_no=student_no, session_key=session_key,
            since=since, until=until, limit=limit, offset=offset,
        )
        return [self._to_out(r) for r in rows]

    def session_summary(self, session_key: str | None = None) -> dict:
        """按时段汇总打卡人数（看板用）。"""
        items = self.repo.session_summary(session_key)
        return {
            "sessions": [{"session_key": k, "count": n} for k, n in items],
            "total_records": self.repo.count(),
        }

    # ------------------------------------------------------------------
    def _to_out(self, row: Attendance) -> AttendanceOut:
        """ORM 实体 → DTO，顺手把学生姓名/班级联出来（前端不用再查一次）。"""
        stu = row.student
        return AttendanceOut(
            id=row.id,
            student_id=row.student_id,
            student_no=row.student_no,
            student_name=stu.name if stu is not None else None,
            class_name=stu.class_name if stu is not None else None,
            ts=row.ts,
            session_key=row.session_key,
            method=row.method,
            similarity=row.similarity,
            runner_up_sim=row.runner_up_sim,
            gap=row.gap,
            sharpness=row.sharpness,
            brightness=row.brightness,
            source=row.source,
            imported_at=row.imported_at,
        )
