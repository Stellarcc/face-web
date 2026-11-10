# -*- coding: utf-8 -*-
"""
数据层（对应 Java 的 @Repository）

统一在这里导出，外面就能直接写：
    from repository import StudentRepository, FaceRepository, NoticeRepository
"""

from repository.attendance_repo import AttendanceRepository
from repository.face_repo import FaceRepository
from repository.notice_repo import NoticeRepository
from repository.student_repo import StudentRepository

__all__ = ["StudentRepository", "FaceRepository", "NoticeRepository", "AttendanceRepository"]
