"""从核对时保存的前三推荐项目选取不同的客户主负责人。"""
from uuid import UUID
from incoming_comparison_dates import ranked_details, lacks_payer_name
from client_primary_managers import responsibility_states


def discussion_tabs(row, details):
    from incoming_comparison_dates import business_day
    from incoming_proof_match import corrected_clock_snapshot
    from datetime import date
    from decimal import Decimal
    ranked_data=ranked_details(row,{'projects':[],**details})
    ranked=ranked_data.get('ranked',[])
    nameless=lacks_payer_name(row)
    def named(item):
        return not nameless and bool(item.get('names'))
    def gap(value):
        return float('inf') if value is None else value
    def by_rule(item):
        return (not item['method_same'],item['rule'] or 'Z',gap(item['distance']),gap(item['created_gap']))
    # 与 incomingComparisonGroups.js 保持相同的分组、稳定排序和空值位置。
    clocks=list(corrected_clock_snapshot(details.get('proof_clock') or [],row))
    clock_ids={i.get('payment_id') for i in clocks}
    day=business_day(row.get('at'))
    def proof_group(i):
        group=(i.get('proof') or {}).get('group')
        return 'proof_review' if group=='proof_time' and i.get('payment_id') not in clock_ids else group
    def proof_rank(i):
        proof=i['proof']
        days=None
        if day and proof_group(i)=='proof_review':
            start=proof.get('day') or i.get('start_date')
            end=i.get('end_date') if not proof.get('day') and i.get('is_range') else start
            if start and end:
                try:
                    first,last=date.fromisoformat(start),date.fromisoformat(end)
                    if first<=last:
                        days=max(0,(first-day).days,(day-last).days)
                except (TypeError,ValueError):
                    pass  # 旧水单日期不可用，按缺失日期排序。
        return gap(days),gap(proof.get('gap'))
    def proof_tab(key):
        if nameless and key!='proof_review':
            return []
        return sorted((i for i in details['payments'] if proof_group(i)==key),key=proof_rank)
    def clock_rank(i):
        proof=i['proof']
        return (proof['mode'],('match','round','late','amount').index(proof['kind']),
                Decimal(proof['delta']) if proof['kind']=='amount' else 0,proof['gap'])
    return (
        proof_tab('proof_exact'),proof_tab('proof_direct'),sorted(clocks,key=clock_rank),proof_tab('proof_review'),
        sorted((i for i in ranked if named(i) and i['rule']),key=by_rule),
        sorted((i for i in ranked if named(i) and not i['rule']),
               key=lambda i:(not i['method_same'],gap(i['created_gap']))),
        sorted((i for i in ranked if not named(i) and i['rule']),key=by_rule),
        sorted((i for i in ranked if named(i) or not i['rule']),
               key=lambda i:(not i.get('net_exact'),*by_rule(i))),
        sorted(details.get('near',[]),key=lambda i:Decimal(str(i['gap']))),
        [] if nameless else ranked_data.get('projects',[]),
    )


def top_units(tabs):
    seen=set()
    for tab in tabs:
        for unit in tab:
            key=(unit.get('module'),unit.get('client'),unit.get('key') or unit.get('orderNo') or unit.get('payment_id'))
            if key in seen:
                continue
            seen.add(key)
            yield unit
            if len(seen)==3:
                return


def choose_people(units,staff):
    # 先按订单关联顺序选择。后一个项目只有重复负责人时，尝试给前项换一位。
    options=[[p for p in unit['primary_ids'] if p in staff] for unit in units]
    assigned={}
    def assign(index,seen):
        for person in options[index]:
            if person not in assigned:
                assigned[person]=index
                return True
        for person in options[index]:
            if person not in seen:
                seen.add(person)
                if assign(assigned[person],seen):
                    assigned[person]=index
                    return True
        return False
    for index in range(len(options)):
        assign(index,set())
    return {p:staff[p] for p in sorted(assigned,key=assigned.get)},'top3'


def primary_lookup(db,units):
    """按当前可见的客户批量取主负责人，展示与分派使用同一归属规则。"""
    from sub_client_hierarchy import SubClientHierarchy, ready
    roots={UUID(str(i['client'])) for i in units if i.get('client')}
    states=responsibility_states(db,roots)[0] if roots else {}
    children={UUID(str(c)) for i in units for c in i.get('subClientIds') or [i.get('subClientId')] if c}
    parents={}
    if children and ready(db):
        parents={str(c):str(p) for c,p in db.query(SubClientHierarchy.sub_client_id,
                 SubClientHierarchy.parent_sub_client_id).filter(SubClientHierarchy.sub_client_id.in_(children)) if p}
    def lookup(unit):
        main=states.get(('client',str(unit.get('client'))),{}).get('primaries',[])
        for child in unit.get('subClientIds') or [unit.get('subClientId')]:
            people=states.get(('sub_client',str(child)),{}).get('primaries')
            if not people and str(child) in parents:
                people=states.get(('sub_client',parents[str(child)]),{}).get('primaries')
            yield from people or main
    return lookup


def plans(db,receipt,rows,staff):
    snapshots=receipt.results.get('_comparison_details') or {}
    groups={}
    for row in rows:
        snapshot=snapshots.get(f"{row['image']}:{row['line']}") or {}
        if row.get('comparison_ref') and snapshot.get('ref')==row['comparison_ref']:
            details=snapshot.get('details') or {}
            if 'exact' in details and 'payments' in details:
                groups[row['line']]=[dict(i) for i in top_units(discussion_tabs(row,details))]
    from incoming_comparisons import display_primaries
    units=[item for group in groups.values() for item in group]
    if units:
        display_primaries(db,units,primary_lookup(db,units),include_ids=True)
    return {line:choose_people(group,staff) for line,group in groups.items()}
