import re

from fastapi.routing import APIRoute

from deploy.nginx_upload_limits import CONFIGS, RULES, update


def test_both_cloud_proxies_use_current_rules():
    for layer, path in CONFIGS.items():
        text = path.read_text(encoding="utf-8")
        assert update(text, layer) == text


def test_all_upload_routes_have_one_limit_and_correct_upstream():
    from main import app

    paths = {route.path for route in app.routes if isinstance(route, APIRoute)
             and route.body_field and getattr(route.body_field.field_info, "media_type", None) == "multipart/form-data"}
    paths.update({
        "/finance/collection-account", "/finance/collection-accounts/companies/{subject_key}",
        "/finance/collection-accounts/personal/{option_id}", "/company-logo-settings",
        "/customer-statement-settings",
    })
    assert "/talents/{person_id}/attachments" in paths
    for path in paths:
        matches = [(size, role) for size, role, patterns in RULES
                   for pattern in patterns if re.fullmatch(pattern, path[1:])]
        assert len(matches) == 1, (path, matches)
        assert (matches[0][1] == "chat") == path.startswith(("/chat/", "/project-chat/")), path


def test_upload_exceptions_do_not_expand_other_requests():
    for path in ["health/db", "talents", "talents/id", "talents/id/attachments/id",
                 "translation-projects/id/ai-sync", "chat/sessions", "finance/collection-accounts"]:
        assert not any(re.fullmatch(pattern, path) for _, _, patterns in RULES for pattern in patterns)
