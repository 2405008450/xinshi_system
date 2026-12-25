# 临时 Qwen 算力中转

云主机进程使用 `http://127.0.0.1:18134/v1`，接入 `xinshi_prod_default` 网络的容器使用 `http://xinshi-qwen:8080/v1`。只供可信后端调用。云端管理员从 `/etc/xinshi/qwen4/token` 向获准服务注入 `QWEN_API_KEY`，不要放入前端、仓库或日志。每个调用方目前共用同一个凭据。

支持 `GET /v1/models` 和 `POST /v1/chat/completions`。模型列表只反映配置，检查上游可用性时请实际发送一条合成消息。请求体最多 8 MiB，最多同时处理 4 条请求，超出返回 429。模型冷启动可能需要较长时间。

```python
import os
from openai import OpenAI

client = OpenAI(
    base_url=os.getenv("QWEN_BASE_URL", "http://127.0.0.1:18134/v1"),
    api_key=os.environ["QWEN_API_KEY"],
    timeout=310,
)
reply = client.chat.completions.create(
    model="qwen/qwen4-35b-a3b",
    messages=[{"role": "user", "content": "只回复 OK"}],
    reasoning_effort="none",
    max_tokens=256,
)
print(reply.choices[0].message.content)
```

流式调用使用 `stream=True` 并逐块读取 `choices[0].delta.content`。启用推理时请为推理和正文预留足够的输出额度。

## 运维

独立容器 `xinshi-qwen` 运行 `deploy/qwen_relay.py`，通过 `xinshi-qwen-tunnel.service` 提供的 Unix 套接字连接临时算力机 Ollama，固定使用 `qwen4:35b-a3b-q4_K_M`。算力机停机时没有备用模型。更换实例时需核对 SSH 主机公钥、更新隧道目标并重新授权专用公钥。

下线时在云主机停止并移除 `xinshi-qwen` 容器，执行 `sudo systemctl disable --now xinshi-qwen-tunnel`，并在算力机撤销注释为 `xinshi-qwen-relay` 的专用公钥。此操作不涉及业务数据库。
