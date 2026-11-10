# -*- coding: utf-8 -*-
"""
公告数据层（对应 Java 的 @Repository）

事务边界在 Service 层：只 add / flush / delete，**不 commit**。
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Notice
from schemas import NoticeUpdate


class NoticeRepository:
    def __init__(self, session: Session):
        self.session: Session = session

    # ------------------------------ 查 ------------------------------
    def get_by_id(self, notice_id: int) -> Notice | None:
        """按主键查询"""
        return self.session.get(Notice, notice_id)

    def list_all(self, skip: int = 0, limit: int = 20) -> list[Notice]:
        """分页查询（按发布时间倒序，新的在前）"""
        return list(
            self.session.scalars(
                select(Notice).order_by(Notice.created_at.desc()).offset(skip).limit(limit)
            )
        )

    # ------------------------------ 增 ------------------------------
    def create(self, notice: Notice) -> Notice:
        """新增（不 commit）"""
        self.session.add(notice)
        self.session.flush()
        self.session.refresh(notice)
        return notice

    # ------------------------------ 改 ------------------------------
    def update(self, notice_id: int, data: NoticeUpdate) -> Notice | None:
        """按 DTO 部分更新（本项目额外提供的便利方法，不 commit）"""
        notice = self.get_by_id(notice_id)
        if notice is None:
            return None
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(notice, field, value)
        self.session.flush()
        return notice

    # ------------------------------ 删 ------------------------------
    def delete(self, notice_id: int) -> None:
        """按主键删除（不 commit）"""
        notice = self.get_by_id(notice_id)
        if notice is not None:
            self.session.delete(notice)
            self.session.flush()
