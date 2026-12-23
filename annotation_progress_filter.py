"""项目与客户进度检索共用筛选条件。"""
from sqlalchemy import and_, func, or_

from annotation_schemas import ANNOTATION_PROJECT_STATUS_LABELS
from search_matching import keyword_contains, search_terms


def progress_record_filter(row, keyword=None):
    transition = and_(
        row.entry_kind == "status",
        row.from_status.isnot(None),
        row.from_status != row.to_status,
    )
    note = and_(row.change_note.isnot(None), func.btrim(row.change_note) != "")
    if keyword is None:
        return or_(note, transition)

    matches = []
    for term in search_terms(keyword):
        note_match = and_(note, keyword_contains(row.change_note, term))
        statuses = [key for key, label in ANNOTATION_PROJECT_STATUS_LABELS.items() if term in label]
        if statuses:
            status_match = or_(row.from_status.in_(statuses), row.to_status.in_(statuses))
            matches.append(or_(note_match, and_(transition, status_match)))
        else:
            matches.append(note_match)
    return and_(*matches) if matches else or_(note, transition)
