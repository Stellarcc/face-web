# -*- coding: utf-8 -*-
r"""
人脸（脸照）接口（控制层，对应 Java 的 @RestController）

接口清单：
    POST /api/faces            上传一张脸照（multipart/form-data，字段名 file）+ student_id
    GET  /api/faces            查某学生的脸照列表（student_id）
    GET  /api/faces/delete     删除单张脸照（id = face_id）
    GET  /api/faces/engine     查人脸引擎状态（模型加载了没，排查用）

【为什么不用 RESTful 路径参数】
和 students.py 保持一致：本项目统一「不用路径参数」，资源标识一律走 query。
需求文档 10.1 写的是 POST /api/students/{id}/faces 这类路径参数写法，
但学生那 7 个接口已经按老师要求改成了 query 风格，这里跟着项目实际风格走，
不然同一个项目里两种风格混着用，后面加接口会分不清该学哪个。

【错误口径】
    学生不存在                        → 404
    不是图片 / 太大 / 超配额            → 400（Service 抛 ValueError，这里转 400）
    没检测到人脸 / 清晰度不足 / 人脸太小  → 400（同一套：Service 抛 ValueError）
    face_id 不存在                    → 404

【说明：detected 什么时候会是 null】
    人脸检测（insightface · buffalo_l）已接入，正常流程 detected 一定是 true。
    保留 null 只是为了万一将来检测服务不可用时，能如实表达「这次没做检测」，
    而不是被迫假报一个 true。

【为什么响应里的 512 维向量不返回给前端】
    向量是给 Milvus 做相似度检索用的，几百个浮点数发给浏览器没有任何用处，
    还白白撑大响应。所以只返回「维度是多少」「是否已落盘」，向量本身留在后端。
"""

from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from api.deps import get_face_service, get_student_service
from common.response import ApiResponse, RespCode
from core.face_engine import engine_status
from schemas import FaceDetectResult, FaceOut
from service import FaceService, StudentService

router = APIRouter(prefix="/api/faces", tags=["人脸录入"])


@router.get("/engine", response_model=ApiResponse[dict[str, Any]], summary="查人脸引擎状态")
def face_engine_status() -> ApiResponse[dict[str, Any]]:
    """
    人脸引擎（insightface）当前状态 —— 排查用。

    loaded=false 表示模型还没加载（第一次上传脸照时才会加载，这是正常的懒加载）。
    想看它真的加载出来，先调一次上传接口再回来看。
    """
    return ApiResponse(code=RespCode.SUCCESS, message="ok", data=engine_status())


@router.post(
    "",
    response_model=ApiResponse[FaceDetectResult],
    status_code=status.HTTP_201_CREATED,
    summary="上传一张脸照",
)
async def upload_face(
    student_id: int = Query(..., description="所属学生 id"),
    file: UploadFile = File(..., description="脸照图片（multipart/form-data，字段名 file）"),
    student_service: StudentService = Depends(get_student_service),
    face_service: FaceService = Depends(get_face_service),
) -> ApiResponse[FaceDetectResult]:
    # 查不到学生属于「资源不存在」，由控制层统一判 404（Service 不感知 HTTP）
    student = student_service.get_student(student_id)
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学生不存在")

    try:
        result = await face_service.upload_face(student, file)
    except ValueError as exc:
        # 图片类型不对 / 太大 / 超过脸照配额 等业务规则错误
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return ApiResponse(code=RespCode.SUCCESS, message="上传成功", data=result)


@router.get("", response_model=ApiResponse[list[FaceOut]], summary="查询某学生的脸照列表")
def list_faces(
    student_id: int = Query(..., description="学生 id"),
    student_service: StudentService = Depends(get_student_service),
    face_service: FaceService = Depends(get_face_service),
) -> ApiResponse[list[FaceOut]]:
    if student_service.get_student(student_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学生不存在")

    faces = face_service.list_faces(student_id)
    return ApiResponse(code=RespCode.SUCCESS, message="ok", data=faces)


@router.get("/delete", response_model=ApiResponse[FaceOut], summary="删除单张脸照")
def delete_face(
    face_id: int = Query(..., alias="id", description="脸照的 face_id（桥接 Milvus 的唯一键）"),
    face_service: FaceService = Depends(get_face_service),
) -> ApiResponse[FaceOut]:
    deleted = face_service.delete_face(face_id)
    if deleted is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="脸照不存在")

    # 把删掉的那条记录也返回，方便前端提示「删掉的是哪一张、何时录入的」
    return ApiResponse(code=RespCode.SUCCESS, message="删除成功", data=deleted)
