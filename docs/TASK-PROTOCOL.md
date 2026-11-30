# 统一任务协议（草案）

> 本文定义 Gateway 与 Runner 之间拟采用的最小公共任务信封。它不是已上线接口；在检查两个 Runner 的实际工作流和触发参数后，必须再定稿。

## 1. 设计原则

- 任务信封只传递路由和追踪所需的元数据。
- 不把教材正文、PDF 二进制、译文或解析 JSON 塞进任务 JSON。
- 敏感附件使用受控的短期传递机制；具体机制待确认下游接口后决定。
- 使用稳定 task_id 与 idempotency_key，避免重复执行。
- 任务类型不确定时进入澄清状态，不猜测路由。

## 2. 建议字段

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| schema_version | string | 协议版本，例如 `0.1` |
| task_id | string | Gateway 生成的唯一任务标识 |
| idempotency_key | string | 来源消息的稳定去重键 |
| source.platform | string | 来源平台，当前为 `feishu` |
| source.message_id | string | 飞书消息标识 |
| source.chat_id | string | 会话标识；下游确有需要时才传递 |
| task_type | string | `legacy`、`textbook` 或 `unknown` |
| target_runner | string | `pipeline-runner`、`textbook-translation-runner` 或 null |
| status | string | `received`、`classified`、`needs_clarification`、`dispatched`、`failed` |
| created_at | string | UTC ISO 8601 时间 |
| attachment_refs | array | 附件元数据/受控引用，不包含文件正文 |
| user_intent | string | 经必要脱敏的任务意图摘要 |

## 3. 状态语义

- received：已接收事件，尚未完成分类。
- classified：已识别任务类型和目标。
- needs_clarification：意图不明确，等待用户补充。
- dispatched：下游 Runner 已明确受理；仅发出 HTTP 请求不等于受理成功。
- failed：当前阶段失败，保留错误代码和可重试信息。

后续可按实际运行需要增加 queued、processing、succeeded、cancelled 等状态。状态机定稿前不得把“已发送请求”报告为“任务已成功启动”。

## 4. Runner 适配器

Gateway 内部应通过适配器隔离两个 Runner 的触发方式。公共任务信封不意味着两个 Runner 必须使用相同 GitHub Actions workflow 或相同输入参数。

适配器需要分别明确：
- 触发目标仓库和 workflow。
- workflow_dispatch 或 repository_dispatch 等真实触发机制。
- 必填 inputs / client_payload。
- 凭证权限范围。
- 下游 run ID / URL 如何回传。
- 重试和重复触发如何保证幂等。

以上信息须通过只读检查目标仓库的工作流和脚本确认后填写。
