"""工作报告休息时间及声明；时长独立于工作任务耗时。"""
DECLARATION_VERSION = 2
DECLARATION_TEXT = '本人确认，已如实统计并填写当日休息时间，填报时长与实际休息时长的误差不超过 10 分钟。休息期间，本人未从事违反公司规定或员工手册的行为，包括但不限于使用电脑或手机玩游戏、观看视频、阅读各类小说或进行其他不当娱乐活动。如有违反，愿意放弃公司的一切福利、奖金（含年终奖）等。本人知悉，上述行为属于严重违反公司规定的行为。'


def declaration_data(report):
    from chat_time import api_time
    row=report.idle_declaration if report else None
    return dict(idle_minutes=row.idle_minutes if row else None,idle_declaration_confirmed=bool(row and row.confirmed),idle_declaration_text=row.declaration_text if row else None,idle_confirmed_at=api_time(row.confirmed_at) if row else None)


def save_declaration(report,payload):
    if payload.idle_minutes is None:return
    if payload.idle_declaration_confirmed is not True:raise ValueError('请勾选确认休息时间声明')
    from task_models import DailyReportIdleDeclaration
    from chat_time import now
    if report.idle_declaration is None:report.idle_declaration=DailyReportIdleDeclaration(report_id=report.id)
    row=report.idle_declaration
    # 原样保存时保留原确认时刻；修订时记录新时刻，旧内容由报告修订快照保留。
    if row.idle_minutes!=payload.idle_minutes or row.declaration_version!=DECLARATION_VERSION:
        row.confirmed_at=now()
    row.idle_minutes=payload.idle_minutes;row.confirmed=True;row.declaration_text=DECLARATION_TEXT;row.declaration_version=DECLARATION_VERSION
