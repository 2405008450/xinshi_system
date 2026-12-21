"""生成云端两层 Nginx 上传路由。默认检查，--write 更新已标记的区块。"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = {"gateway": ROOT / "deploy/nginx-cloud-gateway.conf", "frontend": ROOT / "frontend/nginx.conf"}
BEGIN = "    # BEGIN upload routes (deploy/nginx_upload_limits.py)"
END = "    # END upload routes"

# 按请求总量预留 multipart 或 Base64 开销。共用接口由后端继续按文件类别校验。
# 排班导入没有显式大小上限，按其他 Excel 导入设置 12m。表情单张上限 10 KiB。
RULES = [
    ("64k", "chat", ["chat/emojis"]),
    ("110m", "chat", [
        "project-chat/attachments",
        "(project-chat/(annotation|translation)|chat/direct|chat/discussions)/[^/]+/files",
    ]),
    ("3m", "business", ["mail-inline-images", "company-logo-settings"]),
    ("6m", "business", [
        "resource-development/work/[^/]+/screenshots",
        "referral-development/records/[^/]+/images",
        "customer-statement-settings",
    ]),
    ("12m", "business", [
        "finance/collection-account", "finance/collection-accounts/(companies|personal)/[^/]+",
        "editor-screenshots/invoice-(pdf|ofd)",
        "annotation-ops/(accounts/import(/preview)?|custom-field-images)",
        "annotation-ops/projects/[^/]+/paired-workspace/contacts/[^/]+/attachments",
        "talents/region-match/import", "resource-development/import-preview",
        "schedules/translators/import(-demo(-v2)?)?(/preview)?",
    ]),
    ("22m", "business", [
        "editor-screenshots(/(file|design-file|contract-file))?", "mail-inline-images/file",
        "annotation-notices/sections/[^/]+/attachments",
        "project-notices/[^/]+/sections/[^/]+/attachments",
        "company-management/sections/[^/]+/(attachments|images)",
        "teams/[^/]+/attachments", "development-notes/blocks/[^/]+/files",
        "offboarding/cases/[^/]+/attachments", "invoice-workflow/projects/[^/]+/attachments",
        "sub-orders/import-list/parse", "attendance/field-work",
    ]),
    ("30m", "business", ["technical-development/tasks/[^/]+/files", "file-preview/(document|office/sessions)"]),
    ("52m", "business", ["manuscript-arrangements/(batches/[^/]+(/arrangements/[^/]+)?|[^/]+)/send"]),
    ("110m", "business", ["projects/annotation/(material-uploads|[^/]+/materials)(/.*)?"]),
    ("210m", "business", ["talents/[^/]+/attachments", "document-word-count/upload"]),
    ("510m", "business", ["translation-projects/[^/]+/ai-sync/upload"]),
]


def render(layer):
    blocks = [BEGIN]
    for limit, role, paths in RULES:
        backend = "backend-chat" if role == "chat" else "backend"
        upstream = "frontend:80" if layer == "gateway" else f"{backend}:8000"
        proto = "https" if layer == "gateway" else "$scheme"
        pattern = "|".join(paths)
        lines = [f"    location ~ ^/api/({pattern})$ {{", f"        client_max_body_size {limit};"]
        if layer == "frontend":
            lines.append("        rewrite ^/api/(.*)$ /$1 break;")
        lines.extend([
            f"        proxy_pass http://{upstream};",
            "        proxy_http_version 1.1;",
            "        proxy_set_header Host $host;",
            "        proxy_set_header X-Real-IP $remote_addr;",
            "        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;",
            f"        proxy_set_header X-Forwarded-Proto {proto};",
            "        proxy_connect_timeout 5s;",
            "        proxy_read_timeout 300s;",
            "        proxy_send_timeout 300s;",
            "    }",
        ])
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks + [END])


def update(content, layer):
    if content.count(BEGIN) != 1 or content.count(END) != 1:
        raise ValueError(f"{layer}: 上传配置标记缺失或重复")
    start = content.index(BEGIN)
    return content[:start] + render(layer) + content[content.index(END, start) + len(END):]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    for name, path in CONFIGS.items():
        original = path.read_text(encoding="utf-8")
        result = update(original, name)
        if result != original:
            if not args.write:
                raise SystemExit(f"{path} 与上传规则不一致，请执行 --write")
            path.write_text(result, encoding="utf-8")
