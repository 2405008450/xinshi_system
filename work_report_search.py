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
    from work_report_time_leave import DailyReportTimeLeave,ready as time_leave_ready

    terms = search_terms(keyword)
    if not terms:
        return query
    unfinished_ready = ready(db)
    has_dinner = dinner_ready(db)
    has_time_leave=time_leave_ready(db)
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
        if has_time_leave:
            conditions.append(select(1).where(DailyReportTimeLeave.report_id==DailyReport.id,keyword_any([DailyReportTimeLeave.reason,cast(DailyReportTimeLeave.start_at,String),cast(DailyReportTimeLeave.end_at,String),cast(DailyReportTimeLeave.minutes,String)],term)).correlate(DailyReport).exists())
        query = query.filter(or_(*conditions))
    return query


def report_search_matches(db, reports, keyword):
    """Only summarize the already authorized, paginated reports; never search another scope."""
    terms = [term.casefold() for term in search_terms(keyword)]
    if not terms or not reports:
        return {}
    from work_report_unfinished import DailyReportUnfinished, ready
    from work_report_dinner import DailyReportDinner, ready as dinner_ready
    ids = [row.id for row in reports]
    unfinished = {row.report_id: row.tasks for row in db.query(DailyReportUnfinished).filter(DailyReportUnfinished.report_id.in_(ids))} if ready(db) else {}
    dinners = {row.report_id: row for row in db.query(DailyReportDinner).filter(DailyReportDinner.report_id.in_(ids))} if dinner_ready(db) else {}
    from work_report_time_leave import DailyReportTimeLeave,ready as time_leave_ready
    time_leaves={}
    if time_leave_ready(db):
        for row in db.query(DailyReportTimeLeave).filter(DailyReportTimeLeave.report_id.in_(ids)):time_leaves.setdefault(row.report_id,[]).append(row)
    labels = {'order_no':'订单号', 'report_types':'任务类型', 'client_name':'客户名称', 'client_short_name':'客户简称', 'quantity':'工作量', 'quantity_unit':'单位', 'task_name':'项目名称', 'progress_content':'具体任务', 'result_content':'工作成果', 'estimated_duration':'预计耗时'}

    def leaves(value, label):
        if isinstance(value, dict):
            for key, child in value.items():
                yield from leaves(child, labels.get(key, label))
        elif isinstance(value, list):
            for child in value:
                yield from leaves(child, label)
        elif value is not None:
            yield label, str(value)

    result = {}
    for report in reports:
        matches = []
        def add(fields, target):
            seen = set()
            for label, value in fields:
                text = str(value if value is not None else '')
                positions = [text.casefold().find(term) for term in terms]
                found = [position for position in positions if position >= 0]
                if not found or (label, text) in seen:
                    continue
                seen.add((label, text))
                start = max(0, min(found) - 65)
                snippet = ('…' if start else '') + text[start:start + 240] + ('…' if len(text) > start + 240 else '')
                matches.append(dict(label=label, text=snippet, target=target))
        add([('姓名', report.user.full_name), ('账号', report.user.username), ('部门', report.user.department), ('报告日期', report.report_date), ('提交时间', report.finalized_at), ('保存时间', report.updated_at), ('补充说明', report.supplemental_note)], dict(kind='summary'))
        for index, item in enumerate(report.items):
            add([('任务类型', item.task_type), ('项目名称', item.task_name), ('具体任务', item.progress_content), ('工作成果', item.result_content), ('耗时（分钟）', item.duration_minutes), *leaves(item.display_metadata or {}, '任务内容')], dict(kind='item', item_id=str(item.id), index=index))
        for index, task in enumerate(unfinished.get(report.id, [])):
            add(leaves(task, '未完成任务'), dict(kind='unfinished', index=index))
        if report.idle_declaration:
            add([('休息时间（分钟）', report.idle_declaration.idle_minutes), ('休息时间声明', report.idle_declaration.declaration_text)], dict(kind='idle'))
        dinner = dinners.get(report.id)
        if dinner:
            add([('晚餐开始', dinner.start), ('晚餐结束', dinner.end), ('晚餐用时（分钟）', dinner.minutes)], dict(kind='dinner'))
        for leave in time_leaves.get(report.id,[]):add([('工作时间请假理由',leave.reason),('请假开始',leave.start_at),('请假结束',leave.end_at),('请假分钟',leave.minutes)],dict(kind='work_time_leave'))
        result[report.id] = dict(search_matches=matches[:60], search_match_count=len(matches))
    return result
