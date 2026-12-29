"""构建后运行。浏览器只读取本地 dist，拦截全部请求，不连接业务服务。"""
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


DIST = Path(__file__).resolve().parents[2] / "dist"


def check(page):
    languages = ["zh", "en"]
    project = {
        "id": "example", "orderNo": "IP-example", "projectName": "测试项目",
        "projectTypes": ["simultaneous"], "projectStatus": "candidates_added",
        "clientManagerId": "", "clientFullName": "测试公司", "clientShortName": "测试", "filePath": "示例",
        "interpretationDomain": "展会", "taskDescription": "口译", "socialPostRequest": "已填写",
        "locations": ["香港"], "languageDirections": [{"languageIds": languages, "requiredCount": 1}],
        "timeRanges": [{"scheduledStart": "2026-12-25T10:00:00+08:00",
                        "scheduledEnd": "2026-12-25T11:00:00+08:00"}],
        "interpreterAssignments": [
            {"translatorId": key, "translatorName": key, "languageIds": languages}
            for key in ("one", "two")
        ],
    }
    # 正式记录只有两人。草稿沿用旧状态，操作记录只涉及译员。
    draft = {
        **project, "projectStatus": "initial_follow_up",
        "interpreterAssignments": [
            {"translatorId": key, "translatorLabel": key, "languageIds": languages, "rates": []}
            for key in ("one", "two", "four", "five", "six")
        ],
    }
    fixtures = {
        "/editor-drafts": {
            "namespace": "form:interpretation-project", "key": "edit:example", "revision": 2,
            "payload": {"ownerId": "test", "form": draft,
                        "unsaved": {"paths": ["interpreterAssignments.4.translatorId"]}},
        },
        "/auth/session": {"user_id": "test", "username": "test", "roles": ["admin"],
                          "permissions": ["projects:read", "projects:write"]},
        "/meetings/summary": {"upcoming": [], "pending": 0, "server_now": "2026-12-25T10:00:00+08:00"},
        "/projects/interpretation/example": project,
        "/projects/interpretation/page": {"items": [project], "total": 1},
        "/projects/interpretation/languages": [{"id": key, "label": key} for key in languages],
        "/projects/interpretation/name-preview": {"projectName": "重新生成的名称"},
        "/talent-options/identity": [{"id": "last", "fullName": "新增译员"}],
    }
    previews, saves, errors = [], [], []

    def respond(route):
        request = route.request
        path = urlsplit(request.url).path
        if path.startswith("/api/"):
            key = path[4:]
            if key == "/projects/interpretation/name-preview":
                previews.append(request.post_data_json)
            if key == "/projects/interpretation/example" and request.method == "PUT":
                saves.append(request.post_data_json)
            route.fulfill(json=fixtures.get(key, []))
        else:
            route.fulfill(path=DIST / (path[1:] if path.startswith("/assets/") else "index.html"))

    page.route("**/*", respond)
    page.route_web_socket("**/*", lambda ws: None)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.add_init_script("Object.assign(localStorage,{token:'mock',user_id:'test'})")
    page.goto("http://localhost:3000/interpretation-details")
    page.locator(".interpretation-table").get_by_text("编辑", exact=True).first.click()
    dialog = page.locator(".interpretation-editor-dialog")
    expect(dialog.locator("#pane-interpreters .repeat-card")).to_have_count(5)
    expect(dialog.get_by_text("状态变更原因", exact=True)).to_have_count(0)
    dialog.get_by_text("重新生成", exact=True).first.click()
    dialog.get_by_role("tab", name="译员要求与安排").click()
    dialog.locator(".interpreter-add-button").click()
    row = dialog.locator("#pane-interpreters .repeat-card").last
    row.locator(".el-select").first.click()
    page.locator(".interpreter-talent-option:visible").first.click()
    row.get_by_placeholder("填写该译员的安排备注（选填）").fill("保留人选")
    row.locator(".add-combination-rate").first.click()
    # 覆盖两个 400ms 防抖周期，输入译员信息不得循环触发项目名称预览。
    page.wait_for_timeout(1000)
    assert len(previews) == 1, len(previews)
    save = dialog.locator(".el-dialog__footer .el-button--primary").first
    save.click()
    contact = dialog.get_by_placeholder("选择已有联系人，或填写新姓名")
    expect(contact).to_be_focused()
    expect(contact).to_be_in_viewport()
    assert not saves
    contact.fill("测试联系人")
    contact.press("Tab")
    with page.expect_request(lambda req: req.method == "PUT" and req.url.endswith("/interpretation/example")):
        save.click()
    expect(dialog).to_be_hidden()
    assert len(saves) == 1
    assignments = saves[0]["interpreter_assignments"]
    assert saves[0]["project_status"] == "candidates_added"
    assert not saves[0].get("status_change_reason")
    assert [item["translator_id"] for item in assignments] == ["one", "two", "four", "five", "six", "last"]
    assert assignments[-1]["assignment_note"] == "保留人选"
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, executable_path=os.getenv("IP_TEST_BROWSER"))
        check(browser.new_page(service_workers="block"))
        browser.close()
