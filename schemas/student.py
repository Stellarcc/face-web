# -*- coding: utf-8 -*-
"""
学生 DTO（对应 Java 的 DTO / VO）

为什么有了实体还要 DTO —— 用 Java 的话说就是「为什么不直接拿 @Entity 接参返参」：
  - StudentCreate ：新增时前端不会传 id / created_at，这些由后端生成；
  - StudentUpdate ：改资料是「部分更新」，字段可选，另带 id 用于定位；
  - StudentSearch ：组合查询的入参（字段可叠加 + 分页）；
  - StudentOut    ：返回给前端时的结构。
  几种场景字段不同，所以不能拿一个 @Entity 硬套。

这里用 Pydantic，它会在接收数据时自动做类型校验：字段类型不对 / 必填没填，直接报错。
"""

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


# 性别在 DB 层有 CHECK（只能 男/女，见 schema.sql），这里补同一套程序层校验：
#   1. 非法值在 422 阶段就被中文提示挡下，而不是落到数据库再炸成 500；
#   2. 顺带把空串归一成 None —— 前端下拉清空时传的是 ''，'' 过不了 DB 的 CHECK。
# 注意：班级 / 专业 不这么做，它们是 CSV 驱动的枚举，校验留在程序层即可。
def _norm_gender(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if value not in ("男", "女"):
        raise ValueError("性别只能是「男」或「女」")
    return value


GenderField = Annotated[str | None, AfterValidator(_norm_gender)]


class StudentBase(BaseModel):
    """创建和返回都用得上的公共字段"""

    student_no: str = Field(..., max_length=20, description="学号")
    name: str = Field(..., max_length=50, description="姓名")
    gender: GenderField = Field(None, max_length=10, description="性别（枚举：男/女）")
    class_name: str | None = Field(None, max_length=50, description="班级")
    major: str | None = Field(None, max_length=50, description="专业")
    age: int | None = Field(None, ge=18, le=28, description="年龄（18~28）")
    phone: str | None = Field(None, max_length=20, description="联系方式")


class StudentCreate(StudentBase):
    """
    新增学生时接收的数据。
    id / face_status / created_at / updated_at 都由系统生成，不在接收范围内。
    """


class StudentUpdate(BaseModel):
    """
    更新学生资料：id 用于定位，其余字段可选，只传要改的。
    学号 student_no 不在其中 —— 学号是唯一键，不支持修改。
    """

    id: int = Field(..., description="学生主键（定位用）")

    name: str | None = Field(None, max_length=50, description="姓名")
    gender: GenderField = Field(None, max_length=10, description="性别")
    class_name: str | None = Field(None, max_length=50, description="班级")
    major: str | None = Field(None, max_length=50, description="专业")
    age: int | None = Field(None, ge=18, le=28, description="年龄（18~28）")
    phone: str | None = Field(None, max_length=20, description="联系方式")


class StudentSearch(BaseModel):
    """
    组合查询入参（对应 POST /api/students/search）。

    匹配规则（见接口文档 2.4）：
      name / student_no / phone 三个自由文本字段 → 模糊匹配
      其余字段 → 精确匹配
    字段全部可选，可叠加；skip / limit 负责分页。
    """

    id: int | None = Field(None, description="主键（精确）")
    student_no: str | None = Field(None, max_length=20, description="学号（模糊）")
    name: str | None = Field(None, max_length=50, description="姓名（模糊）")
    gender: GenderField = Field(None, max_length=10, description="性别（精确）")
    class_name: str | None = Field(None, max_length=50, description="班级（精确）")
    major: str | None = Field(None, max_length=50, description="专业（精确）")
    age: int | None = Field(None, ge=18, le=28, description="年龄（精确，18~28）")
    phone: str | None = Field(None, max_length=20, description="联系方式（模糊）")
    face_status: int | None = Field(None, description="人脸录入状态（精确，0/1）")
    skip: int = Field(0, description="跳过条数")
    limit: int = Field(20, description="返回条数")


class StudentOut(StudentBase):
    """返回给前端的数据：在公共字段基础上，补上系统生成的字段"""

    id: int
    face_status: int = Field(0, description="人脸录入状态：0 未录 / 1 已录")
    created_at: datetime
    updated_at: datetime

    # from_attributes=True：允许直接从 ORM 对象转换，用法见下面注释
    #   student_orm = repo.get_by_id(1)
    #   StudentOut.model_validate(obj=student_orm)   <- 一行搞定，不用手动赋字段
    model_config = ConfigDict(from_attributes=True)


class StudentDeleteResult(BaseModel):
    """
    删除学生的结果回执。

    为什么需要它：删学生不只是删一行 —— 还要连带清掉磁盘上的脸照文件和
    （将来的）Milvus 向量（需求文档 9.4 的三处同步删除）。
    把「连带清掉了几张脸、实际删了几个文件、几个没删掉」回报出来，
    这个接口才可观测：出问题时不用去磁盘上猜干不干净。

    注意 files_failed > 0 时接口**依然算成功** —— 清理是尽力而为，
    数据库侧已经删干净了，剩下的孤儿文件只记在服务端日志里。
    """

    deleted: bool = Field(..., description="是否真的删到了学生（false = id 不存在，按约定静默成功）")
    student_id: int = Field(..., description="学生主键")
    student_no: str | None = Field(None, description="学号（脸照目录名）")
    face_count: int = Field(0, description="这次连带清掉的脸照张数")
    files_removed: int = Field(0, description="磁盘上实际删掉的文件数")
    files_failed: int = Field(0, description="没删掉的文件数（只记日志，不影响接口成功）")
