# -*- coding: utf-8 -*-
"""
DTO 层（对应 Java 的 DTO / VO）

统一在这里导出，外面就能直接写：
    from schemas import StudentCreate, StudentSearch, StudentOut
"""

from schemas.attendance import (
    SUPPORTED_SCHEMA,
    AttendanceImportIn,
    AttendanceImportResult,
    AttendanceOut,
    AttendanceRecordIn,
)
from schemas.face import FaceCreate, FaceDetectResult, FaceOut
from schemas.notice import NoticeCreate, NoticeOut, NoticeUpdate
from schemas.student import (
    StudentCreate,
    StudentDeleteResult,
    StudentOut,
    StudentSearch,
    StudentUpdate,
)

__all__ = [
    "StudentCreate",
    "StudentUpdate",
    "StudentSearch",
    "StudentOut",
    "StudentDeleteResult",
    "FaceCreate",
    "FaceOut",
    "FaceDetectResult",
    "NoticeCreate",
    "NoticeUpdate",
    "NoticeOut",
    "SUPPORTED_SCHEMA",
    "AttendanceRecordIn",
    "AttendanceImportIn",
    "AttendanceOut",
    "AttendanceImportResult",
]
