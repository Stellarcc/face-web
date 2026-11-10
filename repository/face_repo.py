# -*- coding: utf-8 -*-
"""
脸照数据层（对应 Java 的 @Repository）

本类只碰 SQLite 里的 faces 元数据；人脸向量在 Milvus，不在这里。
事务边界在 Service 层：只 add / flush / delete，**不 commit**。
"""

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Face

logger = logging.getLogger(__name__)


class FaceRepository:
    def __init__(self, session: Session):
        self.session: Session = session

    # ------------------------------ 查 ------------------------------
    def get_by_id(self, face_pk: int) -> Face | None:
        """按主键 id 查询"""
        return self.session.get(Face, face_pk)

    def get_by_face_id(self, face_id: int) -> Face | None:
        """按 face_id 查询（face_id 是 SQLite 与 Milvus 的桥接字段）"""
        return self.session.scalar(select(Face).where(Face.face_id == face_id))

    def list_by_student(self, student_id: int) -> list[Face]:
        """查某学生的所有脸照"""
        return list(self.session.scalars(select(Face).where(Face.student_id == student_id)))

    def count_by_student(self, student_id: int) -> int:
        """查某个学生有几张脸照"""
        stmt = select(func.count()).select_from(Face).where(Face.student_id == student_id)
        return self.session.scalar(stmt) or 0

    # ------------------------------ 增 ------------------------------
    def next_face_id(self) -> int:
        """
        取下一个可用的 face_id（faces 表与 Milvus 集合之间的桥接主键）。

        为什么不用「复用 id」：schema.sql 里 face_id 是独立于 id 的唯一键，
        需求文档 9.3 的示例也是 1、2、3 这种小整数，这样在 Milvus 里对照更直观。
        为什么用 MAX+1 而不是自增列：SQLite 一张表只能有一个 AUTOINCREMENT 主键。
        并发上传时靠 face_id 的 UNIQUE 约束兜底报错（单机单用户场景不会碰到）。
        注意：删掉当前最大的那一行后，下一个 face_id 会与它相同 ——
        这没问题，因为删脸照时 Milvus 里的对应向量也会一起删掉，不会留下脏数据。
        """
        return (self.session.scalar(select(func.max(Face.face_id))) or 0) + 1

    def create(self, face: Face) -> Face:
        """
        新增（不 commit）。
        注意：这里只写 SQLite。写 Milvus 向量、保存图片文件、
        以及把 students.face_status 置为 1，属于 Service 层编排。
        """
        self.session.add(face)
        self.session.flush()
        self.session.refresh(face)
        return face

    # ------------------------------ 删 ------------------------------
    def delete(self, face_pk: int) -> None:
        """按主键 id 删除（不 commit）"""
        face = self.get_by_id(face_pk)
        if face is not None:
            self.session.delete(face)
            self.session.flush()

    def delete_by_face_id(self, face_id: int) -> None:
        """按 face_id 删除（不 commit）"""
        face = self.get_by_face_id(face_id)
        if face is not None:
            self.session.delete(face)
            self.session.flush()

    # ------------------------------------------------------------------
    # Milvus 向量（跨库同步，不归外键管）
    # ------------------------------------------------------------------
    def delete_vector(self, face_id: int) -> None:
        """
        从 Milvus 集合 face_vectors 删掉一个向量。

        谁会用：删单张脸照（FaceService.delete_face）和删学生
        （FaceService.purge_student_faces）都要调 —— 这就是需求文档 9.4
        「三处同步删除」里的第三处。

        【当前状态】Milvus 尚未接入，本方法是**空实现**，只把调用点先占住。
        接入 Milvus Lite 后，在这里补一行 collection.delete(ids=[face_id]) 即可，
        上层调用方一行都不用改。

        注意：本方法不碰 SQLite、不 commit —— 它只负责 Milvus 那一处。
        """
        # TODO(Milvus): collection.delete(ids=[face_id])
        logger.debug("Milvus 未接入，跳过向量删除：face_id=%s", face_id)

    # ------------------------------------------------------------------
    # TODO（等 Milvus Lite 接入后再补）
    #   1. query_vectors(student_id) -> list[float]   从 Milvus 拉 embedding（供聚类审计）
    #   2. search_similar(vector, top_k) -> list[tuple[int, float]]
    #                                                 从 Milvus 拉相似向量
    #   3. add_vector(face_id, vector)    -> None     往 Milvus 写向量
    #      （与 delete_vector 对称，都是只碰 Milvus、不 commit）
    #
    #   注意：Milvus 集合 face_vectors 的主键就是本表的 face_id，两库靠它一一对应。
    #   delete_vector 已在上面实装为空实现，不再列在这里。
    # ------------------------------------------------------------------
