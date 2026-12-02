"""从已有提交时刻和一次修订快照读取提交次数；不新增结构或补造历史时间。"""
from chat_time import api_time
from fastapi.encoders import jsonable_encoder


def submission_status(db, report):
    if report.status != 'finalized':
        return {'submission_count': 0, 'submission_times': []}
    from work_report_collaboration import ReportRevision, table_ready
    revision = db.query(ReportRevision).filter_by(report_id=report.id).first() if db is not None and table_ready(db, ReportRevision) else None
    if revision:
        first = (revision.before_data or {}).get('finalized_at')
        second = (revision.after_data or {}).get('finalized_at') or jsonable_encoder(api_time(report.finalized_at))
        return {'submission_count': 2, 'submission_times': [first, second]}
    return {'submission_count': 1, 'submission_times': [jsonable_encoder(api_time(report.finalized_at))]}
