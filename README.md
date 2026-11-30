# feishu-gateway

飞书统一入口仓库：接收飞书消息与附件，识别任务类型，并将任务路由到对应 Runner。

## 仓库信息

| 项目 | 当前值 |
| --- | --- |
| 仓库 | `dryink965/feishu-gateway` |
| 可见性 | Public |
| 默认分支 | `main` |

## 系统边界

本仓库只负责入口层职责：

1. 接收和读取飞书消息。
2. 下载并校验消息附件。
3. 识别任务类型，生成统一任务记录。
4. 做消息去重、任务状态跟踪。
5. 将任务分发到目标 Runner，并回传可用状态。

目标下游：

- 旧 Runner：`dryink965/pipeline-runner`，保留现有讲义站及其他业务。
- 新教材 Runner：`dryink965/textbook-translation-runner`，负责教材专属处理。
- 私有教材数据仓库：`dryink965/textbook-translation-automation`，负责教材数据和成果存储；不是本仓库的任务执行器。

## 数据与安全边界

本仓库不保存教材原文、PDF、译文、MinerU 解析结果或其他教材内容，也不得提交真实飞书消息、个人信息、签名下载链接、Token、App Secret 或 API Key。

运行凭证应使用 GitHub Actions Secrets。日志只记录任务 ID、处理阶段、耗时和脱敏错误信息，不记录消息正文、附件内容或凭证。

## 当前阶段

目前完成仓库初始化和架构/协议草案。尚未接入飞书 API，尚未调用任何 Runner，尚未配置 Secrets，也未进行端到端测试。

在确认飞书事件订阅方式、附件下载流程、旧 Runner 和新教材 Runner 的实际触发接口之前，不实现猜测性的分发代码。

## 文档

- [系统架构](docs/ARCHITECTURE.md)
- [任务协议（草案）](docs/TASK-PROTOCOL.md)
- [ChatGPT 章节译文交接协议](docs/CHATGPT-TRANSLATION-HANDOFF.md)
- [部署与 Secrets 配置](docs/DEPLOYMENT.md)
