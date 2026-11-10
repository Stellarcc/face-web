# -*- coding: utf-8 -*-
"""
脸照 DTO（对应 Java 的 DTO / VO）

说明：人脸特征向量不在这里。
     向量存在 Milvus 里，由 pymilvus 直接读写，SQLite / DTO 都不承载向量数据。
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class FaceBase(BaseModel):
    """公共字段"""

    image_path: str | None = Field(None, max_length=255, description="脸照相对路径")


class FaceCreate(FaceBase):
    """
    新增脸照的入参。
    face_id 不传则由 Service 层生成（它是桥接 Milvus 的字段）。
    """

    student_id: int = Field(..., description="所属学生 id")
    face_id: int | None = Field(None, description="桥接 Milvus 的 face_id，不传则自动生成")


class FaceOut(FaceBase):
    """返回给前端的数据（列表查询 / 新增后返回）"""

    id: int
    face_id: int
    student_id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FaceDetectResult(BaseModel):
    """
    上传脸照接口（POST /api/faces）的响应。

    人脸检测（insightface · buffalo_l）已接入，所以现在：
      - detected=True  ：检测到人脸并已入库，下面「检测详情」字段都有值
      - detected=False ：没检测到人脸 / 清晰度不够 / 人脸太小，reason 给出原因
                        （这种情况会走 400，由全局异常处理器包成统一响应）

    detected 仍然是 bool | None —— 保留 None 是为了万一将来检测服务不可用时，
    还能如实表达「这次没做检测」，而不是被迫假报一个 true。
    """

    detected: bool | None = Field(None, description="是否检测到人脸；None 表示未做检测")

    # ---- 入库成功后才有 ----
    face_id: int | None = Field(None, description="桥接 Milvus 的 face_id（等于 faces.id）")
    student_id: int | None = Field(None, description="所属学生 id")
    image_path: str | None = Field(None, description="脸照路径，可直接给 <img src> 用")
    created_at: datetime | None = Field(None, description="入库时间")
    face_status: int | None = Field(None, description="该学生当前人脸状态：0 未录 / 1 已录")
    face_count: int | None = Field(None, description="该学生已录入的脸照总数")

    # ---- 检测详情（detected=True 时才有） ----
    faces_in_image: int | None = Field(
        None, description="这张图里总共检测到几张脸（入库的是其中最大的那张）"
    )
    det_score: float | None = Field(None, description="检测置信度 0~1")
    bbox: list[float] | None = Field(
        None, description="人脸框 [x1, y1, x2, y2]（原图像素坐标）"
    )
    kps: list[list[float]] | None = Field(
        None, description="5 点关键点：左眼 / 右眼 / 鼻尖 / 左嘴角 / 右嘴角"
    )
    embedding_dim: int | None = Field(None, description="特征向量维度（512）")
    embedding_saved: bool | None = Field(
        None, description="512 维向量是否已落盘（暂存为 .npy，等 Milvus 接入后迁过去）"
    )

    # ---- 失败时才有 ----
    reason: str | None = Field(None, description="拒收原因（无脸 / 清晰度不足 / 人脸太小）")
    note: str | None = Field(None, description="补充说明")
