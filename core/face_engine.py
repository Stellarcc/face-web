# -*- coding: utf-8 -*-
r"""
人脸引擎（insightface 单例，模型常驻内存）

对应需求文档 6.1 节规划里的 core/face_engine.py。

【为什么必须做成单例】
  buffalo_l 模型一共 188MB，加载一次约 1.6 秒。
  如果每个请求都新建一个 FaceAnalysis，上传一张脸就要多等 1.6 秒，
  内存也会被反复吃掉 —— 所以进程内只加载一次，之后所有请求复用同一份。

【为什么放在 core/ 而不是 service/】
  它跟数据库连接一样属于「与业务无关的基础设施」：
  职责只有一句 —— 把一张图变成「有没有脸 / 脸在哪 / 512 维向量是多少」。
  业务规则（配额、无脸拒收、只取最大脸、阈值、落盘、改 face_status）
  全都在 service 层，这里不掺和。

【懒加载】
  不在 import 时加载模型：
    1) 否则 uvicorn --reload 每次重启都要等模型加载完，开发时很痛苦；
    2) 不碰检测的功能（比如学生 CRUD）不该付这个代价。
  第一次真正用到时才加载 —— 首张上传会多花约 1.6 秒，之后就快了。

【并发】
  onnxruntime 的 InferenceSession 不是线程安全的，所以推理用一把锁串行化。
  单机单人录入场景下完全够用；将来要并发再考虑多 session / 多进程。
"""

import logging
import threading
from typing import Any

import numpy as np

from core.config import (
    FACE_DET_SIZE,
    FACE_ENGINE_MODEL,
    FACE_ENGINE_MODULES,
)

logger = logging.getLogger(__name__)

_load_lock = threading.Lock()  # 保证模型只加载一次
_infer_lock = threading.Lock()  # 串行化推理（onnxruntime session 非线程安全）

_app: Any = None


def _build() -> Any:
    """真正加载模型。只应在 _load_lock 保护下调用。"""
    # 延迟导入：insightface 会连带拉起 onnxruntime，不碰检测就不该付这个代价
    from insightface.app import FaceAnalysis

    logger.info("正在加载 insightface 模型 %s（首次约 1~2 秒）...", FACE_ENGINE_MODEL)
    app = FaceAnalysis(
        name=FACE_ENGINE_MODEL,
        allowed_modules=list(FACE_ENGINE_MODULES),
        providers=["CPUExecutionProvider"],
    )
    # ctx_id=-1 表示用 CPU；det_size 是检测网络的输入尺寸，640x640 是官方推荐值
    app.prepare(ctx_id=-1, det_size=FACE_DET_SIZE)
    logger.info("模型加载完成，启用模块: %s", sorted(app.models.keys()))
    return app


def get_face_engine() -> Any:
    """拿引擎单例（第一次调用时才加载模型）"""
    global _app
    if _app is None:
        with _load_lock:
            if _app is None:  # 双重检查：并发时也只有第一个真正加载
                _app = _build()
    return _app


def detect_faces(image_bgr: np.ndarray) -> list[Any]:
    """
    检测图里所有的脸，返回 insightface 的 Face 对象列表。

    每个 Face 对象上有：
        bbox             np.ndarray  [x1, y1, x2, y2]
        det_score        float       检测置信度 0~1
        kps              np.ndarray  (5, 2) 五点关键点（双眼/鼻尖/双嘴角）
        normed_embedding np.ndarray  (512,) 已 L2 归一化的特征向量
        embedding        np.ndarray  (512,) 原始特征向量

    注意：本函数只管「检出几张脸」，不做任何取舍 ——
          「只取最大脸」「置信度不够就拒收」属于业务规则，在 service 层。
    """
    app = get_face_engine()
    with _infer_lock:
        return list(app.get(image_bgr))


def engine_status() -> dict[str, Any]:
    """给接口/排查用：模型加载了没、用的哪个包、启用了哪些模块"""
    loaded = _app is not None
    return {
        "loaded": loaded,
        "model": FACE_ENGINE_MODEL,
        "modules": sorted(_app.models.keys()) if loaded else [],
        "det_size": list(FACE_DET_SIZE),
        "providers": ["CPUExecutionProvider"],
    }
