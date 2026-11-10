# -*- coding: utf-8 -*-
r"""
核心基础设施 · 数据库连接与会话管理（SQLAlchemy 2.0）

本模块负责：
  1. engine        —— 连接池
  2. SessionLocal  —— 会话工厂
  3. session_scope —— 会话上下文管理器（自动 commit / rollback）
  4. get_db        —— 会话依赖生成器（给 FastAPI 的 Depends 预留）

【文件分工】
  core/db.py        →  engine + SessionLocal + session_scope + get_db
  models/base.py    →  Base（实体基类）+ LocalDateTime（自定义时间类型）
"""

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from core.config import DATA_DIR

# ---------------------------------------------------------------------------
# 路径：data/db.sqlite
#   根目录与 data 目录统一定义在 core/config.py，这里不再自己算一遍 ——
#   避免「两处各写一份根路径」，将来改目录时漏掉一边。
# ---------------------------------------------------------------------------
DB_PATH = DATA_DIR / "db.sqlite"

# SQLite 的 URL 规则：sqlite:/// 后面跟路径，绝对路径要写 4 个斜杠。
# 这里用 as_posix() 把 Windows 的 \ 统一成 /，避免反斜杠被当成转义符。
DATABASE_URL = f"sqlite:///{DB_PATH.as_posix()}"

# ---------------------------------------------------------------------------
# engine：连接池。
#   echo=False 不打印 SQL；调成 True 后每执行一条 SQL 都会打到控制台，
#   学习期强烈建议临时打开，能直观看到 ORM 到底生成了什么 SQL。
# ---------------------------------------------------------------------------
engine = create_engine(DATABASE_URL, echo=False)


# PRAGMA foreign_keys 是「每连接」生效且默认关闭的（详见 schema.sql 头部注释）。
# 用 connect 事件挂到每个物理连接上：事件发生在任何事务之前，所以一定生效。
@event.listens_for(engine, "connect")
def _enable_sqlite_foreign_keys(
    dbapi_conn: sqlite3.Connection, _connection_record: object
) -> None:
    cursor = dbapi_conn.cursor()
    # 用 _ 接收是为了显式表明：这里只在意「执行」这个动作，不需要 execute 返回的 Cursor
    _ = cursor.execute("PRAGMA foreign_keys = ON")
    cursor.close()


# ---------------------------------------------------------------------------
# Session 工厂
#   autoflush=False        ：执行查询前不自动 flush，避免意料之外的 INSERT
#   expire_on_commit=False ：commit 后对象属性不过期，取属性不必再查一次库
# ---------------------------------------------------------------------------
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """
    会话上下文管理器。用法：

        with session_scope() as session:
            session.add(obj)     # 代码块正常结束 -> 自动 commit
                                 # 中途抛异常     -> 自动 rollback

    Java 对照：相当于帮你管好了事务边界，不用手写 try / catch / rollback。
    """
    session: Session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db() -> Generator[Session, None, None]:
    """
    会话依赖生成器（当前阶段用不到，为接入 FastAPI 预留）。

    将来在路由里这样用：

        from fastapi import Depends
        from core.db import get_db

        @app.get("/students")
        def list_students(db: Session = Depends(get_db)):
            ...

    和 session_scope 的区别：这里不自动 commit，
    增删改由路由自己决定何时提交（FastAPI 的常见做法）。
    """
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
