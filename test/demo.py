# -*- coding: utf-8 -*-
r"""
测试用例 · 学生全查询

位置：test/demo.py
作用：查询 students 表里的所有学生，逐条打印出来。

运行方式（在项目根目录下）：
    .venv\Scripts\python.exe test\demo.py

将来装了 pytest 也能直接跑（函数名以 test_ 开头）：
    .venv\Scripts\python.exe -m pytest test\demo.py -s
"""

import sys
from pathlib import Path

# 把项目根目录加进模块搜索路径。
# 这样 test/ 目录下的脚本才能 import 到项目根下的 core / models / repository / schemas；
# 不加的话，Python 只会去 test/ 目录里找，会报 ModuleNotFoundError。
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# 注意：下面两行 import 必须写在 sys.path 设置之后，顺序不能提到文件顶部
from core.db import session_scope          # noqa: E402
from repository import StudentRepository   # noqa: E402


def test_list_all_students() -> None:
    """学生全查询：取出 students 表的全部记录。"""
    with session_scope() as session:                  # 自动 commit / rollback
        repo = StudentRepository(session)
        students = repo.list_all()                    # 全查询，等价于 SELECT * FROM students

    print(f"共查询到 {len(students)} 名学生：")
    for stu in students:
        print(
            f"  id={stu.id}  学号={stu.student_no}  姓名={stu.name}  "
            + f"性别={stu.gender}  班级={stu.class_name}  专业={stu.major}"
        )

    assert len(students) > 0, "students 表里没有任何数据"


if __name__ == "__main__":
    test_list_all_students()
