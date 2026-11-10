# -*- coding: utf-8 -*-
r"""
应用入口（对应 Spring Boot 的启动类）

职责：创建 FastAPI 应用、装配路由与异常处理器、挂载脸照静态目录。

启动方式（必须在本项目根目录下执行）：
    .venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000

启动后：
    接口文档（Swagger UI）: http://127.0.0.1:8000/docs
    Base URL             : http://127.0.0.1:8000
    脸照静态目录          : http://127.0.0.1:8000/static/faces/<学号>/<文件名>.jpg
"""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from api import attendance, faces, students
from common.exceptions import register_exceptions
from core.config import FACES_DIR, FACES_URL_PREFIX

app = FastAPI(
    title="学生刷脸考勤系统",
    description="第二阶段：学生信息管理 + 人脸录入 + 桌面端打卡记录导入",
    version="0.2.0",
)

# 装配路由
app.include_router(students.router)
app.include_router(faces.router)
app.include_router(attendance.router)

# 脸照静态目录：把 data/faces 挂到 /static/faces，
# 这样 faces.image_path（存的就是这个前缀下的路径）能直接喂给前端的 <img :src>。
# StaticFiles 要求目录必须先存在，所以启动时确保它建好。
FACES_DIR.mkdir(parents=True, exist_ok=True)
app.mount(FACES_URL_PREFIX, StaticFiles(directory=FACES_DIR), name="faces-static")

# 装配横切层：全局异常处理器（统一异常出口，见 common/exceptions.py）
register_exceptions(app)


@app.get("/", tags=["首页"], summary="健康检查")
def index() -> dict[str, str]:
    """确认服务是否活着"""
    return {"message": "学生刷脸考勤系统 API 已启动", "docs": "/docs"}
