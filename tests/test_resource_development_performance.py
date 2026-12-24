"""只使用内存 SQLite，比较分页查询次数和逐条读取的业务结果。"""
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import event

from test_chat_participant_access import environment
from test_resource_development_daily_access import daily


def test_page_query_count_and_visibility(daily):
    from resource_development_models import (
        DevelopmentRecord, DevelopmentFollowUp, DevelopmentResourceContact,
        DevelopmentWork, DevelopmentScreenshot, DevelopmentAction,
        DevelopmentCustomValue, DevelopmentOption,
    )
    db, users, platform, values, service, client, app = daily
    field = DevelopmentOption(id=uuid4(), kind="custom_field", name="补充说明")
    db.add(field)
    rows = []
    for i in range(50):
        owner = users[2] if i % 2 == 0 else users[0]
        day = values["work_date"] - timedelta(days=i)
        row = DevelopmentRecord(id=uuid4(), work_date=day, owner_id=owner.id, platform_id=platform.id,
                                greeting_no=f"T{i}", full_name=f"测试{i}", created_by=owner.id, updated_by=owner.id)
        rows.append(row)
        work = DevelopmentWork(id=uuid4(), work_date=day, owner_id=owner.id, updated_by=owner.id, explanation="私密")
        db.add_all([row, work, DevelopmentScreenshot(work_id=work.id, name="截图", content_type="image/png",
                                                    content=b"x", created_by=owner.id),
                    DevelopmentResourceContact(record_id=row.id, whatsapp="123"),
                    DevelopmentCustomValue(record_id=row.id, field_id=field.id, value="内容"),
                    DevelopmentAction(record_id=row.id, channel="wechat", status="未处理", action_date=day,
                                      operator_id=owner.id, created_by=owner.id, updated_by=owner.id)])
        for n in range(2):
            db.add(DevelopmentFollowUp(record_id=row.id, operator_id=owner.id, content=str(n),
                                       created_at=datetime.combine(day, datetime.min.time()) + timedelta(seconds=n)))
    db.commit()
    statements = []

    def count(conn, cursor, statement, *args):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(db.get_bind(), "before_cursor_execute", count)
    try:
        for endpoint in ("records", "days"):
            totals = []
            for size in (1, 50):
                statements.clear()
                response = client.get(f"/resource-development/{endpoint}", params={"limit": size})
                assert response.status_code == 200, response.text
                items = response.json()["items"]
                assert len(items) == size and response.json()["total"] == 50
                totals.append(len(statements))
            print(endpoint, totals)
            assert totals[1] <= totals[0] + 1 and totals[1] < 20
            if endpoint == "records":
                statements.clear()
                expected = [service.serialize_record(db, users[2], row, delegate=False, admin=False) for row in rows]
                print("individual", len(statements))
                assert items == expected
                assert items[0]["latest_follow_up"] == "1" and items[0]["follow_up_count"] == 2
                assert items[1]["latest_follow_up"] == "受限内容" and items[1]["whatsapp"] == "******"
            else:
                assert items[0]["people"][0]["screenshots"][0]["name"] == "截图"
                assert not items[1]["people"][0]["screenshots"]
                assert items[1]["people"][0]["explanation"] == "受限内容"
    finally:
        event.remove(db.get_bind(), "before_cursor_execute", count)


def test_new_record_skips_empty_history_queries(daily):
    from resource_development_schemas import RecordWrite

    db, users, _, values, service, _, _ = daily
    statements = []

    def capture(conn, cursor, statement, *args):
        statements.append(statement.lower())

    event.listen(db.get_bind(), "before_cursor_execute", capture)
    try:
        service.save_record(db, users[0], RecordWrite(**values, whatsapp="123", custom_accounts=[]))
    finally:
        event.remove(db.get_bind(), "before_cursor_execute", capture)
    assert not any("delete from resource_development_language" in sql for sql in statements)
    assert not any("from resource_development_follow_up" in sql for sql in statements)
    assert not any("from resource_development_action" in sql for sql in statements)
    assert sum("from resource_development_resource_contact" in sql for sql in statements) == 1
