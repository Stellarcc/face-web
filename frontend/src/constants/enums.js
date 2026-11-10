// 枚举常量
//
// 后端的需求设计里，班级 / 专业是「程序枚举」：
// 数据源是 data/班级.csv 和 data/专业.csv，由后端启动时用 pandas 读进枚举容器，
// 前端下拉选项从 /api/enums 接口取。
//
// ⚠️ 但 /api/enums 接口目前还没实现（后端只有学生模块），
//    所以这里先按 CSV 里的真实内容写死一份，保证下拉能选。
//    等接口就绪后，把这里换成组件挂载时异步拉取即可，option 的用法不用改。

export const CLASS_OPTIONS = ['计科2301', '软工2301', '人工智能2401']

export const MAJOR_OPTIONS = ['计算机科学与技术', '软件工程', '人工智能']

export const GENDER_OPTIONS = ['男', '女']

// 人脸录入状态：后端 students.face_status，0 未录 / 1 已录
export const FACE_STATUS_OPTIONS = [
  { label: '未录入', value: 0 },
  { label: '已录入', value: 1 },
]
