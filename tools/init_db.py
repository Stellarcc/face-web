# -*- coding: utf-8 -*-
r"""
学生刷脸考勤系统 · 数据库初始化脚本
位置：tools/init_db.py
作用：读取 data/schema.sql，对 data/db.sqlite 执行建表（幂等，可重复运行）。

用法（在项目根目录下，用项目自带的 .venv 运行）：
    .venv\Scripts\python.exe tools\init_db.py          # 建库 + 校验
    .venv\Scripts\python.exe tools\init_db.py --check  # 只查看当前库的表结构和行数，不做任何写入

【关于开头的 r】
docstring 前面的 r 表示「原始字符串」（raw string）。
不加的话，上面路径里的 \S \p \i 会被当成转义序列，但它们不是合法转义，
编辑器会因此报错。加了 r，反斜杠就只是普通字符。
"""

import sys
import sqlite3
from pathlib import Path

# ---- 路径定位：统一以「项目根目录」为基准，脚本放哪都能跑 ----
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = PROJECT_ROOT / "data" / "schema.sql"
DB_PATH = PROJECT_ROOT / "data" / "db.sqlite"


def init_db() -> None:
    """执行 schema.sql 建表。脚本本身全是 IF NOT EXISTS，重复执行无副作用。"""
    if not SCHEMA_PATH.exists():
        sys.exit(f"[错误] 找不到建表脚本：{SCHEMA_PATH}")

    sql_text = SCHEMA_PATH.read_text(encoding="utf-8")

    # isolation_level=None → 关闭 Python 自动事务。
    # 原因见 schema.sql 头部注释【坑 2】：PRAGMA foreign_keys 在事务内是 no-op，
    # 必须在事务外执行才生效。
    conn = sqlite3.connect(DB_PATH, isolation_level=None)
    try:
        conn.executescript(sql_text)
        print(f"[完成] 已按 {SCHEMA_PATH.relative_to(PROJECT_ROOT)} 建好库：{DB_PATH.relative_to(PROJECT_ROOT)}")
    finally:
        conn.close()


def check_db() -> None:
    """打印当前库里的表、触发器、索引和各表行数，只读不改。"""
    if not DB_PATH.exists():
        sys.exit(f"[错误] 数据库文件不存在：{DB_PATH}（先不带 --check 跑一次即可创建）")

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("SELECT name, type FROM sqlite_master WHERE type IN ('table','trigger','index') AND name NOT LIKE 'sqlite_%' ORDER BY type, name")
    objects = cur.fetchall()

    print(f"数据库：{DB_PATH}")
    print(f"对象数：{len(objects)}")
    for name, obj_type in objects:
        row_count = ""
        if obj_type == "table":
            cur.execute(f"SELECT COUNT(*) FROM {name}")
            row_count = f"  ({cur.fetchone()[0]} 行)"
        print(f"  [{obj_type}] {name}{row_count}")

    # 外键开关状态提示（每连接独立，仅供人工确认）
    cur.execute("PRAGMA foreign_keys")
    print(f"本连接 foreign_keys = {cur.fetchone()[0]}（应用侧每个连接都要显式开启，见 schema.sql 头部说明）")
    conn.close()


if __name__ == "__main__":
    if "--check" in sys.argv:
        check_db()
    else:
        init_db()
        print()
        check_db()
