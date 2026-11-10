# -*- coding: utf-8 -*-
"""
业务层（对应 Java 的 @Service）

统一在这里导出，外面就能直接写：
    from service import StudentService, FaceService
"""

from service.attendance_service import AttendanceService
from service.face_service import FaceService
from service.student_service import StudentService

__all__ = ["StudentService", "FaceService", "AttendanceService"]
