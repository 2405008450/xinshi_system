# Qwen4 OpenRouter 中转

云主机进程使用 `http://127.0.0.1:18134/v1`，接入 `xinshi_prod_default` 网络的容器使用 `http://xinshi-qwen:8080/v1`。只供可信后端调用。云端管理员从 `/etc/xinshi/qwen4/token` 向获准服务注入 `QWEN_API_KEY`，不要放入前端、仓库或日志。每个调用方目前共用同一个凭据。

支持 `GET /v1/models` 和 `POST /v1/chat/completions`。模型列表只反映配置，检查上游可用性时请实际发送一条合成消息。请求体最多 8 MiB，最多同时处理 4 条请求，超出返回 429。请求内容将发往 OpenRouter 及其模型供应商，按上游用量计费。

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

独立容器 `xinshi-qwen` 使用 HTTPS 直连 OpenRouter，固定模型为 `qwen/qwen4-35b-a3b`。旧 Ollama 隧道已停用。生产机保留已停止的 `xinshi-qwen-ollama` 容器，恢复旧链路前须重新确认算力机及 SSH 主机身份。

将 `deploy/qwen_relay.py` 部署到 `/etc/xinshi/qwen4/qwen_relay_openrouter.py`。同目录下的 `openrouter_key` 只允许中转用户读取（0600），与内部 token 分开管理。密钥轮换后重建容器以刷新文件挂载。以下命令在生产机上使用现有镜像，执行前核对镜像及用户 ID，原同名容器需先停止并改名。

```sh
sudo docker run -d --name xinshi-qwen --network xinshi_prod_default --user 995:987 --read-only --cap-drop ALL --security-opt no-new-privileges --memory 512m -w /relay -v /etc/xinshi/qwen4/token:/relay/token:ro -v /etc/xinshi/qwen4/openrouter_key:/relay/openrouter_key:ro -v /etc/xinshi/qwen4/qwen_relay_openrouter.py:/relay/qwen_relay.py:ro --restart unless-stopped -p 127.0.0.1:18134:8080 xinshi_prod-backend:70fe321b python -B -m uvicorn qwen_relay:app --host 0.0.0.0 --port 8080 --no-access-log
```

切换后从后端分别验证普通、流式和合成图片请求。下线时停止并移除中转容器，撤销临时密钥并清理对应密钥文件。
