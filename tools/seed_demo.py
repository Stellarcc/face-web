# -*- coding: utf-8 -*-
r"""
学生刷脸考勤系统 · 演示数据插入脚本
位置：tools/seed_demo.py
作用：往 data/db.sqlite 里插几条样例数据，方便看表头 / 字段类型 / 字段顺序。

用法（项目根目录下，用自带 .venv 运行）：
    .venv\Scripts\python.exe tools\seed_demo.py

【关于开头的 r】
docstring 前面的 r 表示「原始字符串」（raw string）。
不加的话，下面这些 Windows 路径里的 \S \p \s 会被 Python 当成转义序列，
但它们并不是合法转义（合法的是 \n \t \\ 那几种），编辑器因此会报错。
加了 r 之后，反斜杠就是普通字符，路径才能原样显示。
"""

import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "db.sqlite"

# SQL 用三引号写成常量：既避免了跨行字符串的隐式拼接，也方便集中修改
INSERT_STUDENT_SQL = """
INSERT INTO students (student_no, name, gender, class_name, major, age, phone)
VALUES (?, ?, ?, ?, ?, ?, ?)
"""
INSERT_FACE_SQL = """
INSERT INTO faces (face_id, student_id, image_path) VALUES (?, ?, ?)
"""
INSERT_NOTICE_SQL = """
INSERT INTO notices (title, content, publisher) VALUES (?, ?, ?)
"""


def main() -> None:
    if not DB_PATH.exists():
        sys.exit(f"[错误] 数据库文件不存在：{DB_PATH}（请先跑 tools/init_db.py 建库）")

    conn = sqlite3.connect(DB_PATH, isolation_level=None)
    cur = conn.cursor()

    # 演示数据：3 个学生 + 2 条公告
    students = [
        ("202301001", "张三", "男", "计科2301", "计算机科学与技术", 20, "13800000001"),
        ("202301002", "李四", "女", "软工2301", "软件工程", 20, "13800000002"),
        ("202402001", "王五", "男", "人工智能2401", "人工智能", 19, "13800000003"),
    ]
    notices = [
        ("关于课堂考勤启用的通知", "本周起正式启用刷脸考勤，请各位同学尽快完成人脸录入。", "教务处"),
        ("系统维护公告", "本周日 02:00-04:00 系统升级，期间暂停服务。", "运维组"),
    ]

    # 演示 ON DELETE CASCADE 的脸照：先给 202301001 插一张脸
    # face_id 是桥接 Milvus 的字段，这里先给个固定值（真正录入时由业务生成）
    cur.execute(INSERT_STUDENT_SQL, students[0])
    zhang_id = cur.lastrowid
    cur.execute(INSERT_FACE_SQL, (1, zhang_id, "/faces/202301001/demo.jpg"))

    for s in students[1:]:
        cur.execute(INSERT_STUDENT_SQL, s)
    for n in notices:
        cur.execute(INSERT_NOTICE_SQL, n)

    # 回显结果
    print("插入完成。库内数据快照：\n")
    for tbl in ("students", "faces", "notices"):
        cur.execute(f"SELECT * FROM {tbl}")
        rows = cur.fetchall()
        cur.execute(f"PRAGMA table_info({tbl})")
        cols = [c[1] for c in cur.fetchall()]
        print(f"--- {tbl}（{len(rows)} 行）---")
        print("  | ".join(cols))
        for r in rows:
            print("  | ".join(str(v) for v in r))
        print()

    conn.close()


if __name__ == "__main__":
    main()
