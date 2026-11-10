# -*- coding: utf-8 -*-
"""
学生数据层（对应 Java 的 @Repository）

职责：把「对 students 表的增删改查」收拢到一处。
     上层（Service）只调这里的方法，不直接写 SQL。

事务边界在 Service 层：本类的方法只 add / flush / delete，**不 commit**。

用法：
    from core.db import SessionLocal
    from repository import StudentRepository

    db = SessionLocal()
    try:
        repo = StudentRepository(db)
        students = repo.list_all(skip=0, limit=20)
        db.commit()                 # commit 由调用方负责
    finally:
        db.close()
"""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Student
from schemas import StudentUpdate

# 模糊匹配的字段：其余字段一律精确匹配（见接口文档 2.4 的匹配规则）
FUZZY_FIELDS = frozenset({"name", "student_no", "phone"})


class StudentRepository:
    """构造时注入 Session（对应 Java 的 @Autowired）"""

    def __init__(self, session: Session):
        self.session: Session = session

    # ------------------------------ 查 ------------------------------
    def get_by_id(self, student_id: int) -> Student | None:
        """按主键查询，查不到返回 None"""
        return self.session.get(Student, student_id)

    def get_by_student_no(self, student_no: str) -> Student | None:
        """按学号查询（学号唯一，命中至多一条）"""
        return self.session.scalar(select(Student).where(Student.student_no == student_no))

    def list_all(self, skip: int = 0, limit: int = 20) -> list[Student]:
        """分页查询全部学生"""
        return list(self.session.scalars(select(Student).offset(skip).limit(limit)))

    def search(
        self,
        skip: int = 0,
        limit: int = 20,
        **filters: Any,
    ) -> list[Student]:

        stmt = select(Student)
        for field, value in filters.items():
            if value is None:
                continue
            column = getattr(Student, field, None)
            if column is None:
                # 传了不存在的字段名，直接忽略，避免 getattr 拿到奇怪的东西
                continue
            if field in FUZZY_FIELDS:
                stmt = stmt.where(column.contains(value))
            else:
                stmt = stmt.where(column == value)
        return list(self.session.scalars(stmt.offset(skip).limit(limit)))

    def count(self) -> int:
        """学生总数（数据库端 COUNT，不把整表捞进内存）"""
        return self.session.scalar(select(func.count()).select_from(Student)) or 0

    # ------------------------------ 增 ------------------------------
    def create(self, student: Student) -> Student:
        """
        新增（不 commit）。
        传进来的是已经构造好的 Student 实体 —— 由 Service 层用 DTO 转换后传入，
        Repository 只认实体，不认 DTO（职责边界更干净）。
        """
        self.session.add(student)
        self.session.flush()             # 立刻发 INSERT，拿到数据库生成的自增 id
        self.session.refresh(student)    # 回读 created_at / updated_at（数据库默认值填的）
        return student

    # ------------------------------ 改 ------------------------------
    def update(self, student_id: int, data: StudentUpdate) -> Student | None:
        """
        按 DTO 部分更新（本项目额外提供的便利方法）。

        说明：ORM 本身不需要显式 update —— 从 session 里查出对象、改属性，
             commit 时会自动生成 UPDATE（脏检查 dirty tracking）。
             Service 层走的是脏检查那条路，本方法属于备用。
        """
        student = self.get_by_id(student_id)
        if student is None:
            return None
        for field, value in data.model_dump(exclude_unset=True).items():
            if field == "id":
                continue
            setattr(student, field, value)
        self.session.flush()
        self.session.refresh(student)    # 回读触发器更新后的 updated_at
        return student

    def set_face_status(self, student_id: int, status: int) -> bool:
        """单独改人脸录入状态（录脸 / 删脸时 Service 层调用）"""
        student = self.get_by_id(student_id)
        if student is None:
            return False
        student.face_status = status
        self.session.flush()
        return True

    # ------------------------------ 删 ------------------------------
    def delete(self, student_id: int) -> None:
        """
        按主键删除（不 commit）。
        数据库层 ON DELETE CASCADE + ORM 层 cascade 会让该学生的 faces 记录一并删除；
        但 Milvus 里的向量、磁盘上的脸照文件不受外键保护，
        必须由 Service 层手动清理（详见 schema.sql 头部说明）。
        """
        student = self.get_by_id(student_id)
        if student is not None:
            self.session.delete(student)
            self.session.flush()
