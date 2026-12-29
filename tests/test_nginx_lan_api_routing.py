"""静态校验局域网 Nginx 只读查询分流规则；不启动 Nginx、不访问网络或数据库。"""
from pathlib import Path
import re

import pytest

CONFIG = Path(__file__).resolve().parents[1] / "deploy" / "nginx-lan.conf"
TEXT = CONFIG.read_text(encoding="utf-8")


def _map_block(variable):
    match = re.search(r"map\s+(\S+(?:\s+\S+)*?)\s+\$" + variable + r"\s*\{(.*?)\n\s*\}", TEXT, re.S)
    assert match, f"未找到 ${variable} 的 map 定义"
    return match.group(2)


def _rules():
    body = _map_block("xinshi_api_target")
    default = re.search(r"^\s*default\s+(\w+);", body, re.M).group(1)
    rules = [(re.compile(pattern), value)
             for pattern, value in re.findall(r'^\s*"~([^"]+)"\s+(\$?\w+);', body, re.M)]
    assert rules, "分流 map 中没有正则规则"
    return default, rules


def route(method, uri, split="on", database_only=None):
    """按 nginx map 语义：正则按书写顺序匹配，首个命中生效，否则取 default。"""
    default, rules = _rules()
    key = f"{split} {method} {uri}"
    for pattern, value in rules:
        if pattern.search(key):
            if value == '$xinshi_translation_write':
                block = _map_block('xinshi_translation_write')
                assert 'default lan;' in block and '"1" cloud_statement;' in block
                return 'cloud_statement' if database_only == '1' else 'lan'
            return value
    return default


def test_split_switch_defaults_off_in_repository():
    # Nginx 直接读取仓库文件；默认关闭，前置条件通过后由运维在服务器上开启。
    body = _map_block("xinshi_cloud_read_split")
    assert re.search(r"^\s*default\s+off;", body, re.M)


@pytest.mark.parametrize("uri", [
    "/api/projects/translation/page",
    "/api/talents/page",
    "/api/clients",
    "/api/notifications",
    "/api/manuscript-arrangements/context",
    "/api/manuscript-arrangements/batches/page",
    "/api/manuscript-arrangements/batches",
    "/api/project-files/project/7f0c",
    "/api/project-files/count",
    "/api/translation-statement-workspaces/c1/history",
    "/api/resource-development/issues",
])
def test_plain_queries_go_to_cloud(uri):
    assert route("GET", uri) == ('cloud_statement' if uri.startswith('/api/translation-statement-workspaces/') else 'cloud')


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"])
@pytest.mark.parametrize("uri", [
    "/api/manuscript-arrangements/batches",
    "/api/manuscript-arrangements/batches/d1/send",
    "/api/manuscript-arrangements/batches/d1/arrangements/a1/selected-files",
    "/api/project-files/source-path/inspect",
    "/api/sub-orders/source-files",
    "/api/talents/page",
])
def test_non_get_requests_stay_on_lan(method, uri):
    assert route(method, uri) == "lan"


@pytest.mark.parametrize("uri", [
    # 共享目录与邮件（稿件安排）
    "/api/manuscript-arrangements/projects/p1/dispatch-files",
    "/api/manuscript-arrangements/mail-status",
    "/api/manuscript-arrangements/batches/d1/arrangements/a1/mail-preview",
    "/api/mail-settings/daily-report-policies",
    "/api/project-mails/recipient-groups",
    "/api/mail-inline-images/i1/content",
    # 鉴权、推送、健康检查、截图签名、Office
    "/api/auth/session",
    "/api/auth/captcha/required",
    "/api/auth/mail-account",
    "/api/push/public-key",
    "/api/health/db",
    "/api/editor-screenshots/s1",
    "/api/thoughts-ai/latest",
    "/api/projects/annotation/office/sessions/o1",
    # 本机磁盘附件、图片、资料
    "/api/talents/p1/attachments/a1",
    "/api/teams/t1/attachments",
    "/api/teams/t1/attachments/a1",
    "/api/annotation-notices/sections/s1/attachments/a1",
    "/api/project-notices/translation/sections/s1/attachments/a1",
    "/api/annotation-ops/custom-field-images/i1",
    "/api/annotation-ops/projects/p1/paired-workspace/contacts/r1/attachments/a1",
    "/api/projects/annotation/p1/task-images",
    "/api/projects/annotation/p1/materials",
    "/api/project-chat/attachments/a1",
    "/api/chat/discussions/d1/files/f1",
    "/api/company-management/sections/s1/images/i1",
    "/api/talents/duplicate-review/operations/o1/original-data/attachments/a1",
    # 导出、模板、Excel/PDF
    "/api/projects/translation/export",
    "/api/projects/translation/reconciliation-export",
    "/api/daily-reports/2026-11-07/export",
    "/api/schedules/translators/import-template",
])
def test_file_mail_and_environment_reads_stay_on_lan(uri):
    assert route("GET", uri) == "lan"


def test_switch_off_keeps_ordinary_queries_on_lan():
    assert route("GET", "/api/talents/page", split="off") == "lan"
    assert route("GET", "/api/projects/translation/page", split="off") == "lan"


@pytest.mark.parametrize("path", [
    "/api/chat/discussions/11111111-1111-1111-1111-111111111111/group",
    "/api/project-chat/annotation/11111111-1111-1111-1111-111111111111/group",
    "/api/chat/messages/search",
    "/api/chat/topics",
    "/api/notifications",
    "/api/notifications/page",
    "/api/notifications/filter-options",
    "/api/notifications/unread-count",
    "/api/chat/direct/11111111-1111-1111-1111-111111111111/messages",
    "/api/project-chat/11111111-1111-1111-1111-111111111111/messages",
    "/api/project-chat/annotation/11111111-1111-1111-1111-111111111111/timeline",
    "/api/chat/mentions/11111111-1111-1111-1111-111111111111/target",
    "/api/chat/mentions",
    "/api/chat/mentions/senders",
    "/api/chat/conversations/discussion/11111111-1111-1111-1111-111111111111/deadline-context",
    "/api/chat/conversations/discussion/11111111-1111-1111-1111-111111111111/project-context",
    "/api/chat/conversations/discussion/11111111-1111-1111-1111-111111111111/progress-context",
    "/api/work-items/project-tasks",
    "/api/work-items/my-projects",
    "/api/chat/sessions/history",
    "/api/chat/sessions/updates",
])
def test_chat_database_reads_route_to_cloud_even_when_split_off(path):
    for split in ("off", "on"):
        assert route("GET", path, split) == route("GET", path + "/", split) == "cloud"
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            assert route(method, path, split) == "lan"


def test_only_catalog_get_can_reconnect_before_tls_completes():
    for split in ('off', 'on'):
        for path in ('/api/chat/sessions', '/api/chat/sessions/'):
            assert route('GET', path, split) == 'catalog'
            for method in ('POST', 'PUT', 'DELETE', 'PATCH', 'HEAD', 'OPTIONS'):
                assert route(method, path, split) == 'lan'
    assert 'map $upstream_connect_time $xinshi_catalog_failure' in TEXT
    rules = _map_block('xinshi_catalog_failure')
    assert re.search(r'"-"\s+@xinshi_catalog_reconnect;', rules)
    assert 'default @xinshi_lan_read_fallback;' in rules
    inc = CONFIG.with_name('nginx-lan-catalog.inc').read_text(encoding='utf-8')
    assert TEXT.count('include E:/xinshi_system/deploy/nginx-lan-catalog.inc;') == 2
    for directive in ('proxy_next_upstream off;', 'proxy_intercept_errors off;',
                      'proxy_ssl_verify on;', 'proxy_ssl_name www.oa.xinshify.com.cn;',
                      'proxy_set_header X-Request-ID $request_id;', 'proxy_connect_timeout 1400ms;'):
        assert directive in inc
    retry = re.search(r'location @xinshi_catalog_reconnect \{(.*?)\n        \}', TEXT, re.S).group(1)
    assert 'error_page 502 504 = @xinshi_lan_read_fallback;' in retry
    assert '$xinshi_catalog_failure' not in retry


@pytest.mark.parametrize("split", ["off", "on"])
@pytest.mark.parametrize("group", ["project-chat/annotation", "chat/discussions"])
def test_group_reads_can_fall_back_but_sends_cannot(group, split):
    path = f"/api/{group}/550e8400-e29b-41d4-a716-446655440000/messages"
    for suffix in ("", "/"):
        assert route("GET", path + suffix, split) == "cloud"
        assert route("POST", path + suffix, split) == "cloud_chat"
    for method in ("PUT", "PATCH", "DELETE", "OPTIONS"):
        assert route(method, path, split) == "lan"
    for suffix in ("/42/recall", "-extra", "/attachments"):
        assert route("POST", path + suffix, split) == "lan"


@pytest.mark.parametrize("split", ["off", "on"])
@pytest.mark.parametrize("path", [
    "/api/project-chat/messages/550e8400-e29b-41d4-a716-446655440000/acknowledgement",
    "/api/chat/discussions/550e8400-e29b-41d4-a716-446655440000/message-actions/123456789/acknowledgement",
])
def test_message_acknowledgement_and_undo_never_fall_back(path, split):
    for method in ("PUT", "DELETE"):
        assert route(method, path, split) == route(method, path + "/", split) == "cloud_chat"
        assert route(method, path.replace("acknowledgement", "favorite"), split) == "lan"
        assert route(method, path + "/extra", split) == "lan"
    for method in ("POST", "PATCH", "OPTIONS"):
        assert route(method, path, split) == "lan"


@pytest.mark.parametrize("split", ["off", "on"])
@pytest.mark.parametrize("method,path", [
    ("POST", "/api/project-chat/annotation/{id}/refresh"),
    ("POST", "/api/chat/conversations/annotation/{id}/message-stats"),
    ("POST", "/api/chat/conversations/discussion/{id}/message-stats"),
    ("POST", "/api/chat/conversations/annotation/{id}/message-views"),
    ("POST", "/api/chat/conversations/discussion/{id}/message-views"),
    ("PUT", "/api/chat/discussions/{id}/preferences"),
    ("POST", "/api/chat/presence/heartbeat"),
])
def test_chat_batches_and_receipts_use_cloud_without_replay(method, path, split):
    path = path.format(id="550e8400-e29b-41d4-a716-446655440000")
    assert route(method, path, split) == route(method, path + "/", split) == "cloud_chat"
    for other in {"POST", "PUT", "PATCH", "DELETE", "OPTIONS"} - {method}:
        assert route(other, path, split) == "lan"
    for suffix in ("-extra", "/extra"):
        assert route(method, path + suffix, split) == "lan"


def test_chat_and_workbench_exceptions_remain_narrow():
    for path in ("work-items/my-extra", "chat/mentions-extra", "chat/mentions/senders/extra",
                 "chat/conversations/direct/abcd/deadline-context", "notifications-extra",
                 "notifications/unread-count/extra", "chat/topics/extra", "chat/messages/search/extra",
                 "chat/direct/abcd/group", "chat/discussions/abcd/group/extra"):
        assert route("GET", "/api/" + path, "off") == "lan"
    for split in ("off", "on"):
        for path in ("chat/direct/abcd/refresh", "chat/conversations/direct/abcd/message-views",
                     "chat/conversations/translation/abcd/message-stats", "chat/direct/abcd/messages",
                     "project-chat/abcd/messages", "chat/presence", "chat/discussions/abcd/files",
                     "notifications/read-all", "notifications/abcd/read", "project-chat/attachments",
                     "project-chat/annotation/abcd/files", "project-chat/annotation/abcd/read"):
            assert route("POST", "/api/" + path, split) == "lan"
        assert route("PUT", "/api/chat/sessions/annotation/abcd/preferences", split) == "lan"


def test_chat_cloud_proxy_preserves_body_and_never_replays_on_failure():
    block = re.search(r"location \^~ /__xinshi_cloud_chat/ \{(.*?)\n        \}", TEXT, re.S).group(1)
    for directive in ("internal;", "rewrite ^/__xinshi_cloud_chat/(.*)$ /api/$1 break;",
                      "proxy_pass https://xinshi_cloud_api;", "proxy_ssl_verify on;",
                      "proxy_ssl_name www.oa.xinshify.com.cn;", "proxy_next_upstream off;",
                      "add_header X-Xinshi-Api-Route cloud always;"):
        assert directive in block
    assert not re.search(r"error_page|proxy_method|proxy_pass_request_body\s+off|lan_read_fallback", block)


@pytest.mark.parametrize("path", [
    "/api/translation-customer-finance/page",
    "/api/translation-customer-finance/row-filter-options",
    "/api/translation-customer-finance/statement-customer-groups",
    "/api/translation-customer-finance/project/550e8400-e29b-41d4-a716-446655440000",
    "/api/translation-customer-finance/project/550e8400-e29b-41d4-a716-446655440000/payment-summary",
    "/api/translation-statements/preview",
    "/api/translation-statement-workspaces/550e8400-e29b-41d4-a716-446655440000",
    "/api/translation-statement-workspaces/period-options/2026-12",
])
def test_finance_database_reads_use_cloud_with_general_split_off(path):
    expected='cloud_statement' if path.startswith(('/api/translation-statements/','/api/translation-statement-workspaces/')) else 'cloud'
    assert route("GET", path, split="off") == expected
    assert route("GET", path + "/", split="off") == expected
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        expected_write = "cloud_statement" if (path.startswith("/api/translation-statement-workspaces/") or
            (method == 'PUT' and path.endswith('550e8400-e29b-41d4-a716-446655440000'))) else "lan"
        assert route(method, path, split="off") == expected_write


@pytest.mark.parametrize('split',['on','off'])
@pytest.mark.parametrize('path',[
    '/api/translation-statements/preview',
    '/api/translation-statements/excel',
    '/api/translation-statement-workspaces/c1',
    '/api/translation-statement-workspaces/c1/pdf',
    '/api/translation-statement-workspaces/c1/excel',
    '/api/translation-statement-workspaces/c1/history',
    '/api/translation-statement-workspaces/c1/historical-versions/v1',
    '/api/translation-statement-workspaces/c1/generation-versions/v1',
    '/api/interpretation-customer-finance/statement-workspace/project/550e8400-e29b-41d4-a716-446655440000',
    '/api/interpretation-customer-finance/statement-workspace/project/550e8400-e29b-41d4-a716-446655440000/preview',
    '/api/interpretation-customer-finance/statement-workspace/project/550e8400-e29b-41d4-a716-446655440000/export/b1',
])
def test_statement_preview_history_and_exports_share_formal_backend(path,split):
    assert route('GET',path,split)==route('GET',path+'/',split)=='cloud_statement'


@pytest.mark.parametrize('split',['on','off'])
@pytest.mark.parametrize('method,path',[
    ('POST', '/api/translation-statement-workspaces/import'),
    ('POST', '/api/translation-statement-workspaces/550e8400-e29b-41d4-a716-446655440000/actions'),
    ('PUT', '/api/translation-statement-workspaces/550e8400-e29b-41d4-a716-446655440000/special-invoice/b1'),
    ('POST', '/api/translation-customer-finance/statement-preview'),
    ('GET', '/api/clients/550e8400-e29b-41d4-a716-446655440000/statement-preference'),
    ('GET', '/api/clients/550e8400-e29b-41d4-a716-446655440000/statement-preference/history'),
    ('PUT', '/api/clients/550e8400-e29b-41d4-a716-446655440000/statement-preference'),
    ('GET', '/api/translation-customer-finance/sub-clients/550e8400-e29b-41d4-a716-446655440000/preferences'),
    ('PUT', '/api/translation-customer-finance/sub-clients/550e8400-e29b-41d4-a716-446655440000/preferences'),
    ('POST', '/api/interpretation-customer-finance/statement-workspace/project/550e8400-e29b-41d4-a716-446655440000'),
])
def test_statement_writes_and_subject_preferences_use_formal_backend(method, path, split):
    assert route(method, path, split) == 'cloud_statement'
    assert route(method, path + '/', split) == 'cloud_statement'


def test_statement_routing_does_not_capture_unrelated_paths():
    for path in ['/api/translation-statement-workspaces-extra/c1/pdf',
                 '/api/interpretation-customer-finance/statement-workspace/project/550e8400-e29b-41d4-a716-446655440000/files/a1',
                 '/api/interpretation-customer-finance/statement-workspace/project/550e8400-e29b-41d4-a716-446655440000/preview-extra']:
        assert route('GET',path,'off')=='lan'


@pytest.mark.parametrize("split", ["on", "off"])
def test_office_preview_uses_cloud_without_affecting_edit_sessions(split):
    base = "/api/file-preview/office/"
    for suffix in ("", "/"):
        assert route("POST", base + "sessions" + suffix, split) == "cloud_statement"
        assert route("GET", base + "content/" + "a" * 32 + suffix, split) == "cloud_statement"
    assert route("POST", base + "sessions/other", split) == "lan"
    assert route("POST", "/api/projects/annotation/550e8400-e29b-41d4-a716-446655440000/office/sessions", split) == "lan"
    assert route("POST", "/api/file-preview/document", split) == "lan"


def test_statement_gateway_failure_does_not_fall_back_to_unstamped_local_service():
    block=re.search(r'location \^~ /__xinshi_cloud_statement/ \{(.*?)\n        \}',TEXT,re.S).group(1)
    assert 'client_max_body_size 52m;' in block
    assert 'proxy_pass https://xinshi_cloud_api;' in block
    assert 'proxy_ssl_verify on;' in block
    assert 'proxy_read_timeout 300s;' in block
    assert 'proxy_next_upstream off;' in block
    assert 'error_page' not in block and 'lan_read_fallback' not in block


def test_development_notice_attachments_use_cloud_without_lan_fallback():
    rule = re.search(r"location ~ (\^/api/project-notices/development/\S+) \{(.*?)\n        \}", TEXT, re.S)
    pattern, body = rule.groups()
    base = "/api/project-notices/development/sections/s1"
    for path in ("/attachments", "/attachments/a1", "/attachments/a1/"):
        assert re.search(pattern, base + path)
    for path in (base, base + "/content", base + "/attachments-extra",
                 "/api/project-notices/translation/sections/s1/attachments/a1"):
        assert not re.search(pattern, path)
    assert "proxy_pass https://xinshi_cloud_api;" in body
    assert "proxy_ssl_verify on;" in body
    assert "proxy_next_upstream off;" in body
    assert "error_page" not in body


def test_thoughts_ai_submit_poll_and_cancel_use_same_backend():
    for split in ['on', 'off']:
        assert route('POST', '/api/thoughts-ai/jobs', split) == 'lan'
        assert route('GET', '/api/thoughts-ai/latest', split) == 'lan'
        assert route('POST', '/api/thoughts-ai/jobs/j1/cancel', split) == 'lan'


def test_cloud_upstream_requires_certificate_verification():
    cloud = re.search(r"location \^~ /__xinshi_cloud/ \{(.*?)\n        \}", TEXT, re.S).group(1)
    assert "internal;" in cloud
    assert "proxy_ssl_verify on;" in cloud
    assert "proxy_ssl_name www.oa.xinshify.com.cn;" in cloud
    assert "proxy_intercept_errors on" not in cloud


def test_websocket_and_internal_targets_stay_local():
    ws = re.search(r"location \^~ /api/notifications/ws \{(.*?)\}", TEXT, re.S).group(1)
    assert "proxy_pass http://127.0.0.1:8000/notifications/ws" in ws
    lan = re.search(r"location \^~ /__xinshi_lan/ \{(.*?)\n        \}", TEXT, re.S).group(1)
    assert "internal;" in lan and "proxy_pass http://127.0.0.1:8000;" in lan
    dispatcher = re.search(r"location /api/ \{(.*?)\}", TEXT, re.S).group(1)
    # 运行 map 的正则会覆盖 Nginx 的数字捕获，须在 rewrite 之前求值。
    assert re.search(
        r"set \$xinshi_selected_api_target \$xinshi_api_target;"
        r"\s*rewrite \^/api/\(\.\*\)\$ /__xinshi_\$xinshi_selected_api_target/\$1 last;",
        dispatcher,
    )


@pytest.mark.parametrize("split", ["on", "off"])
@pytest.mark.parametrize("path", [
    "/api/incoming-assignments",
    "/api/incoming-assignments/abc/def/1/comparison",
    "/api/attendance/mine",
    "/api/attendance/today",
    "/api/projects/translation/550e8400-e29b-41d4-a716-446655440000",
    "/api/business-finance/annotation/ledger",
    "/api/business-finance/interpretation/ledger",
    "/api/business-finance/recruitment/ledger",
    "/api/business-finance/annotation/page",
    "/api/business-finance/annotation/project/550e8400-e29b-41d4-a716-446655440000",
    "/api/business-finance/annotation/project/550e8400-e29b-41d4-a716-446655440000/invoice",
    "/api/business-finance/annotation/project/550e8400-e29b-41d4-a716-446655440000/history",
    "/api/invoice-parties/settlement-units/annotation",
    "/api/invoice-parties/settlement-units/translation",
    "/api/invoice-parties/settlement-units/interpretation",
    "/api/invoice-parties/settlement-units/recruitment",
    "/api/invoice-parties/subjects",
    "/api/invoice-parties/clients/550e8400-e29b-41d4-a716-446655440000/buyers",
    "/api/invoice-parties/orders/550e8400-e29b-41d4-a716-446655440000/subject",
])
def test_business_finance_and_invoice_party_reads_go_to_cloud(path, split):
    assert route("GET", path, split) == route("GET", path + "/", split) == "cloud"


@pytest.mark.parametrize("split", ["on", "off"])
@pytest.mark.parametrize("method,path", [
    ("POST", "/api/incoming-assignments/dispatch"),
    ("POST", "/api/attendance/check-in"),
    ("PUT", "/api/projects/translation/550e8400-e29b-41d4-a716-446655440000"),
])
def test_business_finance_and_invoice_party_writes_stay_on_lan(method, path, split):
    assert route(method, path, split) == "lan"


@pytest.mark.parametrize('split', ['on', 'off'])
def test_database_only_writes_are_explicit_and_never_replayed(split):
    uid = '550e8400-e29b-41d4-a716-446655440000'
    for method, uri in [('POST', '/api/projects/translation/'), ('PUT', '/api/projects/translation/'+uid)]:
        assert route(method, uri, split) == route(method, uri, split, '0') == 'lan'
        assert route(method, uri, split, '1') == 'cloud_statement'
    for path in ('project-files/source-path/inspect', 'sub-orders/source-files',
                 'projects/translation/import-folders', 'project-mails/'):
        assert route('POST', '/api/'+path, split, '1') == 'lan'
    base = f'invoice-workflow/requests/{uid}/projects/{uid}/'
    for method, path in [('GET','work-items/my'), ('POST','invoice-workflow/requests/batch'),
                         ('GET',f'editor-screenshots/{uid}'), ('POST','editor-drafts/batch'),
                         ('POST',f'translation-customer-finance/project/{uid}/sync-orders/preview'),
                         ('POST',f'notifications/{uid}/read'),
                         ('POST','invoice-workflow/requests/preview'), ('GET',base+'invoice'),
                         ('PUT',base+'invoice'), ('POST',base+'deliver'),
                         ('PUT',f'invoice-parties/settlement-units/annotation/{uid}'),
                         ('PUT',f'business-finance/annotation/project/{uid}'),
                         ('PATCH',f'translation-customer-finance/project/{uid}/table')]:
        assert route(method,'/api/'+path,split) == 'cloud_statement'
