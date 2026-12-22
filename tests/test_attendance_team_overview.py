"""团队概览部门字段与周末夜班排序；只使用隔离内存数据库。"""
from datetime import datetime
from test_chat_participant_access import environment
from test_monthly_shift import setup
from chat_time import BUSINESS_TIMEZONE
import attendance_team_overview as overview


def test_departments_and_weekend_nights_last(environment,monkeypatch):
    db,users=environment;setup(db,users)
    users[1].department='IT部';db.commit()
    monkeypatch.setattr(overview,'now',lambda:datetime(2026,12,1,12,tzinfo=BUSINESS_TIMEZONE))
    def shifts(db,people,day):
        return {str(person.id):dict(label='周末夜间值班' if person==users[1] and day.weekday()>=5 else '早班',periods=['09:00–18:30'],department='customer',weekend_duty=day.weekday()>=5,night_duty=person==users[1] and day.weekday()>=5) for person in people}
    monkeypatch.setattr(overview.service,'shifts_for',shifts)
    result=overview.overview(db,users[0])
    assert len(result['weekly'])==15 and len(result['weekend'])==6
    assert {row['department'] for row in result['weekly']}=={'行政与财务部','IT部','项目部'}
    assert [row['department'] for row in result['weekly']]==sorted(row['department'] for row in result['weekly'])
    assert [row['night_duty'] for row in result['weekend']]==[False]*4+[True]*2
    assert all(row['department']=='IT部' for row in result['weekend'][-2:])
