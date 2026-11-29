# 证据目录

| 文件 | 说明 |
| --- | --- |
| [integration-run.json](integration-run.json) | 原应用整体验收的脱敏日志节选，含运行结果、环境范围与原始记录 SHA |
| [rendering-checks.json](rendering-checks.json) | 实际课程生成、LibreOffice 页面检查与长动作分页的脱敏记录 |
| [public-checks.txt](public-checks.txt) | 公开组件和成果文件的逐项测试输出 |
| [public-run.json](public-run.json) | 本次公开测试命令、环境及源码和样例 SHA，可对照仓库内容核验 |
| [task-lifecycle-demo.json](task-lifecycle-demo.json) | 持久任务示例一次真实运行的最终状态、检查点与有序事件 |
| [artifact-audit.json](artifact-audit.json) | 由公开检查器生成的成果报告，含文件 SHA、图片 SHA、位置、原生文字和来源 |

`integration-run.json` 与 `rendering-checks.json` 来自原应用的隔离验收记录，按公开展示范围摘录，移除了私有路径与内部标识。`public-checks.txt` 和 `artifact-audit.json` 可使用本仓库代码与样例重新生成。

复跑命令和断言解释见 [测试说明](../docs/testing.md)。
