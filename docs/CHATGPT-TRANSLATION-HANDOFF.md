# ChatGPT 章节译文交接协议

状态：接口设计基线（尚未上线、尚未端到端验证）

## 1. 目的与边界

本协议定义 ChatGPT 生成的单章 Markdown 如何进入私有教材仓库，并由教材 Runner 校验、登记和触发后续构建。

- Gateway 负责飞书入口、任务身份和状态路由，不保存教材正文。
- ChatGPT/具备私有仓库写权限的执行端将章节 Markdown 写入私有仓库的 `books/<book-id>/translated/`。
- 私有教材仓库是教材内容的唯一正式存储位置。
- `textbook-translation-runner` 负责验证交接记录和调度构建。
- 不将 Markdown 正文、PDF、MinerU JSON 放入 `workflow_dispatch` 参数或公开 Runner 日志。

本协议不代表上述自动化能力已经部署。

## 2. 写入顺序

1. 读取 `book-inbox` 最新 commit、目标 `manifest.json` 和章节登记。
2. 从 `manifest.translation.chapters[]` 读取章节 `id` 与 `path`。不得自行猜测路径。
3. 仅允许写入 manifest 已登记的章节路径，且路径必须位于对应教材的 `translated/` 目录内。
4. 新章节文件使用 create；更新已有文件必须读取当前 blob SHA 并进行带 SHA 的更新。发生冲突时停止并重新读取，不得盲目覆盖。
5. 计算 UTF-8 文件内容的 SHA-256，并记录写入该文件的 Git commit SHA。
6. 触发教材 Runner 的交接验证工作流，传入元数据，不传正文。
7. Runner 验证分支、文件路径、内容 SHA-256、章节登记和源 commit 后，才登记交接成功。
8. 后续 PDF 构建必须从已验证的私有仓库 commit 读取译文。

## 3. 交接请求字段

建议字段：

| 字段 | 类型 | 规则 |
| --- | --- | --- |
| schema_version | string | 固定协议版本，例如 `1.0` |
| task_id | string | 上游任务唯一标识 |
| book_id | string | 私有仓库 `books/` 下的目录名 |
| chapter_id | string | 必须匹配 manifest 中的章节 id |
| translation_path | string | 必须与 manifest 登记路径完全一致 |
| content_sha256 | string | 章节 Markdown 原始 UTF-8 字节的 SHA-256 |
| content_commit_sha | string | 写入该章节文件的 Git commit |
| source_commit_sha | string | 本次生成所依据的 parsed/source 版本 |
| generator | string | 例如 `ChatGPT`；不含密钥或账户信息 |
| generated_at | string | ISO 8601 时间 |
| idempotency_key | string | 同一任务/章节版本的稳定幂等键 |

不得传递飞书签名下载 URL、访问令牌、教材正文或任何密钥。

## 4. 幂等与并发

- 同一 `task_id` 与相同 `content_sha256` 重复提交应返回已处理结果，不重复登记。
- 同一章节出现不同内容 SHA 时，视为新版本；不得静默覆盖旧版本。
- 更新已有章节前必须读取当前文件 SHA。GitHub contents API 的 SHA 冲突意味着并发写入，必须停止并重新协调。
- Runner 更新 manifest 时必须基于最新分支版本合并专属交接元数据，不能用旧 manifest 整体覆盖新 manifest。
- 同一教材的 manifest 写入应串行化；章节文件可按不同路径并行，但不得并行修改同一 manifest。

## 5. Manifest 写入约束

当前 manifest 已知章节登记位于 `translation.chapters[]`，章节项包含 `id`、`path`、`status` 等字段。交接验证器应在独立的 `chatgpt_delivery` 元数据命名空间登记记录，不擅自改写既有审校字段或将章节标记为人工验收通过。

建议记录：

```json
{
  "chatgpt_delivery": {
    "chapter_001": {
      "task_id": "task-...",
      "translation_path": "translated/chapter_001.zh.md",
      "content_sha256": "...",
      "content_commit_sha": "...",
      "source_commit_sha": "...",
      "generator": "ChatGPT",
      "generated_at": "2026-11-30T00:00:00Z",
      "validated_at": "2026-11-30T00:01:00Z",
      "status": "validated"
    }
  }
}
```

以上为建议结构，不代表当前 manifest 已含此字段。

## 6. 安全与质量

- 仅允许目标私有仓库的 `book-inbox` 分支。
- 校验路径规范，拒绝绝对路径、`..`、符号链接逃逸和非 Markdown 文件。
- 校验内容 SHA-256；可附加 UTF-8、空文件、替换字符和 Markdown 基础结构检查。
- 不把“文件已写入”或“SHA 校验通过”称为“译文质量审校通过”。
- 不触碰 `original/`、`parsed/`、`issues.md` 中与本次交接无关的内容。
- 不记录教材正文、签名 URL、Token 或 App Secret 到公开仓库和 Actions 日志。

## 7. 当前实现状态

- 私有仓库章节文件及 manifest 已存在：已通过只读检查确认。
- 章节写入协议：本文定义，尚未实现为服务。
- Runner 交接验证工作流：尚未实现。
- manifest 交接元数据登记：尚未实现。
- 从 ChatGPT 写入到 PDF 构建的端到端链路：尚未验证。
