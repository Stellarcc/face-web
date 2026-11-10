# -*- coding: utf-8 -*-
r"""
学生接口（控制层，对应 Java 的 @RestController）

接口清单（见《学生接口文档》）：
    GET  /api/students               分页查询学生列表
    GET  /api/students/detail        按 id 查询单个学生
    GET  /api/students/detail_by_no  按学号查询
    POST /api/students/search        组合查询
    POST /api/students               新增（201）
    POST /api/students/update        修改
    GET  /api/students/delete        删除

本层职责：接参数 → 调 Service → 把结果包进 ApiResponse。
Service 抛的是 ValueError（业务规则错误），这里统一转成 HTTPException(400)，
再由 common/exceptions.py 的全局处理器转成统一 JSON。

【统一响应】所有接口都返回 {code, message, data}：
    - 成功：这里手动包 ApiResponse（Service 产数据，控制层负责响应格式）
    - 失败：抛 HTTPException，交给全局异常处理器包成同样的结构
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from api.deps import get_student_service
from common.response import ApiResponse, RespCode
from schemas import StudentCreate, StudentDeleteResult, StudentOut, StudentSearch, StudentUpdate
from service import StudentService

router = APIRouter(prefix="/api/students", tags=["学生管理"])


# ---------------------------------------------------------------------------
# 查询
# ---------------------------------------------------------------------------
@router.get("", response_model=ApiResponse[list[StudentOut]], summary="分页查询学生列表")
def list_students(
    skip: int = Query(0, ge=0, description="跳过条数"),
    limit: int = Query(20, ge=1, le=200, description="返回条数"),
    service: StudentService = Depends(get_student_service),
) -> ApiResponse[list[StudentOut]]:
    students = service.list_students(skip=skip, limit=limit)
    return ApiResponse(code=RespCode.SUCCESS, message="ok", data=students)


@router.get("/detail", response_model=ApiResponse[StudentOut], summary="按 id 查询单个学生")
def get_student_detail(
    student_id: int = Query(..., alias="id", description="学生主键"),
    service: StudentService = Depends(get_student_service),
) -> ApiResponse[StudentOut]:
    student = service.get_student(student_id)
    if student is None:
        # 抛出去由全局异常处理器包成 {code:404, message:"学生不存在", data:null}
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学生不存在")
    return ApiResponse(code=RespCode.SUCCESS, message="ok", data=student)


@router.get(
    "/detail_by_no",
    response_model=ApiResponse[StudentOut],
    summary="按学号查询学生",
)
def get_student_detail_by_no(
    student_no: str = Query(..., description="学号"),
    service: StudentService = Depends(get_student_service),
) -> ApiResponse[StudentOut]:
    student = service.get_student_by_no(student_no)
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学生不存在")
    return ApiResponse(code=RespCode.SUCCESS, message="ok", data=student)


@router.post(
    "/search",
    response_model=ApiResponse[list[StudentOut]],
    summary="组合查询学生",
)
def search_students(
    search: StudentSearch,
    service: StudentService = Depends(get_student_service),
) -> ApiResponse[list[StudentOut]]:
    students = service.search_students(search)
    return ApiResponse(code=RespCode.SUCCESS, message="ok", data=students)


# ---------------------------------------------------------------------------
# 新增 / 修改 / 删除
# ---------------------------------------------------------------------------
@router.post(
    "",
    response_model=ApiResponse[StudentOut],
    status_code=status.HTTP_201_CREATED,
    summary="新增学生",
)
def create_student(
    dto: StudentCreate,
    service: StudentService = Depends(get_student_service),
) -> ApiResponse[StudentOut]:
    try:
        student = service.create_student(dto)
    except ValueError as exc:
        # 业务规则错误（学号重复等）→ 400
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ApiResponse(code=RespCode.SUCCESS, message="新增成功", data=student)


@router.post(
    "/update",
    response_model=ApiResponse[StudentOut],
    summary="修改学生",
)
def update_student(
    dto: StudentUpdate,
    service: StudentService = Depends(get_student_service),
) -> ApiResponse[StudentOut]:
    try:
        student = service.update_student(dto)
    except ValueError as exc:
        # 学生不存在 → 400（按接口文档 1.5 错误码表）
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ApiResponse(code=RespCode.SUCCESS, message="修改成功", data=student)


@router.get("/delete", response_model=ApiResponse[StudentDeleteResult], summary="删除学生")
def delete_student(
    student_id: int = Query(..., alias="id", description="学生主键"),
    service: StudentService = Depends(get_student_service),
) -> ApiResponse[StudentDeleteResult]:
    """
    删除学生。

    按接口文档 2.7：**不校验 id 是否存在**，删不存在的 id 也返回成功
    （此时 data.deleted = false）。

    连带清理（需求文档 9.4 的三处同步删除）：SQLite faces 行 + 磁盘脸照文件
    +（将来的）Milvus 向量。清理是「尽力而为」—— data.files_failed > 0
    表示有文件没删掉，但数据库侧已经删干净，接口仍算成功。
    """
    result = service.delete_student(student_id)
    return ApiResponse(code=RespCode.SUCCESS, message="删除成功", data=result)
