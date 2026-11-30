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
- 只保存 task_id、task_type、status 和 create_time，不保存正文、附件名或 file_key。
- 水位单调递增；空批次不前进。
- 原子写入本地 JSON，调用方负责决定何时提交到私有仓库。
- processed 索引最多保留 5000 条，按 create_time 清理最旧记录。

该模块和单元测试已提交；尚未接入在线轮询，也尚未将状态写入私有仓库。
