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

运行凭证使用 GitHub Actions Secrets。日志只记录任务 ID、处理阶段、耗时和脱敏错误信息，不记录消息正文、附件内容或凭证。

## 当前实现状态

- 架构、任务协议和 ChatGPT 章节译文交接协议：已有文档基线。
- `gateway-poller-foundation` 分支：新增手动只读飞书预检脚本与 workflow。
- 预检 workflow：尚未配置 Gateway 仓库 Secrets，尚未实际运行。
- 统一轮询、消息分类/去重、双 Runner 分发和飞书状态回传：尚未实现。
- 生产飞书入口仍由旧 `pipeline-runner` 的现有工作流承担；本仓库当前没有 schedule，不会与它争抢消息。

## 文档

- [系统架构](docs/ARCHITECTURE.md)
- [任务协议（草案）](docs/TASK-PROTOCOL.md)
- [ChatGPT 章节译文交接协议](docs/CHATGPT-TRANSLATION-HANDOFF.md)
- [部署与 Secrets 配置](docs/DEPLOYMENT.md)
- [Gateway 入口预检与上线门槛](docs/GATEWAY-PREFLIGHT.md)
- [路由分类与幂等规则](docs/ROUTING-AND-IDEMPOTENCY.md)
