-- =============================================================================
-- 学生刷脸考勤系统 · 第一阶段 SQLite 表结构
-- 目标库：data/db.sqlite
-- 编码：UTF-8    幂等：可重复执行（CREATE ... IF NOT EXISTS）
-- -----------------------------------------------------------------------------
-- 设计要点
--   1. 本脚本只负责 SQLite 三张业务表：students / faces / notices。
--      人脸向量走 Milvus Lite 的 face_vectors 集合，由 pymilvus 代码创建，SQL 表达不了。
--   2. 班级 / 专业 是 CSV 驱动的枚举（data/班级.csv、专业.csv），
--      「改 CSV + 重启即生效」，因此不落 DB 层 CHECK 约束，校验由程序层负责。
--      性别是固定两项（男/女，见前端 constants/enums.js 的 GENDER_OPTIONS），
--      不随 CSV 变动，故落 DB 层 CHECK；
--      年龄按大作业要求约束在 18~28。
--      face_status 是程序自维护的状态位，不属于 CSV 枚举，故保留 CHECK (0/1)。
--   3. faces 表用 face_id 桥接 Milvus：face_id 是唯一键，与 Milvus 集合 face_vectors
--      的主键一一对应（对应需求文档 9.2 / 9.4 节）。
--      注意：主键 id 必须带 AUTOINCREMENT —— 裸 INTEGER PRIMARY KEY 会在删除后复用 rowid，
--      一旦复用，Milvus 中的旧向量会被新脸「借壳」，污染脸库审计结果。
--   4. 时间统一存本地时间文本 YYYY-MM-DD HH:MM:SS。
--      SQLite 的 CURRENT_TIMESTAMP 返回 UTC（比北京时间早 8 小时），故弃用，
--      改用 datetime('now','localtime')。
-- -----------------------------------------------------------------------------
-- 【必读】外键约束与级联删除（实测踩过，两个坑叠在一起）
--
--   坑 1：foreign_keys 开关是「每连接」生效且默认关闭的（新连接读回来是 0）。
--         不显式开，faces.student_id 的 ON DELETE CASCADE 不触发，删学生后脸照
--         变成孤儿记录，而且 SQLite 不报任何错。
--
--   坑 2（更隐蔽）：这个 PRAGMA 在事务内是 no-op。
--         Python 的 sqlite3 默认会在第一条 DML 前自动开启事务，所以
--         「先插几条数据，再 PRAGMA foreign_keys = ON」会被静默忽略，
--         读回来仍然是 0。必须在连接建立后、任何 DML 之前设置。
--
--   实测对照（同一份库、同一条 DELETE）：
--         不开 PRAGMA  -> 学生删掉，3 张脸照全部留下（孤儿）
--         开了 PRAGMA  -> 学生删掉，该学生的脸照同步消失；写孤儿脸照直接 IntegrityError
--
--   正确做法（三选一）：
--     a) 后端 SQLAlchemy（推荐，本项目走这条）：
--        from sqlalchemy import event
--        @event.listens_for(engine, "connect")
--        def _fk_on(dbapi_conn, _):
--            cur = dbapi_conn.cursor(); cur.execute("PRAGMA foreign_keys = ON"); cur.close()
--        connect 事件发生在任何事务之前，每个物理连接都会被设置一次。
--     b) 原生 sqlite3：sqlite3.connect(path, isolation_level=None) 后再执行 PRAGMA。
--     c) 手工连库（DBeaver / Navicat）：连接初始化 SQL 里配 PRAGMA foreign_keys = ON。
--
--   注意：外键只能管住 SQLite 内部的 faces 记录。Milvus 里的向量和磁盘上的脸照
--   文件不受外键保护，必须由业务层在删学生时手动清理（文档 9.4 节的三处同步）。
-- =============================================================================

PRAGMA foreign_keys = ON;   -- 对用本脚本直接建库/调试的连接生效；应用侧见上面 a/b/c


-- -----------------------------------------------------------------------------
-- students 学生表
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS students (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,                                   -- 主键，自增
    student_no  VARCHAR(20)  NOT NULL UNIQUE,                                        -- 学号，唯一
    name        VARCHAR(50)  NOT NULL,                                               -- 姓名
    gender      VARCHAR(10)  CHECK (gender IS NULL OR gender IN ('男', '女')),        -- 性别（只允许 男/女）
    class_name  VARCHAR(50),                                                         -- 班级（CSV 枚举，程序层校验）
    major       VARCHAR(50),                                                         -- 专业（CSV 枚举，程序层校验）
    age         INTEGER      CHECK (age IS NULL OR (age BETWEEN 18 AND 28)),          -- 年龄（18~28 约束）
    phone       VARCHAR(20),                                                         -- 联系方式
    face_status INTEGER      NOT NULL DEFAULT 0 CHECK (face_status IN (0, 1)),        -- 人脸录入状态：0 未录 / 1 已录（冗余字段，免 join）
    created_at  DATETIME     NOT NULL DEFAULT (datetime('now', 'localtime')),         -- 创建时间
    updated_at  DATETIME     NOT NULL DEFAULT (datetime('now', 'localtime'))          -- 更新时间（触发器兜底）
);

-- updated_at 兜底：SQLite 没有 ON UPDATE 语法，只能用 AFTER UPDATE 触发器。
-- （recursive_triggers 默认关闭，触发器内再 UPDATE 不会递归。）
CREATE TRIGGER IF NOT EXISTS trg_students_updated_at
AFTER UPDATE ON students
FOR EACH ROW
BEGIN
    UPDATE students SET updated_at = datetime('now', 'localtime') WHERE id = OLD.id;
END;


-- -----------------------------------------------------------------------------
-- faces 脸照表
--   face_id 是桥接字段：与 Milvus 集合 face_vectors 的主键一一对应（唯一键）。
--   删除链：删学生 -> 本表记录随外键级联删除 -> Milvus 向量与磁盘图片由业务层手动清理。
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS faces (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,                                   -- 主键，自增
    face_id    INTEGER NOT NULL UNIQUE,                                             -- 桥接 Milvus 的 face_id（唯一）
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,           -- 所属学生，级联删除
    image_path VARCHAR(255),                                                         -- 脸照相对路径，如 /faces/202301001/xxx.jpg
    created_at DATETIME NOT NULL DEFAULT (datetime('now', 'localtime'))              -- 录入时间
);


-- -----------------------------------------------------------------------------
-- notices 公告表
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS notices (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,                                   -- 主键，自增
    title      VARCHAR(100) NOT NULL,                                               -- 标题
    content    TEXT,                                                                -- 内容
    publisher  VARCHAR(50),                                                         -- 发布人
    created_at DATETIME NOT NULL DEFAULT (datetime('now', 'localtime'))             -- 发布时间
);


-- -----------------------------------------------------------------------------
-- attendance 考勤记录表（v2 新增，2026-11-10）
--   数据来自桌面识别引擎（D:\face）导出的 attendance.v1 JSON，由
--   POST /api/attendance/import 导入。
--
-- 设计要点：
--   1. UNIQUE (student_id, session_key) —— 同一人同一时段只算一次。
--      这是导入幂等的唯一保障：同一份 JSON 重复导入不会重复计数，
--      与桌面端 attendance 表的唯一索引口径完全一致。
--   2. student_no 冗余保存 —— 导入时按学号匹配学生；若某个学号在 Web 端
--      不存在，这条记录进不了库（没有 student_id），但错误报告中要能说出
--      「是哪个学号没对上」，所以不依赖联表回溯。
--   3. 相似度与门控诊断字段（similarity / runner_up_sim / gap /
--      sharpness / brightness）全部保留 —— 教务问「某人为什么没打上卡」时，
--      答案就在这几个数里，丢掉就再也算不回来了。
--   4. ts 存桌面端本地时间字符串，与全库时间口径一致（见头部说明 4）。
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS attendance (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id    INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    student_no    VARCHAR(20)  NOT NULL,                                              -- 导入源学号，便于对账
    ts            DATETIME     NOT NULL,                                              -- 打卡时间
    session_key   VARCHAR(32)  NOT NULL,                                              -- 2026-11-10-AM
    method        VARCHAR(16)  NOT NULL DEFAULT 'face',                               -- face / card / manual
    similarity    REAL,                                                               -- 1:N 最高相似度
    runner_up_sim REAL,                                                               -- 次高（诊断用）
    gap           REAL,                                                               -- similarity - runner_up_sim
    sharpness     REAL,                                                               -- 质量诊断
    brightness    REAL,                                                               -- 质量诊断
    source        VARCHAR(32)  NOT NULL DEFAULT 'desktop',                            -- 来源：desktop / web
    imported_at   DATETIME     NOT NULL DEFAULT (datetime('now', 'localtime')),       -- 导入时间
    UNIQUE (student_id, session_key)
);


-- -----------------------------------------------------------------------------
-- 索引
--   student_no 的唯一约束已隐式建索引，无需重复。
--   注意：姓名/学号/班级的模糊搜索是 LIKE '%关键字%'，前导通配符用不上索引，
--        下面这两个索引主要服务于统计（GROUP BY）与后续精确查询，不承诺提速模糊搜索。
-- -----------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_faces_student_id    ON faces(student_id);            -- 外键列，级联删除与按学生查脸照都要它
CREATE INDEX IF NOT EXISTS idx_students_class_name ON students(class_name);         -- 按班级统计/筛选
CREATE INDEX IF NOT EXISTS idx_students_major      ON students(major);              -- 按专业统计
CREATE INDEX IF NOT EXISTS idx_students_name       ON students(name);               -- 按姓名精确查询
CREATE INDEX IF NOT EXISTS idx_notices_created_at  ON notices(created_at DESC);     -- 公告列表按发布时间倒序

-- 考勤查询的两条主路径：按人查历史、按时段查当天名单。
-- (student_id, session_key) 的唯一约束已隐式建索引，不必重复建。
CREATE INDEX IF NOT EXISTS idx_attendance_session ON attendance(session_key);       -- 某时段的全部打卡
CREATE INDEX IF NOT EXISTS idx_attendance_ts      ON attendance(ts);                -- 按时间区间查
