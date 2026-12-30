# Qwen4-35B-A3B 云端中转接入说明

鑫实云端已提供 OpenAI 兼容的对话接口，支持普通回复和流式输出。开发者只需接入云端中转，无需配置上游密钥。

## 1. 配置后端服务

按**发起请求的进程所在位置**设置环境变量 `QWEN_BASE_URL`。

| 运行位置 | QWEN_BASE_URL |
| --- | --- |
| 鑫实云服务器宿主机 | `http://127.0.0.1:18134/v1` |
| 已加入 `xinshi_prod_default` 网络的 Docker 容器 | `http://xinshi-qwen:8080/v1` |

开发电脑无法通过公网直连。容器内的 `127.0.0.1` 指向容器自身。其他环境请联系管理员确认接入方式。

- 模型名固定为 `qwen/qwen4-35b-a3b`，请保留完整前缀。
- 请向管理员提供服务名和运行环境，由管理员为获准服务注入 `QWEN_API_KEY`。不要将密钥放进前端、代码仓库、日志或群聊。
- 直接使用 HTTP 时，请求头使用 `Authorization: Bearer <QWEN_API_KEY 的值>`。POST 请求使用 `Content-Type: application/json`。
- 在上述 Base URL 后拼接 `/models`（GET）或 `/chat/completions`（POST），只保留一层 `/v1`。

## 2. 验证模型能否回复

在已配置上述两个环境变量、已安装 `openai` 包的 Python 后端中运行以下示例。

```python
import os
from openai import OpenAI

client = OpenAI(
    base_url=os.environ["QWEN_BASE_URL"],
    api_key=os.environ["QWEN_API_KEY"],
    timeout=310,
)
params = {
    "model": "qwen/qwen4-35b-a3b",
    "messages": [{"role": "user", "content": "只回复 OK"}],
    "reasoning_effort": "none",
    "max_tokens": 256,
}
reply = client.chat.completions.create(**params)
print(reply.choices[0].message.content)
```

预期输出为 `OK`。模型列表只反映中转配置，验证上游模型是否可用时请实际发送一条测试消息。

如需流式输出，保留上面的 `client` 和 `params`，将最后两行替换为以下代码。

```python
for chunk in client.chat.completions.create(**params, stream=True):
    if chunk.choices:
        print(chunk.choices[0].delta.content or "", end="", flush=True)
```

## 3. 使用限制与排查

请求内容会发送至 OpenRouter 和模型供应商，按用量计费。请仅提交获准外发的数据。所有调用方共用 4 个并发名额，单次请求体上限为 8 MiB。

| 现象 | 建议处理 |
| --- | --- |
| 连接失败 | 核对运行位置、Base URL 和 Docker 网络 |
| 401 | 检查密钥是否已注入，HTTP 请求是否带 Bearer 头 |
| 413 | 缩小单次请求体 |
| 429 | 降低并发，逐步延长重试间隔 |
| 502 或持续超时 | 请管理员检查OpenRouter 连通性和模型可用性 |
| 正文为空且 `finish_reason` 为 `length` | 提高 `max_tokens`，或按示例关闭推理 |
