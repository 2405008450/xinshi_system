"""在数据库中检索整份报告；每个词可命中不同字段或不同任务行。"""
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.dialects.postgresql import JSONB, JSONPATH
from search_matching import keyword_any, keyword_contains, search_terms


def json_value_contains(db, column, term):
    if db.bind.dialect.name == 'sqlite':
        leaves = func.json_tree(column).table_valued('atom', joins_implicitly=True)
        return select(1).select_from(leaves).where(
            keyword_contains(cast(leaves.c.atom, String), term)
        ).correlate(column.class_).exists()
    # 只匹配 JSON 值，避免内部字段键名产生意外命中。
    leaves = func.jsonb_path_query(
        column, cast('$.** ? (@.type() != "object" && @.type() != "array")', JSONPATH)
    ).table_valued('value', joins_implicitly=True).render_derived()
    # #>> 解码为真实文本，让引号、换行和反斜杠仍按字面匹配。
    value = cast(leaves.c.value, JSONB).op('#>>')('{}')
    return select(1).select_from(leaves).where(
        keyword_contains(cast(value, String), term)
    ).correlate(column.class_).exists()


def filter_report_content(db, query, keyword):
    from models import AppUser
    from task_models import DailyReport, DailyReportItem, DailyReportIdleDeclaration
    from work_report_unfinished import DailyReportUnfinished, ready
    from work_report_dinner import DailyReportDinner, ready as dinner_ready

    terms = search_terms(keyword)
    if not terms:
        return query
    unfinished_ready = ready(db)
    has_dinner = dinner_ready(db)
    for term in terms:
        conditions = [
            keyword_any([DailyReport.supplemental_note,
                         cast(DailyReport.report_date, String),
                         cast(DailyReport.finalized_at, String),
                         cast(DailyReport.updated_at, String)], term),
            DailyReport.user.has(keyword_any([
                AppUser.full_name, AppUser.username, AppUser.department], term)),
            DailyReport.items.any(or_(
                keyword_any([DailyReportItem.task_type, DailyReportItem.task_name,
                             DailyReportItem.progress_content, DailyReportItem.result_content,
                             cast(DailyReportItem.duration_minutes, String)], term),
                json_value_contains(db, DailyReportItem.display_metadata, term))),
            DailyReport.idle_declaration.has(keyword_any([
                DailyReportIdleDeclaration.declaration_text,
                cast(DailyReportIdleDeclaration.idle_minutes, String)], term)),
        ]
        if unfinished_ready:
            conditions.append(select(1).where(
                DailyReportUnfinished.report_id == DailyReport.id,
                json_value_contains(db, DailyReportUnfinished.tasks, term)
            ).correlate(DailyReport).exists())
        if has_dinner:
            conditions.append(select(1).where(DailyReportDinner.report_id==DailyReport.id,
                keyword_any([DailyReportDinner.start,DailyReportDinner.end,cast(DailyReportDinner.minutes,String)],term)
            ).correlate(DailyReport).exists())
        query = query.filter(or_(*conditions))
    return query
