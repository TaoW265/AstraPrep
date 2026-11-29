# 公开代码与阅读指引

我选择与实际交付直接相关、可以独立阅读和运行的组件公开，展示如何把产品要求落实为确定性的工程行为。

## 代码来源

| 文件 | 来源 | 解决的问题 |
| --- | --- | --- |
| [durable_tasks.py](../astraprep_showcase/durable_tasks.py) | 根据实际任务设计整理的脱敏、可运行切面 | 展示状态迁移、原子提交、幂等、检查点、租约与事件日志 |
| [phase_anchors.py](../astraprep_showcase/phase_anchors.py) | 从实际数据处理模块原样抽取的纯函数 | 将已确认教学环节准确定位到 Markdown 标题，供教案配图使用 |
| [artifact_audit.py](../astraprep_showcase/artifact_audit.py) | 将成果验收中的文件检查方法整理为独立工具 | 核对文件内是否真正嵌图，图片在哪里，文字与署名是否存在 |
| [test_phase_anchors.py](../tests/test_phase_anchors.py) | 根据实际组件回归场景整理的公开测试 | 验证标题兼容、代码块忽略、重复与乱序拒绝等行为 |
| [test_artifact_audit.py](../tests/test_artifact_audit.py) | 针对本仓库公开成果编写的可复现检查 | 对真实 Word/PPTX 样例断言，并构造丢图、越界关系和损坏 XML 反例 |
| [test_durable_tasks.py](../tests/test_durable_tasks.py) | 针对公开任务切面编写的持久化与并发测试 | 核对提交原子性、幂等、跨进程发现、租约与失败恢复 |

## 设计思路

### 接受任务意味着可以重新找到它

公开状态机把请求与幂等指纹、执行作业和初始事件放进同一事务。工作器领取后持有带尝试次数的租约，成功步骤单独保存。服务重新打开数据库时，排队记录仍可被找到，过期执行保留检查点等待重试。

示例的执行入口为同步 `run_one`，实际应用由服务进程内的后台线程执行。完整对应关系见 [任务状态机说明](task-lifecycle.md)。

### 图片位置必须有明确依据

`lesson_plan_phase_anchors(markdown, flow)` 返回环节 ID 到 Markdown 标题行号的映射，行号从零开始。

匹配考虑环节名称、序号、时长和教学过程的标题范围。代码块内的示例标题不会成为插图位置，重复标题或顺序冲突会导致相应定位被舍弃。调用方据此决定实际插图并记录结果。

### 交付要检查文件本身

`audit_file(path)` 读取 Office 的 ZIP/XML 结构，验证内部关系目标，读取原生文字、图片字节与替代文本，并报告 Word 图片前的段落或 PPT 图片所在页。PPT 备注中的来源也会纳入检查。

工具只在内存读取包内容，不解压到文件系统，不访问文档中的外部链接。PDF 仅记录文件哈希，页面呈现通过独立渲染证据查看。

## 运行

需要支持现代类型与字符串语法的 Python 环境。全部代码使用标准库，测试读取仓库内的演示成果，不需要账号、模型服务或应用数据库。

```bash
python3 -m astraprep_showcase.durable_tasks
python3 -m unittest discover -s tests -v
python3 -m astraprep_showcase.artifact_audit examples/lesson-design.docx examples/classroom-slides.pptx examples/lesson-design.pdf examples/classroom-slides.pdf --output artifact-audit.json
```

公开检查报告见 [artifact-audit.json](../evidence/artifact-audit.json)。上述命令可以重新生成相同内容的报告。

## 阅读顺序

1. 从 [完整请求流程](architecture.md) 理解组件处于哪一步。
2. 运行 [持久任务示例](task-lifecycle.md)，对照状态、事件与重试测试。
3. 阅读 [环节定位函数](../astraprep_showcase/phase_anchors.py) 及其反例测试。
4. 下载 [Word 与 PPTX](../examples/README.md)，运行文件检查器。
5. 对照 [测试证据](testing.md)，查看接口行为与文件结果怎样相互验证。

教学编排、模型提示、私有接口配置和运行数据继续由作者私有管理。

[返回项目首页](../README.md)
