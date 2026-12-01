"""与考勤报表同范围、同口径的 Excel 汇总和明细。"""
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.utils import get_column_letter
from chat_time import now,api_time
from attendance_service import attendance_report

def safe(value):
    if value is None:return ''
    if isinstance(value,str) and value.startswith(('=','+','-','@')):return "'"+value
    return value

def time_text(value):return api_time(value).strftime('%Y-%m-%d %H:%M:%S') if value else ''

def workbook(db,user,anchor,period,admin=False,keyword='',department='',*,date_start=None,date_end=None,user_ids=None):
    report=attendance_report(db,user,anchor,period,admin=admin,keyword=keyword,department=department,page=1,limit=2147483647,date_start=date_start,date_end=date_end,user_ids=user_ids)
    book=Workbook();summary=book.active;summary.title='考勤汇总';detail=book.create_sheet('打卡明细')
    summary.append(['姓名','部门','统计开始','统计结束','迟到次数','迟到分钟','加班原额（分钟）','加班净额（分钟）','请假分钟','早餐扣减分钟','晚餐扣减分钟','无效时间分钟','违纪次数'])
    for person in report['people']:
        summary.append([safe(person.get('name')),safe(person.get('department')),str(report['start']),str(report['end']),*[person.get(key,0) for key in ('late_count','late_minutes','raw_overtime_minutes','overtime_net_minutes','leave_minutes','breakfast_deduction_minutes','dinner_deduction_minutes','invalid_deduction_minutes','violation_count')]])
    detail.append(['日期','姓名','部门','班次','组次','上班时间（UTC+8）','下班时间（UTC+8）','有效工时分钟','迟到分钟','加班原额分钟','加班净额分钟','扣除午休分钟','早餐扣减分钟','晚餐扣减分钟','无效时间分钟','本日请假分钟','临时调班原因','计算／扣减说明'])
    for day in report['records']:
        for index,item in enumerate(day.get('sessions') or [day]):
            shift=item.get('shift') or {}
            detail.append([day['day'],safe(day.get('name')),safe(day.get('department')),safe(shift.get('label')),item.get('segment',0)+1,time_text(item.get('check_in')),time_text(item.get('check_out')),item.get('effective_work_minutes',item.get('work_minutes','')),*[item.get(key,0) for key in ('late_minutes','raw_overtime_minutes','overtime_minutes','lunch_deducted_minutes','breakfast_deduction_minutes','dinner_deduction_minutes','invalid_deduction_minutes')],day.get('leave_minutes',0) if index==0 else 0,safe(shift.get('temporary_shift_reason','')),safe('；'.join(f"{entry['reason']}：{entry['minutes']}分钟" for entry in item.get('deduction_details',[])))])
    for sheet in (summary,detail):
        sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
        for cell in sheet[1]:cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='334155')
        for row in sheet.iter_rows(min_row=2):
            for cell in row:cell.alignment=Alignment(vertical='top',wrap_text=True)
        for index in range(1,sheet.max_column+1):sheet.column_dimensions[get_column_letter(index)].width=22 if index<17 else 45
    book.properties.description=f"生成于 {now().isoformat()}；考勤管理按日期、部门及人员筛选导出全部匹配记录；分钟为数值；明细每组一行，本日请假只在首组列示。"
    stream=BytesIO();book.save(stream);return stream.getvalue()
