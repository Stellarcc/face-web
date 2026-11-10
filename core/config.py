# -*- coding: utf-8 -*-
r"""
核心配置（对应 Java 的 application.yml）

目前只放「路径」和「上传限制」这类常量。
将来接 Milvus / insightface 时，连接串、模型目录、相似度阈值也放到这里，
保证「改配置只改一个文件」。

路径基准：本文件在 core/ 下，所以 parent.parent 才是项目根目录
（与 core/db.py 的算法一致，但根目录只在这里定义一次，db.py 从这里 import）。
"""

from pathlib import Path

# 项目根目录（与 .venv 同级）
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 数据目录
DATA_DIR = PROJECT_ROOT / "data"

# ---------------------------------------------------------------------------
# 脸照存储（需求文档 3.3 节：脸照图片按学号分目录存在文件系统，SQLite 只存元数据）
#   磁盘上：data/faces/<学号>/<文件名>.jpg
#   DB 里 ：faces.image_path = FACES_URL_PREFIX + /<学号>/<文件名>.jpg
#           —— 直接就是「能当图片 URL 用」的路径，前端 <img :src> 即可。
#           main.py 会把 FACES_DIR 挂到 FACES_URL_PREFIX 上（StaticFiles）。
# ---------------------------------------------------------------------------
FACES_DIR = DATA_DIR / "faces"
FACES_URL_PREFIX = "/static/faces"

# ---------------------------------------------------------------------------
# 上传限制
# ---------------------------------------------------------------------------
# 单张脸照最大 5MB（手机/笔记本摄像头拍出来的 jpg 一般 100~500KB，够用）
MAX_FACE_IMAGE_BYTES = 5 * 1024 * 1024

# 允许的图片类型 → 落盘时用的扩展名
ALLOWED_IMAGE_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

# 一个学生最多能录几张脸（需求文档只说「多脸」，这里给个上限防止误操作灌满磁盘）
MAX_FACES_PER_STUDENT = 10

# ---------------------------------------------------------------------------
# 人脸引擎（insightface · buffalo_l）
# ---------------------------------------------------------------------------
FACE_ENGINE_MODEL = "buffalo_l"

# 只加载真正要用的两个模块：
#   detection   —— 出人脸框 + 5 点关键点（用来判断「图里有没有脸」）
#   recognition —— 出 512 维特征向量（将来写 Milvus 用）
# 不加载 landmark_2d_106 / genderage：本项目用不到，白占内存和加载时间。
FACE_ENGINE_MODULES: tuple[str, ...] = ("detection", "recognition")

# 检测网络的输入尺寸。640x640 是官方推荐值；调小更快但小脸容易漏检。
FACE_DET_SIZE: tuple[int, int] = (640, 640)

# 特征向量维度（ArcFace 的 512 维，与 Milvus 集合定义一致）
FACE_EMBEDDING_DIM = 512

# ---------------------------------------------------------------------------
# 质量把关（需求文档 7.6：无脸 / 模糊直接拒收并反馈）
# ---------------------------------------------------------------------------
# 检测置信度下限。低于它就当作「没拍清楚」，让用户重拍而不是收下一张废图。
FACE_DET_SCORE_MIN = 0.5

# 人脸框最短边的像素下限。防止「人在很远的背景里」也被当成合格录入照。
FACE_MIN_BOX_PX = 80
