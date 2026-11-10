# -*- coding: utf-8 -*-
"""
考勤 DTO（对应 Java 的 DTO / VO）

三组：
    AttendanceRecordIn     —— 导入时单条记录（对应桌面端导出的 records[i]）
    AttendanceImportIn     —— 导入整包（attendance.v1 信封）
    AttendanceOut          —— 查询返回
    AttendanceImportResult —— 导入结果统计
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

# 当前支持的导入格式版本。桌面端导出时写的就是这个值。
# 加版本号是为了以后加字段时能识别老客户端，而不是靠用户猜。
SUPPORTED_SCHEMA = "attendance.v1"


class AttendanceRecordIn(BaseModel):
    """
    单条打卡记录。

    字段与桌面识别引擎（D:\\face）`export_attendance.py` 的输出一一对应。
    name / class_name / major 只是随行附送的信息，**入库不用** ——
    它们是给人看导出文件用的，本库以 student_no 为准去查学生。
    """

    student_no: str = Field(..., max_length=20, description="学号（连接键）")
    name: str | None = Field(None, description="姓名（仅参考，入库不使用）")
    class_name: str | None = Field(None, description="班级（仅参考）")
    major: str | None = Field(None, description="专业（仅参考）")

    ts: datetime = Field(..., description="打卡时间，如 2026-11-10 08:01:02")
    session_key: str = Field(..., max_length=32, description="时段，如 2026-11-10-AM")
    method: str = Field("face", max_length=16, description="打卡方式：face / card / manual")

    similarity: float | None = Field(None, description="1:N 最高相似度")
    runner_up_sim: float | None = Field(None, description="次高相似度（诊断用）")
    gap: float | None = Field(None, description="similarity − runner_up_sim")
    sharpness: float | None = Field(None, description="清晰度（归一化后拉普拉斯方差）")
    brightness: float | None = Field(None, description="亮度（灰度均值）")


class AttendanceImportIn(BaseModel):
    """
    导入整包（桌面端导出的 JSON 原样提交即可）。

    schema 字段会被校验：只认 attendance.v1。
    不做「猜格式」的兼容 —— 认不出来就明确拒绝，比默默导错强。
    """

    schema_name: str = Field(
        SUPPORTED_SCHEMA, alias="schema",
        description=f"格式版本，当前只支持 {SUPPORTED_SCHEMA}",
    )
    source: str | None = Field(None, description="来源标识，如 desktop-face-engine")
    exported_at: str | None = Field(None, description="导出时间（仅记录，不参与校验）")
    count: int | None = Field(None, description="记录条数（仅参考，以 records 实际长度为准）")
    records: list[AttendanceRecordIn] = Field(
        ..., min_length=1, description="打卡记录列表"
    )

    model_config = ConfigDict(populate_by_name=True)


class AttendanceOut(BaseModel):
    """查询返回的一条考勤记录（联了学生姓名/班级，前端不用再查一次）"""

    id: int
    student_id: int
    student_no: str
    student_name: str | None = Field(None, description="学生姓名（联表取）")
    class_name: str | None = Field(None, description="班级（联表取）")

    ts: datetime
    session_key: str
    method: str

    similarity: float | None = None
    runner_up_sim: float | None = None
    gap: float | None = None
    sharpness: float | None = None
    brightness: float | None = None

    source: str
    imported_at: datetime


class AttendanceImportResult(BaseModel):
    """
    导入结果。

    ★ unmatched 单独列出来，而不是简单算进 errors：
      学号对不上通常不是「数据坏了」，而是「这个学生还没在 Web 端建档」。
      把它当成错误会让人去查格式问题，方向就错了。
    """

    schema_version: str = Field(..., description="实际处理的格式版本")
    total: int = Field(..., description="提交的记录条数")
    imported: int = Field(..., description="新入库条数")
    duplicated: int = Field(..., description="已存在（同学号同时段），跳过")
    unmatched: int = Field(..., description="学号在库里找不到对应学生，跳过")
    invalid: int = Field(..., description="字段非法，未能入库")

    unmatched_student_nos: list[str] = Field(
        default_factory=list, description="对不上的学号（去重，最多 50 个）"
    )
    invalid_reasons: list[str] = Field(
        default_factory=list, description="非法记录的原因（最多 10 条）"
    )
