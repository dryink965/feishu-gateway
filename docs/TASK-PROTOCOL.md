# 统一任务协议（草案）

> 本协议定义 Gateway 内部分类结果和 Runner 适配器之间的最小任务信封。它仍不是生产接口；下游触发和持久化策略必须以实际 workflow/脚本为准。

## 1. 设计原则

- 任务信封只传递路由和追踪所需的元数据。
- 不把教材正文、PDF 二进制、译文、飞书 file_key 或签名下载 URL 写入公开任务记录。
- 原始飞书 message_id 只用于内部短期查重；持久化任务记录优先保存其 SHA-256。
- 使用稳定 task_id 与 idempotency_key，重复消息不能重复启动下游。
- 任务类型不确定或意图冲突时进入 needs_clarification，不猜测路由。
- 公共任务信封不等于两个 Runner 采用相同 workflow_dispatch 输入。

## 2. 当前分类器输出字段

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| schema_version | string | 当前为 `0.1` |
| task_id | string | 来源 chat/message 组合哈希的稳定短 ID |
| idempotency_key | string | `feishu:{chat_id}:{message_id}` 的 SHA-256 |
| source.platform | string | 固定为 `feishu` |
| source.message_id_hash | string | message_id 的 SHA-256，不保存原始 ID |
| task_type | string | `textbook`、`legacy` 或 `unknown` |
| target_runner | string/null | 教材 Runner、旧 Runner 或 null |
| status | string | `classified` 或 `needs_clarification` |
| classification_reason | string | 机器可读的分类原因代码 |
| created_at | string | UTC ISO 8601 时间 |
| attachment_present | boolean | 是否检测到附件，不含附件内容或 file_key |

当前分类规则：
- PDF 附件且无讲义冲突意图 -> textbook。
- 音视频附件或 Bilibili 链接且无教材冲突意图 -> legacy。
- 明确教材意图 -> textbook。
- 明确讲义意图 -> legacy。
- 混合冲突、未知附件、缺少意图 -> unknown / needs_clarification。

文件名只用于判断扩展名，不写入输出。文件名本身不能将普通文本消息升级为某个业务类型。分类器是第一阶段规则，正式上线前必须用脱敏真实样本补充回归测试。

## 3. 状态语义

- received：事件/消息已被入口读取。
- classified：已识别任务类型和目标。
- needs_clarification：意图不明确，等待用户补充。
- queued：已登记到持久化任务队列，尚未调用下游。
- dispatching：正在调用下游。
- dispatched：下游明确受理，并已记录可追踪的 workflow/run 标识。
- processing：下游已启动且尚未完成。
- succeeded：下游明确报告成功。
- failed：当前阶段失败，保留错误代码和可重试信息。
- cancelled：任务被明确取消。

只发出 HTTP 请求不等于下游受理；必须检查响应状态，并保存 run ID/URL 或其他可验证受理凭据。

## 4. 幂等与水位

- 消息去重键由平台、chat_id、message_id 组成后做 SHA-256。
- 消息水位按会话独立维护，使用飞书 create_time；必须处理相同时间戳、分页和迟到消息，不能只依赖单一时间戳丢弃记录。
- 先把消息登记为 queued，再调用下游；调用成功后登记 dispatched。若调用结果不确定，先查询/对账，不盲目重复派发。
- 状态写入使用 GitHub Contents API 时必须带最新 blob SHA；发生 409/并发冲突时重新读取并合并，不覆盖他人更新。
- 任务记录不得保存正文、附件 file_key、临时下载 URL、App Secret 或访问 Token。

## 5. Runner 适配器现状（已检查当前 main）

### 教材 Runner：`dryink965/textbook-translation-runner`

已确认存在的手动 workflow：
- `validate-chatgpt-translation.yml`：要求 book_id、chapter_id、translation_path、content_sha256、content_commit_sha、source_commit_sha、task_id、idempotency_key 等输入。
- `translate-initial.yml`：可选 book_id/chapter/max_chunks/max_tokens/probe 等输入。
- `review-translation.yml`：可选 book_id/chapter/max_items/max_tokens/probe 等输入。
- `build-pdf.yml`：book_id/build_scope/allow_missing_chars 等输入。

当前没有经过验证的 Gateway PDF 上传/收书入口。现有飞书 PDF 下载和 MinerU 解析仍位于私有教材仓库脚本与旧轮询链路；不能假设仅 dispatch 新 Runner 就能把 PDF 送入 MinerU。

### 旧 Runner：`dryink965/pipeline-runner`

- `feishu-inbox.yml` 当前是统一轮询/自续跑工作流，同时调用教材收书脚本和讲义处理脚本。
- `course-notes-bilibili.yml` 是讲义业务实际下游工作流。
- `scripts/feishu_course_intake.py` 当前自己读取飞书消息、维护讲义状态并调用 `course-notes-bilibili.yml`；它不是一个可直接接收 Gateway 任务信封的无状态处理器。

因此，Gateway 到两个 Runner 的适配器仍需专门开发，不能把当前轮询工作流误当成现成的任务接收 API。

## 6. Runner 适配器定稿前需要明确

- Gateway 如何安全地把 PDF 附件传入教材数据仓库并触发 MinerU。
- 讲义车道如何从当前“自己轮询飞书”改为接收单条 Gateway 任务，同时保留现有问答式课程名/讲次名/标题交互。
- 两个 Runner 的最小权限触发凭证。
- workflow run ID、状态查询和飞书回执格式。
- 重试、超时、重复 dispatch 与人工恢复机制。

在这些问题解决并通过端到端测试之前，不启用 Gateway 生产轮询，不停用旧入口。
