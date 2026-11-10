# -*- coding: utf-8 -*-
"""
所有 ORM 实体的基类，通过它统一建表、映射。

对应 Java 里各个 @Entity 共同继承的那个父类。

【职责边界：字段映射归 ORM，建库不归 ORM】
建库属于「项目初始化工作」，由程序员或运维人员执行一次即可 ——
本项目的方式是运行 tools/init_db.py，由它执行 data/schema.sql 完成建库。

因此 ORM 层不承担、也不要添加任何建库逻辑：
  · 不要调用 Base.metadata.create_all(...)
  · 不要写 init_db() 之类的建库函数

两个理由：
  1. 职责上：建库是初始化 / 运维动作，不属于应用运行时的职责；
  2. 技术上：schema.sql 里还有触发器和索引，create_all 表达不了这些，
     用它建出来的表会和 schema.sql 不一致。
"""

from sqlalchemy.dialects.sqlite import DATETIME as _SQLiteDateTime
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """所有 ORM 实体的基类，通过它统一建表、映射"""


# ---------------------------------------------------------------------------
# 项目自定义时间类型（放在这里是因为它和 Base 一样，属于所有实体共用的基础件）
#   约定：时间统一存文本 'YYYY-MM-DD HH:MM:SS'（见 版本管理.txt 约定 4）。
#   SQLAlchemy 默认会写成带微秒的 '2026-09-18 14:18:54.000000'，
#   和 schema.sql 里 DEFAULT (datetime('now','localtime')) 的格式不一致，所以自定义。
# ---------------------------------------------------------------------------
LocalDateTime = _SQLiteDateTime(
    storage_format="%(year)04d-%(month)02d-%(day)02d %(hour)02d:%(minute)02d:%(second)02d",
    regexp=r"(\d+)-(\d+)-(\d+) (\d+):(\d+):(\d+)",
)
