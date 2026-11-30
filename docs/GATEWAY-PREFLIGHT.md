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

## Gateway 增量扫描（手动，尚未生产启用）

新增 `gateway-inbox-scan.yml`，仅支持 workflow_dispatch，不配置 schedule。

`scripts/gateway_scan_once.py` 当前行为：
- 读取旧私有 `incoming/feishu_state.json` 中的 chat_id（不打印）。
- 读取独立私有状态 `incoming/gateway_state.json`。
- 按 create_time 水位回读，保留 60 秒重叠窗口。
- 使用有页数上限的分页读取；页数上限内仍有下一页时直接失败，不推进水位。
- 只处理用户消息，按消息 ID 哈希幂等登记。
- 私有状态中保留后续适配所需的 message_id、msg_type、file_key、file_name；不保存消息正文。
- 状态写入通过 GitHub Contents API 的 blob SHA 做乐观并发控制；遇到冲突直接失败，不覆盖。
- 空闲轮询不产生无意义的状态提交。

本扫描只写私有状态，不下载附件、不回复飞书、不派发 Runner。需要先通过手动运行验证 PAT 对私有教材仓库 Contents 的写权限，不能根据此前只读检出成功推断写权限。


## 首次持久化扫描验证（2026-11-30）

为避免合并到默认分支，曾在 `gateway-poller-foundation` 分支临时增加 push 触发以完成首次验证。验证成功后已移除该 push 触发，扫描工作流现已恢复为仅 `workflow_dispatch`，没有 schedule。

真实运行结果：
- Gateway 成功读取 Feishu 消息：52 条。
- 识别并登记新用户消息：4 条（textbook 2、unknown 2）。
- 使用 `RUNNER_PAT` 成功创建私有仓库 `incoming/gateway_state.json`。
- 私有状态提交 SHA：`9369433f428bd18a8dff38dff0dc220ce4163c6e`。
- 没有下载附件、回复飞书或触发下游 Runner。
- 该运行证明 Gateway PAT 对私有教材仓库 `book-inbox` 的 Contents 写入权限可用。

本次扫描的 52 条是该次 Feishu API 查询实际返回的消息数；不能据此声称已遍历全部历史消息。后续增量扫描依赖已保存的水位与重叠窗口。

同一批次中，测试工作流已通过，预检与只读 dry-run 也通过。首次验证用的临时 push 触发已移除；当前扫描工作流仅手动触发。


## PDF 临时下载模块（未接入生产链）

新增 `scripts/feishu_files.py`：
- 使用已由旧私有收书脚本验证过的 Feishu message resource API 路径。
- 下载到 Gateway Runner 的临时目录，不写入公开仓库。
- 流式读取，默认上限 200 MiB；校验 PDF 文件头并计算 SHA-256。
- 使用随机临时文件名，失败时清理残留文件。
- 返回临时路径、字节数和 SHA-256，后续适配器必须负责安全传输及清理。

该模块目前有模拟响应单元测试；尚未对真实飞书附件执行下载，也未连接私有仓库入库或 MinerU。不能把它视为完整教材收书链。


## PDF 入库链路（代码已接通，尚未用真实新 PDF 验证）

Gateway 扫描器现在会对满足全部条件的消息创建私有任务文件：
- 消息来自用户，分类结果为 textbook；
- 消息类型为 file；
- 文件名以 .pdf 结尾且包含 file_key；
- 任务 ID 使用完整 SHA-256 幂等键，book_id 从文件名安全生成。

任务写入私有教材仓库 `.gateway/tasks/<sha256>.json`，使用专用提交消息触发私有仓库 `gateway-textbook-intake.yml`。该工作流只监听 `.gateway/tasks/*.json`；处理结果写到 `.gateway/results/`，不会递归触发自身。

私有处理脚本负责：
- 飞书鉴权和按 message_id/file_key 下载；
- 200 MiB 限制、PDF 文件头和 SHA-256 校验；
- 与已有原始 PDF 内容查重；
- 将原 PDF 保存在 Runner 临时工作区的 `books/<book-id>/original/source.pdf`（该路径受 .gitignore 保护，不会提交）；
- 调用现有 MinerU 解析脚本；
- 将解析结果、manifest 和任务结果提交到私有 `book-inbox`；
- 通过飞书回复收书/解析状态。

注意：目前已完成代码连接和 Gateway 侧任务构造测试，但没有真实 PDF 新任务触发该私有工作流，也没有端到端验证 MinerU。原有 `feishu-inbox.yml` 仍保持运行，Gateway 不会因此自动切换或关闭旧入口。
