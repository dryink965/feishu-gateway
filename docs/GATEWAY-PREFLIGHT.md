# Gateway 入口预检与上线门槛

## 已验证的配置

2026-11-30，Gateway 仓库的手动/分支触发只读预检已在 GitHub Actions 成功运行。

验证内容：
- 使用 Gateway 仓库 Secrets 完成飞书 tenant_access_token 认证。
- 通过 `RUNNER_PAT` 只读检出私有教材仓库 `book-inbox` 中的 `incoming/feishu_state.json`。
- 成功读取配置会话最近 20 条消息。
- 日志只输出总数、消息类型计数和 side_effects=none，不输出消息正文、文件名、chat_id、file_key 或 Token。

运行记录：`46433269010`。

## 真实消息格式只读 dry-run

2026-11-30，`Feishu routing dry run` 成功读取最近 50 条消息并运行分类器。

聚合结果：
- 消息类型：file 2、post 2、text 46。
- 分类结果：textbook 3、legacy 5、unknown 42。
- 识别原因：PDF 附件 2、明确教材意图 1、明确讲义意图 5、意图不足 42。
- 没有下载附件、回复飞书、写状态或触发下游工作流。

运行记录：`46433379303`。

这些数据仅证明当前会话最近 50 条消息的格式可被读取、分类器可运行；不能证明所有历史消息均已处理，也不能证明 PDF 下载、MinerU 或 Runner 分发已完成。

## Secrets

Gateway Actions 所需 Secrets 已在本次运行中实际通过验证：
- `FEISHU_APP_ID`
- `FEISHU_APP_SECRET`
- `RUNNER_PAT`

不要在日志或仓库中输出其值。

## 上线门槛

1. 完成持久化 inbox 状态与消息水位实现，并确保与旧 `feishu_state.json` 完全隔离。
2. 用脱敏真实消息样本扩充分类回归测试。
3. 明确 Gateway 持久化状态的私有存储位置和 PAT 最小写权限。
4. 实现教材附件下载、PDF 头/大小/SHA 校验、私有仓库入库和 MinerU 触发。
5. 将讲义处理改造成 Gateway 可调用的单任务适配器，同时保留现有多轮问答体验。
6. 为两个 Runner 实现 dispatch、run ID 对账、状态回传与失败恢复。
7. 端到端验证成功后，安排单入口切换窗口。

在以上条件满足前，不启用 Gateway 自动生产轮询，不停用旧 Runner。
