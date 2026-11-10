# -*- coding: utf-8 -*-
r"""
人脸（脸照）业务层（对应 Java 的 @Service）

本层编排「上传一张脸照」的完整过程：

    校验类型 → 大小 → 文件头 → 配额
      → 人脸检测（insightface）→ 无脸 / 模糊 / 太小直接拒收，只取最大脸
      → 提取 512 维特征向量
      → 落盘（图片 + 向量 .npy）→ 写 faces 表 → 改 students.face_status → commit

【为什么这些事必须放业务层】
  repository 只认数据库里的一张表。而这里是「跑模型 + 存文件 + 写两张表 + 改状态位」
  的跨资源编排，中间任何一步失败都要回退（数据库靠 rollback，磁盘文件靠手动删）。
  事务边界也在本层 —— repository 只 add / flush / delete，**不 commit**。

【检测接入情况（2026-09-24 已接）】
  insightface · buffalo_l，在 core/face_engine.py 里做成单例常驻内存。
  引擎只负责给出「有没有脸 / 脸在哪 / 512 维向量是多少」；
  「无脸拒收、置信度阈值、最小人脸像素、只取最大脸、数量配额」这些
  **业务规则全部在本层** —— 这样换引擎也不用改规则。

【向量暂存，Milvus 待接入】
  512 维向量暂时以 .npy 存在图片旁边（同目录、同文件名，只换扩展名）。
  这是**过渡产物**：不用改表结构就能把向量持久化下来，
  等 Milvus 接上后可以直接读这些 .npy 批量灌进集合，不用重跑推理。

【删除时的一致性（需求文档 9.4 的三处同步删除）】
  两条删除路径都由本层负责编排：
    · 删单张脸照 —— delete_face
    · 删学生     —— purge_student_faces（由 StudentService 在删库 commit 之后调用）
  「三处」分别是：
    a) SQLite faces 行            —— 删单张的本层直接删；删学生的靠外键级联
    b) 磁盘脸照文件 + .npy 向量    —— 本层负责（删学生时按学号整目录清）
    c) Milvus 里的向量             —— 统一走 FaceRepository.delete_vector，
                                      当前是空实现，接入 Milvus 后自动生效
"""

import logging
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from fastapi import UploadFile

from core.config import (
    ALLOWED_IMAGE_TYPES,
    FACES_DIR,
    FACES_URL_PREFIX,
    FACE_DET_SCORE_MIN,
    FACE_EMBEDDING_DIM,
    FACE_MIN_BOX_PX,
    MAX_FACE_IMAGE_BYTES,
    MAX_FACES_PER_STUDENT,
)
from core.face_engine import detect_faces
from models import Face
from repository import FaceRepository, StudentRepository
from schemas import FaceDetectResult, FaceOut

logger = logging.getLogger(__name__)

# 学号会直接当目录名用，必须挡掉路径穿越（例如 ../../ 之类），只放行常见字符
_SAFE_STUDENT_NO = re.compile(r"^[0-9A-Za-z_-]{1,20}$")


class FaceService:
    """构造时注入两个 Repository（对应 Java 的 @Autowired）"""

    def __init__(self, face_repo: FaceRepository, student_repo: StudentRepository):
        self.face_repo: FaceRepository = face_repo
        self.student_repo: StudentRepository = student_repo

    # ==================================================================
    # 查
    # ==================================================================
    def list_faces(self, student_id: int) -> list[FaceOut]:
        """查某个学生的全部脸照（按入库顺序）"""
        faces = self.face_repo.list_by_student(student_id)
        return [FaceOut.model_validate(obj=f) for f in faces]

    def list_face_ids(self, student_id: int) -> list[int]:
        """
        取某个学生的全部 face_id。

        专门给「删学生」用：**必须在删学生之前调用** ——
        学生一删，faces 行会被外键级联清掉，这些 face_id 就再也查不到了，
        Milvus 里对应的向量也就永远找不回来（只能全库扫）。
        """
        return [f.face_id for f in self.face_repo.list_by_student(student_id)]

    # ==================================================================
    # 增
    # ==================================================================
    async def upload_face(self, student, file: UploadFile) -> FaceDetectResult:
        """
        上传一张脸照。

        student 由控制层查好后传进来 —— 查不到学生属于「资源不存在」，
        由控制层统一抛 404，本层不感知 HTTP 状态码。

        校验顺序是刻意的：**先把便宜的都查完，最后才跑模型**。
        模型推理要 0.5~1 秒，能用微秒级检查提前挡掉的（类型/大小/文件头/配额）
        就不该浪费在推理上。
        """
        suffix = self._check_content_type(file)
        data = await file.read()
        self._check_size(data)
        self._check_magic(data, suffix)
        self._check_quota(student.id)

        # ---- 人脸检测 + 提 512 维向量（不合格在这里抛 ValueError，控制层转 400）----
        face_obj, embedding, faces_in_image = self._detect_and_extract(data)

        # ---- 落盘：图片一份，向量一份 ----
        saved_path = self._save_to_disk(student.student_no, data, suffix)
        npy_path = self._save_embedding(saved_path, embedding)
        image_path = self._to_url_path(student.student_no, saved_path.name)

        # ---- 写库 ----
        try:
            face = self._register(student.id, image_path)
        except Exception:
            # 写库失败就把刚落盘的两个文件都删掉，别留孤儿文件；数据库回滚由这里负责
            self._remove_file(saved_path)
            self._remove_file(npy_path)
            self.face_repo.session.rollback()
            logger.exception("脸照入库失败，已回滚并清理文件: %s", saved_path)
            raise

        kps = getattr(face_obj, "kps", None)

        return FaceDetectResult(
            detected=True,
            face_id=face.face_id,
            student_id=face.student_id,
            image_path=face.image_path,
            created_at=face.created_at,
            face_status=1,
            face_count=self.face_repo.count_by_student(student.id),
            faces_in_image=faces_in_image,
            det_score=float(face_obj.det_score),
            bbox=[float(v) for v in face_obj.bbox],
            kps=[[float(v) for v in p] for p in kps] if kps is not None else None,
            embedding_dim=int(embedding.shape[0]),
            embedding_saved=npy_path is not None,
            note=(
                "人脸检测已接入（insightface · buffalo_l）；"
                "512 维向量暂存为图片旁的 .npy，Milvus 待接入"
            ),
        )

    # ==================================================================
    # 删
    # ==================================================================
    def delete_face(self, face_id: int) -> FaceOut | None:
        """
        删除单张脸照：删表行 + 删磁盘文件（图片和旁边的 .npy 向量）。
        如果删掉这张后该学生一张脸都不剩了，把 face_status 摁回 0（未录入）。
        返回被删掉的那条记录（给调用方做提示用）；face_id 不存在则返回 None。
        """
        face = self.face_repo.get_by_face_id(face_id)
        if face is None:
            return None

        snapshot = FaceOut.model_validate(obj=face)
        student_id = face.student_id
        disk_path = self._disk_path_of(face.image_path)
        # 向量是跟图片同名的 .npy，路径直接从图片路径推出来
        npy_path = disk_path.with_suffix(".npy") if disk_path else None

        # a) 删表行
        self.face_repo.delete_by_face_id(face_id)

        # b) 同步状态位：没脸照了就回到「未录入」
        if self.face_repo.count_by_student(student_id) == 0:
            self.student_repo.set_face_status(student_id, 0)

        self.face_repo.session.commit()

        # c) 磁盘文件放在 commit 之后删：
        #    万一 commit 失败，文件还在，不会出现「记录没了、图也丢了」的两头空
        self._remove_file(disk_path)
        self._remove_file(npy_path)  # 图片旁边的 512 维向量一起删，别留孤儿向量

        # d) 第三处：Milvus 向量（当前是空实现，接入 Milvus Lite 后自动生效）
        self.face_repo.delete_vector(face_id)

        return snapshot

    def purge_student_faces(self, student_no: str, face_ids: list[int]) -> dict[str, Any]:
        """
        清掉**一个学生的全部脸照外部资源**：磁盘目录（图片 + .npy）+ Milvus 向量。

        由 StudentService.delete_student 在「删库并 commit 之后」调用 ——
        那时学生行和 faces 行都已经没了，所以本方法只收拾外部资源，不碰数据库。

        【三条硬约束，改动时别破坏】
          1. 不碰数据库、不 commit —— 事务边界归 StudentService，
             这里若 commit 会把它的事务切碎。
          2. 全容错：任何一步失败只记 warning，绝不抛出去 ——
             接口不该因为一个文件被资源管理器占用就变成 500。
          3. 幂等：目录不存在、向量不存在都算正常，重复调用无副作用。

        参数：
          student_no —— 学号，脸照目录名就是它
          face_ids   —— 该学生的 face_id 列表，**必须在删学生之前采集**
                        （见 FaceService.list_face_ids 的说明）
        """
        removed = 0
        failed: list[str] = []

        # a) 磁盘：按学号整目录删。比逐张按 image_path 删更彻底 ——
        #    还能兜住「图片落了盘但写库失败」这类没进数据库的残留。
        try:
            folder = self._student_dir(student_no)
        except ValueError as exc:
            # 学号含不安全字符（正常流程在前面就挡住了，这里只是兜底）
            folder = None
            failed.append(f"学号目录名不合法：{student_no}")
            logger.warning("学生 %r 的学号不能作目录名，跳过磁盘清理: %s", student_no, exc)

        if folder is not None and folder.exists():
            # 逐个文件删，**不用 shutil.rmtree**：批量删除容易被安全策略整体拦下，
            # 逐个删能「删一个算一个」，并把失败的精确定位到文件。
            for path in sorted(folder.iterdir()):
                if path.is_dir():
                    # 正常只会有一层文件；万一混进子目录就不动它，只记一笔
                    failed.append(str(path))
                    continue
                try:
                    path.unlink()
                    removed += 1
                except OSError as exc:
                    failed.append(str(path))
                    logger.warning("脸照文件删除失败，磁盘上可能留孤儿: %s (%s)", path, exc)
            try:
                folder.rmdir()
            except OSError as exc:
                # 目录非空（上面有删不掉的文件）或已被移走，两种都只记日志
                failed.append(str(folder))
                logger.warning("脸照目录未能删除: %s (%s)", folder, exc)

        # b) 第三处：Milvus 向量。当前是空实现（见 FaceRepository.delete_vector），
        #    接入 Milvus Lite 后这里一行都不用改，自动生效。
        for face_id in face_ids:
            self.face_repo.delete_vector(face_id)

        if failed:
            logger.warning(
                "学生 %s 的外部资源有 %d 项没清干净（数据库侧已删，不受影响）: %s",
                student_no, len(failed), failed,
            )
        else:
            logger.info(
                "已清理学生 %s 的脸照资源：%d 个文件、%d 个向量",
                student_no, removed, len(face_ids),
            )

        return {
            "student_no": student_no,
            "files_removed": removed,
            "files_failed": len(failed),
        }

    # ==================================================================
    # 内部：校验
    # ==================================================================
    def _check_content_type(self, file: UploadFile) -> str:
        """按 content_type 判断图片类型，返回落盘要用的扩展名"""
        ctype = (file.content_type or "").lower()
        suffix = ALLOWED_IMAGE_TYPES.get(ctype)
        if suffix is None:
            allow = "、".join(sorted({v.lstrip(".").upper() for v in ALLOWED_IMAGE_TYPES.values()}))
            raise ValueError(f"不支持的图片类型「{ctype or '未知'}」，只接受 {allow}")
        return suffix

    def _check_size(self, data: bytes) -> None:
        if not data:
            raise ValueError("上传的文件是空的，请重新拍照或换一张图片")
        if len(data) > MAX_FACE_IMAGE_BYTES:
            limit_mb = MAX_FACE_IMAGE_BYTES // (1024 * 1024)
            actual_mb = len(data) / 1024 / 1024
            raise ValueError(f"图片太大了（{actual_mb:.1f}MB），单张不能超过 {limit_mb}MB")

    def _check_magic(self, data: bytes, suffix: str) -> None:
        """
        按文件头（magic bytes）确认这真的是图片。

        为什么不能只信 content_type：那是客户端自己填的，改个后缀就能塞任意文件进来。
        在读进内存的字节上做这一层判断，才算真的校验过。

        注意分工：这里只保证「是张图」；「图里有没有人脸」是下一步
        _detect_and_extract 的职责。两层都留着 —— 微秒级的字节检查先挡一道，
        别把明显不是图片的东西喂给模型（模型推理要 0.5~1 秒）。
        """
        head = data[:16]
        if suffix == ".jpg":
            ok = head.startswith(b"\xff\xd8\xff")
        elif suffix == ".png":
            ok = head.startswith(b"\x89PNG\r\n\x1a\n")
        elif suffix == ".webp":
            ok = head.startswith(b"RIFF") and head[8:12] == b"WEBP"
        else:
            ok = False

        if not ok:
            raise ValueError("文件内容不是有效的图片，请重新拍照或换一张图片")

    def _check_quota(self, student_id: int) -> None:
        current = self.face_repo.count_by_student(student_id)
        if current >= MAX_FACES_PER_STUDENT:
            raise ValueError(
                f"该学生已录入 {current} 张脸照，一个学生最多 {MAX_FACES_PER_STUDENT} 张"
            )

    # ==================================================================
    # 内部：人脸检测（insightface）
    # ==================================================================
    def _detect_and_extract(self, data: bytes) -> tuple[Any, np.ndarray, int]:
        """
        把「一张图的字节」变成「最合格的那张脸 + 512 维向量 + 图里共几张脸」。

        不合格全部抛 ValueError（控制层翻成 400，消息直接给前端看）：
          - 图解不开        → 文件坏了
          - 一张脸都没有     → 需求文档 7.6「无脸直接拒收」
          - 置信度低于阈值   → 拍糊了 / 光线太差
          - 人脸框太小       → 人在很远的背景里，不该当录入照

        需求文档 7.6 要求「只取最大脸」：多张脸时按 bbox 面积取最大的那张，
        其余忽略、不报错 —— 比如在合影里给某个人录脸，是合理场景。
        """
        img = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("图片内容解不开（可能已损坏），请重新拍照或换一张图片")

        faces = detect_faces(img)
        if not faces:
            raise ValueError("没有检测到人脸。请正对镜头、光线充足、不要遮挡面部，然后重拍")

        # 只取最大脸：bbox = [x1, y1, x2, y2]，面积按外接矩形算
        biggest = max(
            faces,
            key=lambda f: float(f.bbox[2] - f.bbox[0]) * float(f.bbox[3] - f.bbox[1]),
        )
        box_w = float(biggest.bbox[2] - biggest.bbox[0])
        box_h = float(biggest.bbox[3] - biggest.bbox[1])
        score = float(biggest.det_score)

        if score < FACE_DET_SCORE_MIN:
            raise ValueError(
                f"检测到人脸但清晰度不够（置信度 {score:.2f}，要求 ≥ {FACE_DET_SCORE_MIN}）。"
                "请靠近镜头、保证光线充足后重拍"
            )
        if min(box_w, box_h) < FACE_MIN_BOX_PX:
            raise ValueError(
                f"人脸太小（{int(box_w)}×{int(box_h)} 像素，最短边要求 ≥ {FACE_MIN_BOX_PX} 像素）。"
                "请靠近镜头再拍"
            )

        # 优先用已 L2 归一化的向量：Milvus 用 COSINE 度量时，归一化向量最省事
        raw = getattr(biggest, "normed_embedding", None)
        if raw is None:
            raw = getattr(biggest, "embedding", None)
        if raw is None:
            raise ValueError("没能提取到人脸特征向量，请重新拍照")

        embedding = np.asarray(raw, dtype=np.float32).reshape(-1)
        if embedding.shape[0] != FACE_EMBEDDING_DIM:
            raise ValueError(
                f"特征向量维度异常：{embedding.shape[0]}（期望 {FACE_EMBEDDING_DIM}）"
            )

        logger.info(
            "检测到 %d 张脸，取最大脸 %.0fx%.0f，置信度 %.3f",
            len(faces),
            box_w,
            box_h,
            score,
        )
        return biggest, embedding, len(faces)

    # ==================================================================
    # 内部：落盘
    # ==================================================================
    def _student_dir(self, student_no: str) -> Path:
        """按学号分目录（需求文档 3.3 节），并挡掉路径穿越"""
        if not _SAFE_STUDENT_NO.match(student_no or ""):
            raise ValueError(f"学号「{student_no}」含不安全字符，无法作为脸照目录名")
        return FACES_DIR / student_no

    def _save_to_disk(self, student_no: str, data: bytes, suffix: str) -> Path:
        folder = self._student_dir(student_no)
        folder.mkdir(parents=True, exist_ok=True)
        # 文件名用「时间戳 + 4 位随机」，既看得懂又不会重名
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = folder / f"{stamp}-{uuid.uuid4().hex[:4]}{suffix}"
        path.write_bytes(data)
        return path

    def _to_url_path(self, student_no: str, filename: str) -> str:
        """磁盘路径 → 可当图片 URL 用的路径（一律用正斜杠，别用 Windows 的反斜杠）"""
        return f"{FACES_URL_PREFIX}/{student_no}/{filename}"

    def _save_embedding(self, image_path: Path, embedding: np.ndarray) -> Path | None:
        """
        把 512 维向量存成图片旁边的 .npy（同目录、同文件名，只换扩展名）。

        为什么：Milvus 还没接入，但不想让"刚算出来的向量"白算一遍。
        存成 .npy 后，将来接 Milvus 可以直接读这些文件批量灌进集合，不用重跑推理。
        路径能从 image_path 直接推出来，所以**不需要改数据库表结构**。
        存失败不算致命（图片和数据库记录都已经有了），记日志并返回 None。
        """
        try:
            npy_path = image_path.with_suffix(".npy")
            np.save(npy_path, embedding)
            return npy_path
        except OSError as exc:
            logger.warning("特征向量落盘失败（不影响脸照入库）: %s (%s)", image_path, exc)
            return None

    def _disk_path_of(self, image_path: str | None) -> Path | None:
        """DB 里存的 URL 路径 → 磁盘真实路径（用于删除）"""
        if not image_path:
            return None
        prefix = FACES_URL_PREFIX + "/"
        if not image_path.startswith(prefix):
            logger.warning("image_path 前缀不是 %s，跳过磁盘删除: %s", prefix, image_path)
            return None
        return FACES_DIR / image_path[len(prefix) :]

    def _remove_file(self, path: Path | None) -> None:
        """删磁盘文件。删不掉只记日志，不让整个请求失败"""
        if path is None:
            return
        try:
            if path.exists():
                path.unlink()
        except OSError as exc:
            logger.warning("脸照文件删除失败，磁盘上可能有孤儿文件: %s (%s)", path, exc)

    # ==================================================================
    # 内部：写库
    # ==================================================================
    def _register(self, student_id: int, image_path: str) -> Face:
        """
        写 faces 表 + 把 students.face_status 置 1 + commit。
        这两步在同一个事务里，要么都成功要么都回滚。
        """
        face = Face(
            face_id=self.face_repo.next_face_id(),  # 桥接 Milvus 的主键
            student_id=student_id,
            image_path=image_path,
        )
        self.face_repo.create(face)  # flush + refresh，拿到 id / created_at
        self.student_repo.set_face_status(student_id, 1)
        self.face_repo.session.commit()
        return face
