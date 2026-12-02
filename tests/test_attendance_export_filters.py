"""考勤管理全体及日期/部门/人员导出；只使用隔离 SQLite。"""
from datetime import date
from io import BytesIO
import pytest
from fastapi import HTTPException
from openpyxl import load_workbook
from tests.test_chat_participant_access import environment
from tests.test_fixed_shift_types import configure
from tests.test_attendance_clock import punch, out
from attendance_export import workbook
from routers.attendance import export_attendance, export_directory


def test_export_all_and_exact_date_department_person_intersection(environment,monkeypatch):
    db,users=environment
    configure(db,users,'flexible',monkeypatch)
    admin,person,other=users
    for day in ('2026-10-26','2026-10-27'):
        record=punch(db,person,monkeypatch,day+'T09:00')
        out(db,person,record,monkeypatch,day+'T19:00',early_work_confirmed=False)
    directory=export_directory(db=db,user=admin)
    group=next(item for item in directory['people'] if item['id']==str(person.id))['departments'][0]['id']
    all_book=load_workbook(BytesIO(workbook(db,admin,date(2026,10,1),'month',True,date_start=date(2026,10,26),date_end=date(2026,10,27))))
    assert all_book['考勤汇总'].max_row==len(directory['people'])+1
    book=load_workbook(BytesIO(workbook(db,admin,date(2026,10,26),'month',True,department=str(group),date_start=date(2026,10,27),date_end=date(2026,10,27),user_ids=[person.id])))
    assert book['考勤汇总'].max_row==2
    assert book['打卡明细'].max_row==2
    assert str(book['打卡明细'].cell(2,1).value)=='2026-10-27'
    assert book['考勤汇总'].cell(2,1).value==person.full_name
    assert book['考勤汇总'].cell(2,3).value=='2026-10-27'
    assert book['打卡明细'].freeze_panes=='A2'
    empty=load_workbook(BytesIO(workbook(db,admin,date(2026,10,1),'month',True,department='missing',user_ids=[person.id])))
    assert empty['考勤汇总'].max_row==empty['打卡明细'].max_row==1
    for start,end in ((date(2026,10,28),date(2026,10,27)),(date(2026,10,26),None)):
        with pytest.raises(HTTPException) as caught:
            workbook(db,admin,date(2026,10,1),'month',True,date_start=start,date_end=end)
        assert caught.value.status_code==422


def test_export_endpoint_requires_hr_even_if_company_false(environment,monkeypatch):
    db,users=environment;configure(db,users,'flexible',monkeypatch)
    for call in (lambda:export_attendance(anchor=date(2026,10,1),company=False,user_ids=None,db=db,user=users[1]),lambda:export_directory(db=db,user=users[1])):
        with pytest.raises(HTTPException) as caught:call()
        assert caught.value.status_code==403
