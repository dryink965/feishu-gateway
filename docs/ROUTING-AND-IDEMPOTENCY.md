# Gateway 路由与幂等规则

## 已落地的纯函数分类器

`scripts/classify_message.py` 从单条飞书 message JSON 读取：
- message_id / chat_id；
- msg_type；
- body.content 中的 text、file_name、file_type。

输出脱敏的任务信封。它不请求飞书、不下载附件、不写 GitHub、不触发工作流、不回复用户。

分类：
- PDF -> textbook（但与讲义意图冲突时 unknown）。
- 音视频或 Bilibili 链接 -> legacy（但与教材意图冲突时 unknown）。
- 明确教材/讲义意图可辅助分类。
- 未识别附件、冲突意图、无充分意图 -> needs_clarification。

输出不含消息正文、文件名、file_key、原始 message_id 或 chat_id。幂等键由 chat_id + message_id 哈希生成；task_id 基于幂等键稳定生成。

## 当前限制

1. 分类器目前是确定性规则，不使用模型，不应将其视为复杂自然语言意图理解。
2. 仅按扩展名识别附件类型；真实飞书附件 payload 可能有其他结构，需用脱敏样本测试。
3. 当前还没有持久化任务队列、消息水位、附件临时传递和 Runner dispatch。
4. 旧讲义脚本当前自己轮询飞书并维护问答状态，尚不能由 Gateway 直接调用为单条任务处理器。
5. 新教材 Runner 有初译、审校、构建和 ChatGPT 交接 workflow，但 PDF 下载/MinerU 入库仍依赖现有私有仓库收书脚本。

## 回归测试

运行：

```bash
python -m unittest discover -s tests -v
```

测试覆盖 PDF 路由、音视频路由、Bilibili 路由、意图冲突、未知附件、稳定幂等键和必需标识缺失。

## 生产切换门槛

- 用脱敏真实飞书消息样本验证分类器；
- 实现持久化 inbox、分页水位、重复消息防护；
- 实现 PDF 临时传递、校验、入库和 MinerU dispatch；
- 将讲义问答状态从旧轮询脚本迁移为 Gateway 统一状态；
- 为两个 Runner 建立独立适配器并验证下游受理回执；
- 状态回传和失败重试端到端测试；
- 明确切换窗口，确认 Gateway 不会与旧轮询器同时消费消息。


## 私有 inbox 状态模块

`scripts/gateway_state.py` 已加入独立的 Gateway 状态结构：
- 与旧 `incoming/feishu_state.json` 分离，目标文件为私有仓库中的 `incoming/gateway_state.json`。
- chat_id 只保存 SHA-256 绑定值，不保存明文。
- 消息以 chat_id + message_id 的 SHA-256 去重。
- 状态基础记录包含 task_id、task_type、status 和 create_time；在线扫描器另外在私有仓库的 source 字段保存后续处理所需的 message_id、msg_type、file_key、file_name，不保存消息正文。该元数据只进入私有教材仓库，不进入公开 Gateway 仓库或 Actions 日志。
- 水位单调递增；空批次不前进。
- 原子写入本地 JSON，调用方负责决定何时提交到私有仓库。
- processed 索引最多保留 5000 条，按 create_time 清理最旧记录。

该模块和单元测试已提交；尚未接入在线轮询，也尚未将状态写入私有仓库。

## Feishu API 与增量扫描实现

- `scripts/feishu_api.py` 提供飞书认证和分页消息读取。
- 单页最多 50 条，扫描最多 10 页；达到上限但 Feishu 仍返回 has_more 时失败关闭，禁止把不完整批次当成完整批次。
- Feishu 查询 start_time 使用秒级时间戳，消息 create_time 为毫秒；水位回查默认回退 60 秒，覆盖同秒消息和迟到消息。
- `scripts/github_contents.py` 使用 GitHub Contents API 读取/写入私有 JSON，并使用当前 blob SHA 作为乐观锁；冲突不自动覆盖。
- `scripts/gateway_scan_once.py` 仅扫描用户消息并在私有仓库记录脱敏分类及必要源引用。当前只保留 message_id、msg_type、file_key、file_name，不保存消息正文。
- 扫描脚本是手动工作流，不自动运行；只有在人工运行并验证 PAT 写权限后，才算真实持久化通过。


## 下游工作流分发适配器（代码已实现，尚未在线触发）

`scripts/github_dispatch.py` 提供受限的 GitHub Actions workflow_dispatch 客户端：
- 目标仓库固定为 `dryink965/textbook-translation-runner`，分支固定为 `main`。
- 仅允许 `translate-initial.yml`、`review-translation.yml`、`build-pdf.yml` 和 `validate-chatgpt-translation.yml`。
- 对 workflow 名称、输入字段、book_id、build_scope 和交接 SHA-256 做本地校验。
- 不允许调用旧 Runner 的 `feishu-inbox.yml` 或任意 workflow。
- GitHub API 只有返回 HTTP 204 才视为 dispatch 已受理；不会把受理等同于任务成功。

当前只是可复用适配器，尚未接入扫描主流程，也没有对真实 Runner 发起 dispatch。在线使用前需确认 Gateway 的 `RUNNER_PAT` 对目标 Runner 具有 Actions write 权限，并增加 run_id 回查、状态回传和幂等派发记录。


## 飞书 PDF 临时下载

`scripts/feishu_files.py` 新增有界流式下载：
- 使用 Feishu message resource API（路径与旧私有收书脚本一致）。
- 默认 200 MiB 上限、PDF 文件头校验、SHA-256 指纹。
- 写入随机临时文件，失败自动清理；不写入公开仓库。
- 目前只完成模块和模拟响应测试，未接入任务扫描、私有仓库入库或 MinerU。


## 旧讲义入口兼容协议

新增 `scripts/legacy_course_protocol.py`，把旧 `feishu_course_intake.py` 的两步交互抽成纯状态机：
1. B站链接或支持的音视频文件 → 询问“课程名 讲次名”；
2. 接收两段名称（`#` 表示自动）→ 询问标题；
3. 接收标题（`#` 表示自动）→ 生成调用 `course-notes-bilibili.yml` 所需的 workflow/ref/inputs；
4. 新来源可覆盖尚未完成的 pending；无关消息保持 pending 不变。

该模块不联网、不读写 GitHub 状态、不回复飞书、不触发工作流。它是协议兼容层和单元测试基础，不代表 Gateway 已接管旧讲义入口。旧 `feishu-inbox.yml` 与 `feishu_course_intake.py` 仍是当前实际生产入口；Gateway 讲义轮询和状态迁移尚未启用，避免双重回复和旧 pending 状态竞争。


## 旧讲义状态迁移边界

旧讲义会话的权威状态当前仍在私有 `dryink965/course-notes-inbox` 的 `incoming/feishu_course_state.json`。Gateway 新增 `scripts/legacy_course_state.py`，用于校验并生成独立状态快照；它保留原 chat_id、毫秒 watermark 和完整 pending（包括 q1/q2、B站/录音来源字段），不联网、不写仓库。

Gateway 未来状态文件必须放在 course-notes-inbox 私有仓库的独立路径，不能复用教材仓库的 `incoming/gateway_state.json`。目前尚未配置或验证 Gateway 对该仓库的写权限，也没有启用状态快照写入、飞书回复或旧工作流 dispatch。旧 poller 仍是唯一活动处理者；在具备单一消费者切换/回滚方案前，不可并行启用 Gateway 讲义处理。

旧工作流 `course-notes-bilibili.yml` 的实际 dispatch inputs 已核对为：`bilibili_url`、`course`、`lecture`、`course_name`、`lecture_title`、`feishu_message_id`、`feishu_file_key`、`feishu_file_name`，均为可选字符串。Gateway 协议适配器生成的参数需按来源选择 B站或飞书录音字段；尚未执行真实 dispatch。
