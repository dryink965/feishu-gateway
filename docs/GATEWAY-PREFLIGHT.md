# Gateway 入口预检

## 当前实现

本阶段在 `gateway-poller-foundation` 分支加入了一个手动、只读的 GitHub Actions 预检：

- 使用 Gateway 仓库中的 `FEISHU_APP_ID` / `FEISHU_APP_SECRET` 申请 tenant access token。
- 只读检出私有教材仓库 `book-inbox` 中的 `incoming/feishu_state.json`，读取已登记的飞书 chat_id。
- 只读取该会话最近最多 20 条消息的类型计数。
- 不下载附件、不回复飞书、不修改状态、不触发 Runner、不执行 MinerU。
- 不启用 schedule，不与旧 Runner 的生产轮询器竞争。

## 需要在 feishu-gateway 仓库配置的 Secrets

| Secret | 用途 | 最小权限/说明 |
| --- | --- | --- |
| `FEISHU_APP_ID` | 飞书应用身份 | 与当前机器人应用相同 |
| `FEISHU_APP_SECRET` | 飞书应用认证 | 不得写入仓库文件 |
| `RUNNER_PAT` | 只读检出私有教材仓库 | 仅需对 `textbook-translation-automation` 的 Contents: Read |

这些 Secrets 需要在 GitHub 仓库设置中单独配置；其他仓库的 Secrets 不会自动继承到 Gateway。

## 验收标准

1. 手动运行 `Feishu gateway preflight` 成功。
2. 日志只出现消息总数和按 msg_type 聚合的计数，不出现正文、文件名、file_key、chat_id、token 或附件 URL。
3. 失败时不修改任何仓库状态。
4. 在此预检通过之前，不配置 Gateway 自动轮询，不停用旧 Runner。

## 后续接入顺序

1. 只读盘点旧 Runner 的课程车道与私有教材收书脚本依赖。
2. 在 Gateway 建立统一消息水位、去重和路由状态；先做 dry-run。
3. 将 PDF 车道和讲义车道分别接入 Gateway 调度，保留既有业务处理逻辑。
4. 对下游 dispatch、状态回传、失败重试做测试。
5. 在明确的单入口切换窗口内，先验证 Gateway 稳定，再停止旧 Runner 中的重复轮询步骤；保留旧 Runner 的讲义处理 workflow。
