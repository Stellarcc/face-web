# -*- coding: utf-8 -*-
"""
依赖注入（对应 Java 的 @Autowired / @Bean）

FastAPI 的 Depends 机制：声明式地把「每个请求一个 session、一个 Service」注入路由函数，
请求结束自动关闭 session，不用手写 try / finally。

组装链路：
    SessionLocal()  →  StudentRepository(db)  →  StudentService(repo, face_service)
    SessionLocal()  →  FaceRepository(db) + StudentRepository(db)  →  FaceService
"""

from collections.abc import Generator

from fastapi import Depends
from sqlalchemy.orm import Session

from core.db import SessionLocal
from repository import AttendanceRepository, FaceRepository, StudentRepository
from service import AttendanceService, FaceService, StudentService


def get_db() -> Generator[Session, None, None]:
    """每个请求开一个 session，请求结束后自动关闭"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_student_service(db: Session = Depends(get_db)) -> StudentService:
    """
    组装学生业务对象：Session → Repository → Service。

    删学生时要连带清掉磁盘脸照和 Milvus 向量（需求文档 9.4），
    所以这里把 FaceService 也装配进去。
    **三个 Repository 共用同一个 db** —— 保证「查脸照 + 删学生」落在同一条事务里；
    各建各的 session 会让这两步脱节。
    """
    student_repo = StudentRepository(db)
    face_service = FaceService(FaceRepository(db), student_repo)
    return StudentService(student_repo, face_service)


def get_face_service(db: Session = Depends(get_db)) -> FaceService:
    """
    组装人脸业务对象。
    注意它要两个 Repository：脸照表自己的，加上学生表（改 face_status 要用）。
    两个 Repository 共用同一个 Session，所以「写 faces + 改 face_status」在同一条事务里。
    """
    return FaceService(FaceRepository(db), StudentRepository(db))


def get_attendance_service(db: Session = Depends(get_db)) -> AttendanceService:
    """
    组装考勤业务对象。

    需要 AttendanceRepository（考勤表）+ StudentRepository（按学号查学生）——
    导入时要把外部学号翻译成本库的 student_id，这一步查不到就只能记 unmatched。
    两个 Repository 共用同一个 Session，整批导入落在同一条事务里。
    """
    return AttendanceService(AttendanceRepository(db), StudentRepository(db))
