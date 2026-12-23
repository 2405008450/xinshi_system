"""在本机前端验证财务列表换行不打断工作量统计，所有业务接口均由浏览器模拟。"""
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

BASE = "http://localhost:3000"


def run():
    current = "QA001"
    finished = False
    saves, cancellations, errors = [], [], []

    def api(route):
        request = route.request
        path = urlparse(request.url).path
        data = []
        if path == "/api/auth/session":
            data = dict(user_id="finance-qa", roles=["admin"], permissions=["*"])
        elif path == "/api/meetings/summary":
            data = dict(upcoming=[], pending=0)
        elif path == "/api/translation-customer-finance/page":
            row = dict(id=current, root_id=current, order_no=current, children=[],
                       word_count_matrix={"company": {"words": 201}})
            data = dict(items=[row], total=1)
        elif path.startswith("/api/word-count-matrices/"):
            if request.method == "PATCH":
                saves.append((path, request.post_data_json["changes"]))
            data = dict(source_path=r"\\fixture\share\qa.docx", company={"words": 322 if saves else 201})
        elif path.startswith("/api/editor-drafts"):
            data = dict(payload=None, revision=0)
        elif path == "/api/document-word-count/discover":
            data = dict(files=[dict(relative_path="qa.docx")])
        elif path == "/api/document-word-count/paths":
            data = dict(job_id="qa")
        elif path.endswith("/jobs/qa/cancel"):
            cancellations.append(path)
        elif path.endswith("/jobs/qa"):
            data = dict(status="processing", files=[])
            if finished:
                data = dict(status="completed", files=[dict(name="qa.docx", status="counted", words=322)])
        route.fulfill(json=data)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1540, "height": 970})
        page.route(BASE + "/api/**", api)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.add_init_script("localStorage.setItem('token','isolated-browser-fixture')")
        page.goto(BASE + "/finance-management/translation", wait_until="domcontentloaded")
        popup = page.locator(".word-count-matrix-popper")
        page.get_by_role("button", name="QA001 工作量统计").click()
        popup.get_by_text("选择文件／UNC").click()
        with page.expect_response("**/document-word-count/jobs/qa"):
            popup.get_by_role("button", name="开始统计").click()

        current = "QA002"
        page.evaluate("window.dispatchEvent(new CustomEvent('translation-finance-changed', {detail:{projectId:'QA001'}}))")
        next_order = page.get_by_role("button", name="QA002 工作量统计")
        expect(next_order).to_be_visible()
        expect(popup).to_be_visible()
        finished = True
        popup.get_by_text("确认覆盖我司工作量", exact=True).click()
        popup.get_by_text("保存", exact=True).click()
        expect(popup).to_be_hidden()
        assert not cancellations and len(saves) == 1
        path, changes = saves[0]
        assert path == "/api/word-count-matrices/project/QA001"
        assert any(c["metric_type"] == "words" and c["value"] == 322 for c in changes)

        with page.expect_response("**/word-count-matrices/project/QA002"):
            next_order.click()
        header = popup.locator(".app-window-popover__header")
        header.hover()
        initial = popup.bounding_box()
        page.mouse.down()
        page.mouse.move(1539, 0, steps=8)
        page.mouse.up()
        moved = popup.bounding_box()
        assert moved["x"] + moved["width"] <= 1540 and moved["y"] >= 0
        assert abs(moved["x"] - initial["x"]) > 10
        popup.get_by_role("button", name="关闭窗口").click()
        expect(popup).to_be_hidden()
        next_order.click()
        header.hover()
        assert abs(popup.bounding_box()["x"] - initial["x"]) < 3
        popup.get_by_text("关闭", exact=True).click()
        expect(popup).to_be_hidden()
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    run()
