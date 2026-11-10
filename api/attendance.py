# -*- coding: utf-8 -*-
r"""
考勤接口（控制层，对应 Java 的 @RestController）

接口清单：
    POST /api/attendance/import   导入桌面识别引擎导出的 attendance.v1 JSON
    GET  /api/attendance          查询考勤（学号 / 时段 / 时间区间）
    GET  /api/attendance/summary  按时段汇总打卡人数（看板用）

【怎么用】

    桌面端（D:\face）导出：
        python tools/export_attendance.py --out att.json

    然后把这个文件原样 POST 过来：
        curl -X POST http://127.0.0.1:8000/api/attendance/import ^
             -H "Content-Type: application/json" ^
             -d @att.json

【幂等】
    同一份文件导两次，第二次全部记 duplicated，不会重复计数。
    所以「不确定导没导过」时，直接再导一次最省事。

【错误口径】
    schema 版本不支持      → 400（ValueError，由全局异常处理器包成统一响应）
    请求体结构不对（缺字段）→ 422（Pydantic 校验失败）
    学号对不上            → **不是错误**，计入 unmatched 并在响应里列出学号
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from api.deps import get_attendance_service
from common.response import ApiResponse, RespCode
from schemas import AttendanceImportIn, AttendanceImportResult, AttendanceOut
from service import AttendanceService

router = APIRouter(prefix="/api/attendance", tags=["考勤"])


@router.post(
    "/import",
    response_model=ApiResponse[AttendanceImportResult],
    summary="导入打卡记录（幂等）",
)
def import_attendance(
    payload: AttendanceImportIn,
    attendance_service: AttendanceService = Depends(get_attendance_service),
) -> ApiResponse[AttendanceImportResult]:
    """
    导入桌面端导出的打卡记录。

    重复导入是安全的：同一人同一时段只保留一条，重复的计入 duplicated。
    """
    try:
        result = attendance_service.import_attendance(payload)
    except ValueError as exc:
        # 格式版本不支持 —— 属于「这份文件不是给我吃的」，400
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    msg = f"入库 {result.imported} 条"
    if result.duplicated:
        msg += f"，重复跳过 {result.duplicated} 条"
    if result.unmatched:
        msg += f"，{result.unmatched} 条学号未匹配"
    return ApiResponse(code=RespCode.SUCCESS, message=msg, data=result)


@router.get("", response_model=ApiResponse[list[AttendanceOut]], summary="查询考勤")
def list_attendance(
    student_no: str | None = Query(None, max_length=20, description="学号（精确匹配）"),
    session: str | None = Query(None, max_length=32, description="时段，如 2026-11-10-AM"),
    since: str | None = Query(None, description="起始时间（2026-11-10 或 2026-11-10 08:00:00）"),
    until: str | None = Query(None, description="结束时间"),
    limit: int = Query(200, ge=1, le=1000, description="最多返回条数"),
    offset: int = Query(0, ge=0, description="偏移量"),
    attendance_service: AttendanceService = Depends(get_attendance_service),
) -> ApiResponse[list[AttendanceOut]]:
    """
    按条件查考勤，时间正序。

    不带任何条件时返回最近 200 条。
    """
    try:
        rows = attendance_service.list_attendances(
            student_no=student_no, session_key=session,
            since=since, until=until, limit=limit, offset=offset,
        )
    except ValueError as exc:
        # 时间格式认不出来 —— 不能静默当成"没筛选"，否则用户以为筛过了
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return ApiResponse(code=RespCode.SUCCESS, message="ok", data=rows)


@router.get("/summary", response_model=ApiResponse[dict], summary="按时段汇总")
def attendance_summary(
    session: str | None = Query(None, max_length=32, description="只看某个时段"),
    attendance_service: AttendanceService = Depends(get_attendance_service),
) -> ApiResponse[dict]:
    """
    每个时段有多少条打卡 —— 看板直接画柱子。

    注意这里数的是「记录条数」，不是「人数」。
    因为 (student_id, session_key) 唯一，同一时段同一个人只有一条，
    所以两个数在正常数据下是相等的；如果有人补卡（method=manual），
    才会出现一个时段多条 —— 那说明有异常，值得看一眼。
    """
    return ApiResponse(code=RespCode.SUCCESS, message="ok",
                       data=attendance_service.session_summary(session))
