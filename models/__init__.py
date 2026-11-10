# -*- coding: utf-8 -*-
"""
ORM 实体（对应 Java 的 @Entity）

统一在这里导出，外面就能直接写：
    from models import Student, Face, Notice
"""

# base 必须放在最前面：下面几个实体都继承自它
from models.base import Base, LocalDateTime
from models.attendance import Attendance
from models.face import Face
from models.notice import Notice
from models.student import Student

__all__ = ["Base", "LocalDateTime", "Student", "Face", "Notice", "Attendance"]
