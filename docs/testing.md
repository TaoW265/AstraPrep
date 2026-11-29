# 测试与交付证据

测试围绕教师能否完成备课、取回材料以及正确复用历史记录组织，证据分为整体集成验收、本仓库公开测试和实际课程成果检查。

## 证据总览

| 记录 | 执行日期 | 结果 | 环境与范围 |
| --- | --- | --- | --- |
| [整体集成验收节选](../evidence/integration-run.json) | 2026-11-27 | 22 项通过，单轮 72.35 秒 | 隔离 SQLite、演示教师、公共 WSGI API、真实 Chromium、受控模型替身与实际文件编译 |
| [公开组件测试日志](../evidence/public-checks.txt) | 2026-11-29 | 36 项通过 | 隔离 Linux 目录，Python 标准库，持久任务切面与本仓库实际成果 |
| [成果结构检查报告](../evidence/artifact-audit.json) | 2026-11-29 | Word/PPTX 内部关系有效，同一原图写入两个文件 | 可由公开代码重新生成，PDF 记录字节级哈希 |
| [课程及呈现检查记录](../evidence/rendering-checks.json) | 2026-11-27 | 教案 7 页、课件 4 页，图片落在对应教学位置 | 实际模型生成课程，独立素材匹配与导出，LibreOffice 渲染 |

整体验收日志以脱敏节选公开，保留原始日志 SHA 供作者核对。公开组件测试可以独立复跑。两类测试分别说明完整应用行为和已公开组件行为，课程成果检查提供实际内容与页面呈现的补充证据。

## 整体验收检查了什么

| 场景 | 具体断言 | 结果 |
| --- | --- | --- |
| 异步创建与幂等 | 资料解析阻塞时仍先返回 202，相同请求回到原任务，变更内容返回冲突 | 通过 |
| 失败后继续 | 保留首份可下载 Word，刷新后继续未完成任务，最终取得三份材料 ZIP | 通过 |
| 排队与重开 | 关闭并重新打开 SQLite 后可读取任务与恢复记录 | 通过 |
| 取消与迟到写入 | 取消或输入修订变化后，旧执行结果不能覆盖当前任务 | 通过 |
| 教师确认边界 | 未确认计划时不能写入选图或追加 PPT，确认后可在正文未结束时提交 PPT | 通过 |
| 换图与撤图 | 当前媒体修订变化后，Word 和 PPT 使用对应素材，旧编译受到修订检查 | 通过 |
| 图片真实落点 | Word 图片位于对应环节标题后，PPT 图片位于指定页，嵌图字节与选中原图 SHA 相等 | 通过 |
| 结构变化 | 删除教案环节标题后，相应图片被记为未插入，界面不会报告已插入 | 通过 |
| 历史归档 | 换图、撤图和重开数据库后，历史 ZIP、Word 及上一份 PPTX 的 HTTP 下载字节保持不变 | 通过 |
| 课堂观察 | 更正观察后，新任务采用更正结果，旧简报仍保留创建时的上下文 | 通过 |
| 访问控制 | 另一教师不能读取或修改不属于自己的任务与文件 | 通过 |
| 浏览器操作 | 登录、核心材料下载、追加 PPT、换图、刷新和历史入口均经实际 Chromium 操作 | 通过 |
| 板书逐步揭示 | 首帧没有孤立连线，关联元素随教学步骤一同出现与撤回，离线场景外部请求为零 | 通过 |

完整应用的模型调用在该套件中由受控替身提供，以固定输入复现失败、并发与恢复场景。真实模型生成的课例另见下方成果记录。

## 可复跑的公开测试

在仓库根目录执行，不需要安装额外依赖。

```bash
python3 -m unittest discover -s tests -v
```

| 测试文件 | 测试数量 | 关键断言 |
| --- | --- | --- |
| [test_durable_tasks.py](../tests/test_durable_tasks.py) | 16 | 事务回滚、并发幂等与竞争领取、新进程发现、检查点、租约续期与失效、取消和旧尝试拒收 |
| [test_phase_anchors.py](../tests/test_phase_anchors.py) | 11 | 标题格式、代码块、作用范围、时长、重复名称、乱序、重复 ID 与非法输入 |
| [test_artifact_audit.py](../tests/test_artifact_audit.py) | 9 | 实际教案插图位置、PPT 页号、同图 SHA、原生文字、署名来源、丢图和损坏关系 |

运行日志逐项列出测试名称和结果，见 [public-checks.txt](../evidence/public-checks.txt)。运行环境、源码与样例哈希见 [public-run.json](../evidence/public-run.json)。

任务切面有两类直接的持久化证据。写入故障测试让作业插入主动失败，再核对任务、作业和事件均无残留。跨进程测试先提交任务，再启动新的 Python 进程读取同一 SQLite 文件，领取并完成原排队作业。

另可运行 `python3 -m astraprep_showcase.durable_tasks` 查看一次失败续跑的完整事件序列。本次输出见 [task-lifecycle-demo.json](../evidence/task-lifecycle-demo.json)，状态与实际调度的对应关系见 [任务切面说明](task-lifecycle.md)。

## 公开成果的文件级证据

运行以下命令可重建 [artifact-audit.json](../evidence/artifact-audit.json)。

```bash
python3 -m astraprep_showcase.artifact_audit examples/lesson-design.docx examples/classroom-slides.pptx examples/lesson-design.pdf examples/classroom-slides.pdf --output artifact-audit.json
```

针对《全等三角形及其性质》的公开成果，检查器会验证并报告以下事实。

- Word 中图片紧随“环节1：情境导入与概念建构（10分钟）”。
- 四页 PPT 中仅第 1 页嵌入该实景照片，文字使用原生可编辑文本。
- Word 和 PPT 内嵌照片的 SHA 均为 `4975a59f450b5183256b0fcdf7c40990b90f4a397edcb40f4eef511b05bb7cc9`。
- 文件保留 Bsstu 署名、Public domain 标识与 Wikimedia Commons 来源。
- 两个 Office 包的内部关系均指向存在的内容，PDF 原件分别记录 SHA。

## 实际课程与页面呈现

公开课例来自实际模型生成的教学计划与教案，采用演示班级。学生先在桥梁照片上圈出三角形结构并记录待核查的边角，随后用纸片叠合、测量或推理建立概念，素材选择和插入依据已确认环节执行。

LibreOffice 渲染记录核对了教案 7 页、PPT 4 页及图片页位置。另有长内容排版探针，将六条完整中文课堂动作分布于两页，逐条保留原生可编辑段落，图片只出现在第 1 页。记录见 [rendering-checks.json](../evidence/rendering-checks.json)。

公开成果在导出后统一了展示名称、演示身份和文档元数据，并重新生成 PDF。公开文件的准确哈希以本仓库 [文件检查报告](../evidence/artifact-audit.json) 为准。

这些证据支持所列操作、结构和呈现结论。教师对学科内容与课堂适用性的判断继续通过备课简报和教学计划确认环节体现。

[返回项目首页](../README.md) · [查看 Demo](../demo/README.md)
