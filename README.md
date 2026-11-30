# AstraPrep · 星课

**面向教师的 AI 教学设计与备课工作台**

AstraPrep 是我独立从零设计并搭建的个人项目。我负责需求分析、产品设计、技术架构、AI 应用开发、前后端实现、质量验证与部署，将教材、班级学情、教学活动和教学材料整合到一条完整的备课流程中。

[Demo 展示](demo/README.md) · [功能截图](docs/screenshots.md) · [成果样例](examples/README.md) · [技术架构](docs/architecture.md) · [测试证据](docs/testing.md) · [公开代码](docs/public-code.md) · [个人贡献](docs/my-contribution.md)

![备课工作台，集中管理当前课次和历史备课](assets/screenshots/workbench.png)

## 三个核心工程亮点

### 1. 持久任务与可恢复执行

先持久化任务、幂等标识与执行作业，再返回 HTTP 202。后台按阶段保存检查点，通过租约、尝试次数和输入修订控制结果提交，支持部分材料先交付、失败后继续。

可直接阅读 [脱敏任务状态机](astraprep_showcase/durable_tasks.py) 及 [持久化与恢复测试](tests/test_durable_tasks.py)。

### 2. 教材证据约束与教师确认

将已核验教材、冻结学情和确认计划贯穿生成链路。目标引用须来自可选证据，结构或引用异常触发有界定向修复，教师在简报与计划节点进行专业判断。

### 3. 资源到成果的文件级一致性

选图绑定具体教学环节，Word 与 PPT 使用同一素材快照。通过修订检查阻止旧结果覆盖，并核验实际内嵌图片、使用位置、可编辑文本与历史原件字节。

实现与结果见 [环节定位](astraprep_showcase/phase_anchors.py)、[文件检查器](astraprep_showcase/artifact_audit.py) 和 [测试证据](docs/testing.md)。

## Demo 展示入口

[![AstraPrep 演示视频，以等腰三角形课例展示完整备课流程](assets/screenshots/demo-cover.png)](https://github.com/TaoW265/AstraPrep/blob/main/demo/astraprep-demo.mp4)

**[观看 / 下载演示视频 · 5 分 03 秒](https://github.com/TaoW265/AstraPrep/blob/main/demo/astraprep-demo.mp4)** · [章节索引与图文 Demo](demo/README.md) · [直接下载 MP4](https://github.com/TaoW265/AstraPrep/raw/refs/heads/main/demo/astraprep-demo.mp4)

视频以《等腰三角形》的 90 分钟备课为例，展示演示班级建档、教材与学情输入、计划确认、教学材料、课件定点修订和 PPTX 下载。配套图文与可下载成果另采用《全等三角形及其性质》课例。

## 产品功能与使用流程

### 用户问题与产品目标

教师备课需要兼顾课程要求、教材内容、学生基础、课堂活动和评价，同时准备教案、任务单、课件与板书。资料分散、重复录入和多份材料之间的同步，占用了大量教学准备精力。

我围绕“备好一节课”组织产品，将学情理解、教学设计、资源使用与成果交付连接起来，让教师能够持续查看依据、调整内容，并带走可编辑的教学材料。

### 一节课的备课过程

**选择班级与课次 → 核对备课简报 → 调整教学计划 → 生成教学材料 → 选图与追加课件 → 编辑导出 → 记录课堂观察**

| 教师任务 | 产品支持 |
| --- | --- |
| 了解本班学习基础 | 复用班级档案，读取适用的课堂观察，区分实测、估计与未知信息 |
| 设计一节具体的课 | 关联教学目标、学生任务、关键追问、学习产物与形成性评价 |
| 调整课堂安排 | 编辑环节、调整时长、修改任务和支架，确认后作为材料生成依据 |
| 准备多种材料 | 生成教案、学生任务单、形成性评价材料，以及板书和课堂课件 |
| 让资源真正用于教学 | 在教学环节中选图，将图片、图注和来源写入教案与 PPT |
| 带走成果并持续复用 | 下载可编辑 Word、PPT 和打印材料，回看历史备课与课堂观察 |

### 工作页与成果交付

| 教学计划与依据 | 图片入稿与材料交付 |
| --- | --- |
| ![教学计划编辑，展示课堂流程、当前环节和教材依据](assets/screenshots/lesson-flow.png) | ![同一工作页中的 Word 材料、配图落点和 PPT 下载入口](assets/screenshots/materials-and-ppt.png) |

更多界面见 [功能截图](docs/screenshots.md)。截图采用演示场景，并保留实际应用界面。

## 核心技术架构与执行流程

```mermaid
flowchart TB
    accTitle: AstraPrep architecture and execution flow
    accDescr: 教师通过工作台提交备课，持久任务连接数据处理、模型规划和成果导出，并保存检查点和历史成果。
    web[教师工作台 JavaScript / HTML / CSS]
    api[Python WSGI API 身份校验与幂等请求]
    jobs[持久任务编排 状态、检查点与教师确认]
    data[教材解析、依据检索与学情快照]
    ai[教学技能与模型适配 目标、活动与评价]
    media[环节选图与课堂视觉]
    export[Word / PPTX / PDF 导出]
    db[(SQLite 状态、作业与修订)]
    archive[(素材与成果归档)]
    web --> api --> jobs
    jobs --> data --> ai
    ai --> media --> export
    ai --> export
    jobs <--> db
    export --> archive
    api --> archive
```

1. **先登记任务**。校验教师与请求指纹，生成任务 ID，将任务和作业一并写入 SQLite，再返回 HTTP 202。
2. **形成可核对的上下文**。解析教材、冻结班级学情与适用观察，生成备课简报，等待教师确认。
3. **生成并校验教学计划**。通过模型适配层生成目标与课堂流程，检查证据引用、时长及目标与评价关联，再由教师确认。
4. **逐份交付材料**。保存各份正文的独立进度，在对应环节选图，将内容编译为 Word 与 PPT，并记录真实图片落点。
5. **保留可恢复执行与历史成果**。阶段失败时保留检查点，重试复用有效结果。导出登记时检查修订，历史下载读取已登记原件。

**执行机制**采用 API 服务进程内的工作线程，执行记录保存在 SQLite。202 之前必须提交任务快照、教师范围内的幂等映射、请求指纹、排队作业及创建审计。重启后扫描持久作业，排队入库任务重新派发，过期执行保留检查点后进入可重试失败；配图与 PPT 按各自队列进行有界恢复。

完整请求时序、202 持久化清单和按作业类型区分的重启恢复见 [技术架构](docs/architecture.md)。

## 关键工程问题与解决方案

| 工程问题 | 我的解决方案 | 对应验证 |
| --- | --- | --- |
| 教材读取与生成耗时，刷新或重复点击容易产生重复任务 | 先落库再异步处理，教师范围内的幂等键配合请求指纹，工作台按任务查询进度 | 同键回放、内容冲突、解析阻塞时仍先返回 202 |
| 模型可能引用不存在的教材片段 | 从已核验正文建立可选证据集合，校验引用，针对无效目标进行有界重做 | 无正文时停止无效生成，非法与跨来源片段拒收 |
| 长链路中一份失败会拖累全部交付 | 阶段检查点与逐份正文状态独立保存，允许先取成功材料，再继续未完成部分 | 部分失败后先下载 Word，刷新重试后获取完整 ZIP |
| 选图与最终文件容易脱节 | 将素材绑定确认环节，Word 使用唯一标题锚点，导出回执记录实际插入位置 | 检查内嵌图片 SHA、Word 环节位置、PPT 页号和署名 |
| 换图或改稿时，旧后台结果可能迟到 | 用计划、正文和媒体修订做提交前检查，作业尝试身份阻止旧结果写入 | 并发修改返回冲突，迟到作业不覆盖当前结果 |
| 班级观察更正会影响历史解释 | 后续任务按适用范围读取，单次备课冻结采用的观察修订 | 新备课采用更正，旧简报保持原快照 |
| 文件生成成功不代表实际可用 | 接口、真实浏览器、Office 文件结构与渲染结果分层验证 | 历史文件同字节、原生可编辑文本、长内容分页与图片落点 |

进一步的证据与复跑方式见 [测试与交付证据](docs/testing.md)。

## 可阅读与运行的代码

公开代码覆盖三个独立的工程切面，使用 Python 标准库即可运行。

- [持久任务状态机](astraprep_showcase/durable_tasks.py)，公开脱敏的可运行切面，展示事务提交、状态迁移、幂等、检查点、租约与日志。
- [环节定位](astraprep_showcase/phase_anchors.py)，从实际应用中抽取，处理 Markdown 标题、时长、编号、代码块与定位歧义。
- [成果文件检查](astraprep_showcase/artifact_audit.py)，将交付验收中的核验方法整理为工具，检查 DOCX/PPTX 的图片、来源和真实位置。
- [回归测试](tests/)，同时包含公开成果实物检查与异常输入反例。

```bash
python3 -m astraprep_showcase.durable_tasks
python3 -m unittest discover -s tests -v
python3 -m astraprep_showcase.artifact_audit examples/lesson-design.docx examples/classroom-slides.pptx
```

代码来源、设计边界和阅读顺序见 [公开代码说明](docs/public-code.md)。

## 测试与交付证据

| 证据 | 已验证内容 | 查看入口 |
| --- | --- | --- |
| 整体集成验收，22 项通过 | 公共 WSGI 接口、Chromium 操作、恢复、换图、历史下载及真实导出文件 | [验收记录节选](evidence/integration-run.json) |
| 本仓库公开测试，36 项通过 | 持久任务、事务回滚、并发幂等、跨进程恢复，以及环节定位和成果文件核验 | [测试源码](tests/) · [运行日志](evidence/public-checks.txt) |
| 公开成果逐文件核验 | Word、PPTX 与两份 PDF 的 SHA，图片 SHA、关系有效性与位置 | [可重建检查报告](evidence/artifact-audit.json) |
| 实际课程与 Office 渲染检查 | 教案 7 页、课件 4 页，照片分别位于教案第 3 页与课件第 1 页 | [呈现检查记录](evidence/rendering-checks.json) · [成果样例](examples/README.md) |

整体集成验收使用演示教师与受控模型替身，覆盖真实接口、浏览器和导出链路。公开课程样例另有实际模型生成与 LibreOffice 渲染记录。各层证据的环境、断言和范围见 [测试说明](docs/testing.md)。

## 成果样例

以《全等三角形及其性质》为例，展示教材理解、实景观察、纸片叠合与教学材料之间的连接。样例采用演示班级，文件从系统导出后整理为公开展示材料。

| 教学设计 | 课堂课件 |
| --- | --- |
| ![教案中的桥梁照片、学生任务与教师追问](assets/outputs/lesson-design-preview.png) | ![可编辑课件中的观察任务与实景照片](assets/outputs/classroom-slides-preview.png) |
| [浏览教案 PDF](examples/lesson-design.pdf) · [下载 Word](examples/lesson-design.docx) | [浏览课件 PDF](examples/classroom-slides.pdf) · [下载 PPTX](examples/classroom-slides.pptx) |

图片承担观察三角形结构、记录待核查边角的任务，后续通过叠合、测量或推理建立几何认识。素材署名保留在成果文件中，完整说明见 [成果样例](examples/README.md)。

## 我独立完成的工作

- **产品从零到一**，确定用户场景、产品目标、功能结构和备课流程。
- **教育场景建模**，将目标、活动、学情与评价转化为可执行的产品约束。
- **AI 应用与全栈实现**，贯通资料处理、模型生成、教师确认、前后端交互与文件导出。
- **交互与视觉设计**，围绕教师任务设计工作台、计划编辑、资源抽屉、课堂呈现和状态反馈。
- **工程交付**，组织接口、浏览器和文件实物验证，完成服务部署与历史数据保全。
- **AI 辅助研发**，运用任务拆分、接口约束和独立验证推进复杂实现。

详细经历见 [个人贡献](docs/my-contribution.md) 和 [项目说明](docs/project-overview.md)。

## 技术栈

| 技术领域 | 主要技术 |
| --- | --- |
| Web 工作台 | HTML、CSS、JavaScript |
| 课堂视觉呈现 | React、Vite、OpenMAIC |
| 服务与任务编排 | Python、WSGI |
| 大模型应用 | OpenAI 兼容 API、Qwen 系列模型 |
| 教材解析与检索 | pypdf、PyMuPDF、Haystack、BM25 |
| 数据与归档 | SQLite、文件存储 |
| 教学成果导出 | python-docx、PptxGenJS、ReportLab |
| 内容与呈现校验 | JSON Schema、KaTeX、规则校验 |
| 自动化验证与部署 | pytest、Playwright、Chromium、Linux、Git、SSH |

高层模块职责与业务流转见 [系统架构](docs/architecture.md)。

## 关于展示内容

本仓库公开产品介绍、功能截图、技术架构、教学成果、独立工程组件与可复跑的验证代码。教学编排、模型提示与业务服务等核心实现由作者私有管理。

作者 [TaoW265](https://github.com/TaoW265)。图片署名与来源见 [素材说明](docs/media-credits.md)。
