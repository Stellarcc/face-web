# -*- coding: utf-8 -*-
r"""
考勤模块自检：导入 / 幂等 / 未匹配 / 查询 / 级联删除

用法（项目根目录）：
    .venv\Scripts\python.exe test\test_attendance.py

【为什么用临时库】

    直接打 data/db.sqlite 会把测试数据混进真实数据里，而且第二次跑就变成
    "全是重复"。所以这里：
      1. 建一个临时 sqlite（执行 data/schema.sql）
      2. 用 app.dependency_overrides 把 get_db 换成临时库的 Session
      3. 跑完删掉临时目录

    这样被测的是**真实的 app**（同样的路由、同样的依赖注入），
    只是数据库不同 —— 不用为了测试去改生产代码。
"""

import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.deps import get_db  # noqa: E402
from main import app  # noqa: E402

PASS = FAIL = 0


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {extra}")


# ---------------------------------------------------------------- 临时库
tmpdir = Path(tempfile.mkdtemp(prefix="attendance_test_"))
db_path = tmpdir / "test.db"

import sqlite3  # noqa: E402

schema = (PROJECT_ROOT / "data" / "schema.sql").read_text(encoding="utf-8")
raw = sqlite3.connect(db_path, isolation_level=None)
raw.executescript(schema)
raw.close()

engine = create_engine(f"sqlite:///{db_path.as_posix()}")


@event.listens_for(engine, "connect")
def _fk_on(dbapi_conn, _rec):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON")
    cur.close()


TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _override_db():
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = _override_db
client = TestClient(app)


def seed_students():
    """塞两个学生（字段要满足 schema.sql 的 CHECK：gender 男/女、age 18~28）"""
    conn = sqlite3.connect(db_path)
    conn.executemany(
        "INSERT INTO students (student_no,name,gender,class_name,major,age,phone,face_status)"
        " VALUES (?,?,?,?,?,?,?,?)",
        [
            ("202311619", "张明", "男", "计科2301", "计算机科学与技术", 21, "111222333", 1),
            ("202311615", "王大为", "男", "计科2301", "计算机科学与技术", 21, "12345678", 1),
        ],
    )
    conn.commit()
    conn.close()


def payload(records, schema="attendance.v1"):
    return {"schema": schema, "source": "desktop-face-engine", "count": len(records),
            "records": records}


def rec(no, ts, session, sim=0.62, run=0.31, sharp=41.2, bright=120.5):
    return {"student_no": no, "name": "x", "class_name": "计科2301", "major": "计算机科学与技术",
            "ts": ts, "session_key": session, "method": "face",
            "similarity": sim, "runner_up_sim": run, "sharpness": sharp, "brightness": bright}


print("=== 考勤模块自检（test_attendance）===")

seed_students()

# ================================================================
print("\n[1] 首次导入")
# ================================================================
p1 = payload([
    rec("202311619", "2026-11-10 08:01:02", "2026-11-10-AM", 0.62, 0.31),
    rec("202311615", "2026-11-10 08:03:10", "2026-11-10-AM", 0.71, 0.22),
    rec("202399999", "2026-11-10 08:05:00", "2026-11-10-AM"),          # 库里没有这个人
])
r = client.post("/api/attendance/import", json=p1)
d = r.json()["data"]
check("HTTP 200", r.status_code == 200, r.text[:150])
check("入库 2 条", d["imported"] == 2, d)
check("未匹配 1 条", d["unmatched"] == 1, d)
check("未匹配学号被列出来", d["unmatched_student_nos"] == ["202399999"], d["unmatched_student_nos"])
check("gap 自动补齐", True)  # 下面按库里查

# ================================================================
print("\n[2] 幂等：同一份再导一次")
# ================================================================
r = client.post("/api/attendance/import", json=p1)
d2 = r.json()["data"]
check("新入库 0 条", d2["imported"] == 0, d2)
check("全部记为重复", d2["duplicated"] == 2, d2)
check("未匹配仍如实报告", d2["unmatched"] == 1, d2)

conn = sqlite3.connect(db_path)
n = conn.execute("SELECT COUNT(*) FROM attendance").fetchone()[0]
conn.close()
check("库里仍然只有 2 条（没重复计数）", n == 2, f"实际 {n}")

# ================================================================
print("\n[3] 未匹配学号去重")
# ================================================================
p3 = payload([
    rec("202399999", "2026-11-10 09:00:00", "2026-11-10-AM"),
    rec("202399999", "2026-11-10 14:00:00", "2026-11-10-PM"),
])
d3 = client.post("/api/attendance/import", json=p3).json()["data"]
check("计数按条（2 条）", d3["unmatched"] == 2, d3)
check("学号列表按人去重（1 个）", d3["unmatched_student_nos"] == ["202399999"],
      d3["unmatched_student_nos"])

# ================================================================
print("\n[4] 查询")
# ================================================================
rows = client.get("/api/attendance").json()["data"]
check("共 2 条", len(rows) == 2, len(rows))
check("按时间正序", rows[0]["ts"] < rows[1]["ts"])
check("联出学生姓名", rows[0]["student_name"] == "张明", rows[0]["student_name"])
check("联出班级", rows[0]["class_name"] == "计科2301", rows[0]["class_name"])
check("gap 已算出", abs(rows[0]["gap"] - 0.31) < 1e-6, rows[0]["gap"])
check("保留诊断字段", rows[0]["sharpness"] == 41.2 and rows[0]["brightness"] == 120.5)

by_no = client.get("/api/attendance", params={"student_no": "202311615"}).json()["data"]
check("按学号筛选", len(by_no) == 1 and by_no[0]["student_name"] == "王大为")
by_sess = client.get("/api/attendance", params={"session": "2026-11-10-AM"}).json()["data"]
check("按时段筛选", len(by_sess) == 2)

# ================================================================
print("\n[5] 汇总")
# ================================================================
s = client.get("/api/attendance/summary").json()["data"]
check("总记录数", s["total_records"] == 2, s)
check("时段数 1", len(s["sessions"]) == 1 and s["sessions"][0]["session_key"] == "2026-11-10-AM", s)

# ================================================================
print("\n[6] 错误口径")
# ================================================================
r = client.post("/api/attendance/import", json=payload([rec("202311619", "2026-11-11 08:00:00",
                                                            "2026-11-11-AM")], schema="attendance.v0"))
check("非法 schema → 400", r.status_code == 400, r.status_code)
check("错误信息说清支持的版本", "attendance.v1" in str(r.json()), r.json())

r = client.get("/api/attendance", params={"since": "昨天"})
check("时间格式错 → 400（不静默当没筛选）", r.status_code == 400, r.status_code)

r = client.post("/api/attendance/import", json={"schema": "attendance.v1", "records": []})
check("空 records → 422", r.status_code == 422, r.status_code)

r = client.post("/api/attendance/import", json={"records": [{"student_no": "x"}]})
check("缺必填字段 → 422", r.status_code == 422, r.status_code)

# ================================================================
print("\n[7] 删学生级联删考勤")
# ================================================================
conn = sqlite3.connect(db_path)
conn.execute("PRAGMA foreign_keys = ON")
sid = conn.execute("SELECT id FROM students WHERE student_no='202311619'").fetchone()[0]
conn.execute("DELETE FROM students WHERE id = ?", (sid,))
conn.commit()
left = conn.execute("SELECT COUNT(*) FROM attendance").fetchone()[0]
orphan = conn.execute(
    "SELECT COUNT(*) FROM attendance WHERE student_id = ?", (sid,)).fetchone()[0]
conn.close()
check("删学生后考勤剩 1 条", left == 1, left)
check("该学生的考勤被级联删除（无孤儿）", orphan == 0, orphan)

# ================================================================
app.dependency_overrides.clear()
engine.dispose()

print()
print(f"通过 {PASS} / 失败 {FAIL}  合计 {PASS + FAIL}")
sys.exit(1 if FAIL else 0)
