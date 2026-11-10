# -*- coding: utf-8 -*-
"""
学生业务层（对应 Java 的 @Service）

职责：编排业务逻辑 —— 调 Repository 取数据、做业务判断、把 ORM 实体转成 DTO 出参。
     控制层（api/）只调这里，不直接碰 Repository。

事务边界在本层：Repository 只 add / flush / delete，**commit 由这里负责**。
跨资源编排也在本层 —— 比如删学生要连带清掉磁盘脸照和 Milvus 向量（见 delete_student）。
"""

from typing import Any

from models import Student
from repository import StudentRepository
from schemas import (
    StudentCreate,
    StudentDeleteResult,
    StudentOut,
    StudentSearch,
    StudentUpdate,
)
from service.face_service import FaceService

# 允许被修改的字段（学号是唯一键，不支持修改）
UPDATABLE_FIELDS = ("name", "gender", "class_name", "major", "age", "phone")


class StudentService:
    """
    构造时注入 Repository 与 FaceService（对应 Java 的 @Autowired）。

    为什么还要注入 FaceService：删学生不只是删一行 —— 磁盘上的脸照文件和
    Milvus 里的向量都不受外键保护，必须由业务层同步清理（需求文档 9.4）。
    「脸照存在哪、怎么清」这类知识留在 FaceService 里，本层只负责发起调用，
    这样将来换向量库也不用动学生模块。
    """

    def __init__(self, repo: StudentRepository, face_service: FaceService):
        self.repo: StudentRepository = repo
        self.face_service: FaceService = face_service

    # ------------------------------ 查 ------------------------------
    def list_students(self, skip: int = 0, limit: int = 20) -> list[StudentOut]:
        """分页查询全部学生"""
        students = self.repo.list_all(skip=skip, limit=limit)
        return [StudentOut.model_validate(obj=s) for s in students]

    def get_student(self, student_id: int) -> StudentOut | None:
        """按主键查询单个学生，查不到返回 None"""
        student = self.repo.get_by_id(student_id)
        return StudentOut.model_validate(obj=student) if student else None

    def get_student_by_no(self, student_no: str) -> StudentOut | None:
        """按学号查询学生，查不到返回 None"""
        student = self.repo.get_by_student_no(student_no)
        return StudentOut.model_validate(obj=student) if student else None

    def search_students(self, search: StudentSearch) -> list[StudentOut]:
        """组合查询（学生全部字段，除时间戳外，条件可叠加）"""
        # exclude={"skip","limit"} 分页参数不进过滤条件；
        # exclude_none=True 过滤掉没传的字段（只查传了的）
        filters: dict[str, Any] = search.model_dump(
            exclude={"skip", "limit"}, exclude_none=True
        )
        students = self.repo.search(skip=search.skip, limit=search.limit, **filters)
        return [StudentOut.model_validate(obj=s) for s in students]

    # ------------------------------ 增 ------------------------------
    def create_student(self, dto: StudentCreate) -> StudentOut:
        """
        新增学生。
        先查一次学号，是为了给出「学号 xxx 已存在」这种友好提示；
        真正的唯一性由数据库 UNIQUE 约束兜底。
        """
        if self.repo.get_by_student_no(dto.student_no) is not None:
            raise ValueError(f"学号 {dto.student_no} 已存在")

        student = Student(**dto.model_dump())
        self.repo.create(student)
        self.repo.session.commit()
        return StudentOut.model_validate(obj=student)

    # ------------------------------ 改 ------------------------------
    def update_student(self, dto: StudentUpdate) -> StudentOut:
        """修改学生：查出 -> 只改传了的字段 -> commit（dirty tracking 自动 UPDATE）"""
        student = self.repo.get_by_id(dto.id)
        if student is None:
            raise ValueError(f"学生 id={dto.id} 不存在")

        # 只更新非 None 字段（不传不改）
        for field in UPDATABLE_FIELDS:
            value = getattr(dto, field)
            if value is not None:
                setattr(student, field, value)

        self.repo.session.commit()
        self.repo.session.refresh(student)     # 回读触发器更新后的 updated_at
        return StudentOut.model_validate(obj=student)

    # ------------------------------ 删 ------------------------------
    def delete_student(self, student_id: int) -> StudentDeleteResult:
        """
        删除学生 —— 需求文档 9.4 要求的「三处同步删除」。

        【顺序是命门，别调换】
          1. 先查学生、并采集 face_id：学生一删，faces 行会被外键级联清掉，
             学号和 face_id 就**再也拿不到了**（Milvus 里的向量只能全库扫）。
          2. 再删库并 commit：这是「三处」里的第一处（faces 行靠外键级联）。
          3. 最后清外部资源（磁盘目录 + Milvus 向量）：放在 commit 之后，
             万一 commit 失败，文件还在，不会出现「记录没了、图也丢了」的两头空。

        外部资源清理是「尽力而为」—— 删不掉只记日志，不让接口失败
        （详见 FaceService.purge_student_faces 的三条硬约束）。

        删一个不存在的 id：按接口文档 2.7 **静默成功**，不做任何资源操作。
        """
        student = self.repo.get_by_id(student_id)
        if student is None:
            return StudentDeleteResult(deleted=False, student_id=student_id)

        # ---- 第 1 步：删之前必须先把这两样采集出来 ----
        student_no = student.student_no
        face_ids = self.face_service.list_face_ids(student_id)

        # ---- 第 2 步：删库。faces 行随外键级联一起消失（第一处）----
        self.repo.delete(student_id)
        self.repo.session.commit()

        # ---- 第 3 步：清磁盘脸照（第二处）+ Milvus 向量（第三处）----
        purged = self.face_service.purge_student_faces(student_no, face_ids)

        return StudentDeleteResult(
            deleted=True,
            student_id=student_id,
            student_no=student_no,
            face_count=len(face_ids),
            files_removed=int(purged["files_removed"]),
            files_failed=int(purged["files_failed"]),
        )
