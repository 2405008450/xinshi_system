"""从核对时保存的前四个选项卡选取不同的客户主负责人。"""
from uuid import UUID
from incoming_comparison_dates import ranked_details, lacks_payer_name
from client_primary_managers import responsibility_states


def discussion_tabs(row, details):
    ranked=ranked_details(row,dict(details,projects=[])).get('ranked',[])
    nameless=lacks_payer_name(row)
    def named(item):
        return not nameless and bool(item.get('names'))
    def gap(value):
        return float('inf') if value is None else value
    def by_rule(item):
        return (not item['method_same'],item['rule'] or 'Z',gap(item['distance']),gap(item['created_gap']))
    # 与 incomingComparisonGroups.js 保持相同的分组、稳定排序和空值位置。
    return (
        sorted((i for i in ranked if named(i) and i['rule']),key=by_rule),
        sorted((i for i in ranked if named(i) and not i['rule']),
               key=lambda i:(not i['method_same'],gap(i['created_gap']))),
        sorted((i for i in ranked if not named(i) and i['rule']),key=by_rule),
        sorted((i for i in ranked if named(i) or not i['rule']),
               key=lambda i:(not i.get('net_exact'),*by_rule(i))),
    )


def choose_people(tabs,owners,staff):
    chosen={}
    for tab,limit in zip(tabs,(3,5,8,8)):
        for unit in tab:
            for person in owners(unit):
                if person in staff:
                    chosen[person]=staff[person]
                    if len(chosen)==limit:
                        return chosen, str(limit)
    return dict(staff),'all'


def plans(db,receipt,rows,staff):
    from incoming_payments import client_directory
    snapshots=receipt.results.get('_comparison_details') or {}
    groups={}
    for row in rows:
        snapshot=snapshots.get(f"{row['image']}:{row['line']}") or {}
        if row.get('comparison_ref') and snapshot.get('ref')==row['comparison_ref']:
            details=snapshot.get('details') or {}
            if 'exact' in details and 'payments' in details:
                groups[row['line']]=discussion_tabs(row,details)
    roots={UUID(str(i['client'])) for tabs in groups.values() for tab in tabs for i in tab if i.get('client')}
    states=responsibility_states(db,roots)[0] if roots else {}
    parents=client_directory(db).parents if roots else {}
    def owners(unit):
        root=str(unit.get('client'))
        main=states.get(('client',root),{}).get('primaries',[])
        for child in unit.get('subClientIds') or [unit.get('subClientId')]:
            people=states.get(('sub_client',str(child)),{}).get('primaries')
            if not people and str(child) in parents:
                people=states.get(('sub_client',parents[str(child)]),{}).get('primaries')
            for p in people or main:
                yield p.get('id')
    return {line:choose_people(tabs,owners,staff) for line,tabs in groups.items()}
