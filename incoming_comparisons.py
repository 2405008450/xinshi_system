"""进账比对只读明细。快照独立于列表字段，不含候选签名或入账参数。"""
from collections import defaultdict
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException

from incoming_receivable_hints import _compare_dates, compare_amount
from incoming_comparison_dates import ranked_details, uses_ranked_dates, lacks_payer_name

DETAIL_GROUPS = ('exact','near','payments','projects','proof_clock')


def payment_date_status(row, payment):
    plan = dict(payment)
    plan['end_date'] = plan.get('end_date') or plan.get('start_date')
    plan.setdefault('is_range', plan['end_date'] != plan.get('start_date'))
    dates = _compare_dates(row, [], [plan])
    return next((k for k in ('same_day','in_range','within_five','overdue','outside_range','missing')
                 if dates and dates[k]), 'unknown')


def collect(db, row, cache, report, details, exact, nearest, payments):
    from icbc_matching import _owners, masked_clients, manual_payer, masked_aliases, wallet_mask
    from incoming_payments import unit_matches_client, short_name_ids, client_full_name
    from incoming_project_names import project_names, display_hits
    from receipt_payer import client_key

    if 'clients' not in cache and None in cache:
        cache['clients'] = cache[None]
    query = row if row.get('bound_client') else manual_payer(row)
    evidence = query is not row
    source = query.get('payer') or ''
    alias_ids = set()
    if bound := row.get('bound_client'):
        from incoming_payments import client_directory
        if 'clients' not in cache:
            cache['clients'] = client_directory(db)
        owners = {bound:cache['clients'].full_names[bound]} if bound in cache['clients'].full_names else {}
    elif lacks_payer_name(row):
        owners = {}
    elif mask := wallet_mask(query):
        owners = masked_clients(db,query,cache)
        aliases = masked_aliases(cache.get('clients',{}),mask,cache)
        alias_ids = aliases.keys() - owners.keys()
        owners = {**aliases, **owners}
    else:
        owners = _owners(db,query,cache)
        directory = cache.get('clients',{})
        if aliases := short_name_ids(directory,source):
            owners = {str(uid):client_full_name(directory,uid,source) for uid in aliases}
            alias_ids = set(owners)
    from icbc_matching import contact_clients
    contacts = contact_clients(db,query,cache)
    name_ids = set(owners)
    primary = getattr(cache.get('clients'),'primary_names',{})
    primary_ids = {uid for uid in name_ids if client_key(primary.get(uid))==client_key(source)}
    manual_basis = ''
    if row.get('bound_client'):
        manual_basis = '已绑定支付户名'
    elif name_ids and not primary_ids and not wallet_mask(query) and not alias_ids:
        manual_basis = '英文全称匹配' if client_key(source) in cache.get('clients',{}) else '前缀匹配'
    owners = {**owners, **contacts}
    directory = cache.get('clients', {})
    value = Decimal(report['amount'])
    code = report['currency']
    ranked_dates = uses_ranked_dates(row)

    def describe(unit):
        names = [name for uid,name in owners.items() if unit_matches_client(directory,uid,unit)]
        item = {k:unit[k] for k in ('client','subClientId','subClientIds','clientName','module',
                'key','label','period','date','created','projectName','orderNo','full') if k in unit}
        item['names'] = names
        if names and any(unit_matches_client(directory,uid,unit) for uid in contacts):
            item['contact_match'] = True
            item['contact_only'] = not any(unit_matches_client(directory,uid,unit) for uid in name_ids)
        if names and manual_basis and not item.get('contact_only'):
            item['manual_basis'] = manual_basis
        if names and evidence:
            item['payer_unverified'] = True
        if names and wallet_mask(query) and not row.get('bound_client'):
            item['masked_match'] = True
        if names and any(unit_matches_client(directory,uid,unit) for uid in alias_ids):
            item['short_name_match'] = True
        pricing = unit.get('_pricing') or {}
        if ranked_dates:
            item['schedule_dates'] = [dict(plan['timing'], label=plan['label'])
                                      for plan in (pricing.get('schedule') or {}).get('items', [])
                                      if isinstance(plan.get('timing'), dict) and Decimal(plan['amount']) == value]
        item['orders'] = list(dict.fromkeys(pricing.get('orders') or
                              [order for _,order,_,_ in pricing.get('items',[]) if order]))
        if pricing.get('order_info'):
            item['order_info'] = pricing['order_info']
        elif unit.get('orderNo') and unit.get('id'):
            item['order_info'] = {unit['orderNo']:dict(id=str(unit['id']),name=unit.get('projectName'))}
        return item

    def candidate(unit, basis, number):
        dates = _compare_dates(row,[unit],[])
        eligible = None if not dates or dates['missing_unit'] else bool(dates['eligible'])
        return dict(describe(unit),basis=basis,reference=format(number,'.2f'),
                    remaining=unit['remaining'],gap=format(abs(number-value),'.2f'),eligible=eligible,
                    net_exact=Decimal(unit['remaining'])==value)

    matches = [candidate(unit,basis,value) for unit,basis in exact]
    details['exact'] = matches
    details['near'] = [candidate(*entry) for entry in nearest]
    details['payments'] = []
    for payment in payments:
        status = payment_date_status(row, payment)
        fields = {k:payment.get(k) for k in ('payment_id','start_date','end_date','amount','stage_label','method','is_range') if k in payment}
        if payment.get('proof_images'):
            from incoming_proof_match import payment_evidence
            probe = dict(row, amount=report['amount'], currency=code)
            if proof := payment_evidence(db,probe,payment,cache):
                fields['proof'] = proof
        details['payments'].append(dict(describe(payment['unit']),date_status=status,**fields))
    if ('comparison_clients',) not in cache:
        index = defaultdict(list)
        for unit in cache['units']:
            index[str(unit.get('client'))].append(unit)
        cache[('comparison_clients',)] = index
    projects = []
    candidates = project_names(query,directory,{uid:owners[uid] for uid in name_ids},cache)
    from incoming_payments import client_root
    for uid in contacts.keys()-name_ids:
        root = str(client_root(directory,uid))
        candidates.setdefault(root,{})[uid]=(1,contacts[uid],'联系人星号位置匹配' if wallet_mask(query) else '联系人姓名一致')
    if row.get('bound_client') and owners:
        hint = dict(kind='bound', name=next(iter(owners.values())))
    elif '*' in source or '＊' in source:
        hint = dict(kind='masked', count=sum(map(len,candidates.values())))
    elif contacts and (not name_ids or len(owners)>1):
        hint = dict(kind='contact',count=len(owners))
    elif evidence and owners:
        hint = dict(kind='unverified', count=len(owners))
    elif owners:
        hint = dict(kind='matched', count=len(owners), name=next(iter(owners.values())))
    else:
        hits = display_hits(source,candidates)
        hint = dict(kind='similar', count=len(hits), best=hits[0]) if hits else dict(kind='none')
    report['customer_hint'] = hint
    for root, names in candidates.items():
        for unit in cache[('comparison_clients',)].get(root,()):
            best = max((hit for uid,hit in names.items() if unit_matches_client(directory,uid,unit)),
                       key=lambda hit:hit[0],default=None)
            if best:
                item = describe(unit)
                item.update(name_score=best[0], candidate_name=best[1], name_basis=best[2],
                            name_manual_only=not item['names'] or best[2]!='全称一致')
                if item.get('short_name_match') and item.get('masked_match'):
                    item['name_basis'] = '星号位置匹配（客户简称）'
                if item.get('contact_match'):
                    item['name_manual_only'] = item['name_manual_only'] or item['contact_only']
                    if not item['contact_only']:
                        item['name_basis'] += '、联系人匹配'
                if evidence:
                    item['name_manual_only'] = True
                    item['name_basis'] = '户名待核实，'+item['name_basis']
                item['balances'] = unit.get('balances') or [dict(currency=unit.get('currency',code),
                    amount=unit.get('amount'),remaining=unit.get('remaining'),received=unit.get('received'))]
                projects.append(item)
    details.update(projects=projects, names=owners, currency=code, name_threshold=.5)
    if ranked_dates:
        from incoming_proof_match import clock_candidates
        details['proof_clock'] = []
        for plan, _, proof in clock_candidates(db,dict(row,amount=report['amount'],currency=code),cache,manual_candidates=True):
            proof['recommended'] = row.get('proof_recommended') == dict(key=plan['unit']['key'],
                payment_id=plan['payment_id'],image=proof['image'],number=proof['number'])
            fields = {k:plan.get(k) for k in ('payment_id','start_date','end_date','amount','currency','stage_label','method')}
            details['proof_clock'].append(dict(describe(plan['unit']),proof=proof,date_status='unknown',**fields))
        ranked = ranked_details(row, details)['ranked']
        report['project_count'] = len(projects)
        report['rank_counts'] = dict(exact=len(ranked),
            combined_date=sum(bool(i['names'] and i['rule']) for i in ranked),
            combined=sum(bool(i['names'] and not i['rule']) for i in ranked),
            eligible=sum(bool(not i['names'] and i['rule']) for i in ranked))
        if details['proof_clock']:
            report['rank_counts']['proof_clock'] = len(details['proof_clock'])
        for payment in details['payments']:
            if proof := payment.get('proof'):
                group = proof['group']
                report['rank_counts'][group] = report['rank_counts'].get(group,0)+1
    report.update(payer_count=len(owners), net_count=sum(m['net_exact'] for m in matches),
                  combined=sum(bool(m['names']) for m in matches),
                  combined_date=sum(bool(m['names'] and m['eligible']) for m in matches)
                  if report.get('dates') else None)


def save_snapshot(receipt,row,details):
    # 同图同一行仅保存最新一次明细。历史行仍以各自的统计为准。
    ref = str(uuid4())
    row['comparison_ref'] = ref
    snapshots = dict(receipt.results.get('_comparison_details',{}))
    snapshots[f"{row['image']}:{row['line']}"] = dict(ref=ref,details=details)
    receipt.results = {**receipt.results,'_comparison_details':snapshots}


def payment_review_states(db, details, row=None, *, assigned=False):
    """只补充可见候选的当前核对状态，保留原比对快照及排序。"""
    from incoming_payments import _translation_entries, payment_review_status, payment_method

    payments = details['payments'] + details.get('proof_clock',[])
    projects = details['projects'] + details.get('exact',[]) + details.get('near',[])
    keys = {p['key'] for p in payments + projects if p.get('key')}
    by_payment = {}
    by_unit = defaultdict(list)
    unit_links = defaultdict(list)
    payment_links = defaultdict(list)
    split = defaultdict(set)
    if keys and db is not None:
        for _, entry in _translation_entries(db, (), keys):
            if entry.get('excluded') or entry.get('archived_override') or not entry.get('target'):
                continue
            key = entry['target'].get('key')
            uid = (entry.get('registered_link') or {}).get('payment_id')
            status = payment_review_status(entry)
            # 只用截图及原流水标识判断关联，不能用相同金额、日期或显示序号代替。
            source = None
            if row and entry.get('image') and entry.get('line') is not None and row.get('image') and row.get('line') is not None:
                same = all(str(entry[k]) == str(row[k]) for k in ('image','line'))
                if entry.get('receipt') and row.get('receipt'):
                    same = same and str(entry['receipt']) == str(row['receipt'])
                source = dict(same=same, status=status)
                # 被分派人仅获授权查看当前流水，不返回其他流水的截图或户名。
                if not assigned:
                    source.update({k:entry.get(k) for k in ('receipt','image','line','account','at',
                                  'date_only','payer','currency','amount','transaction_no')})
                    source['method'] = payment_method(entry)
            if uid:
                by_payment[uid] = status
                if source:
                    payment_links[uid].append(source)
            if entry.get('stage', 'full') in ('full', 'final'):
                if source:
                    unit_links[key].append(source)
                link = entry.get('registered_link') or {}
                if link.get('original_payment_id'):
                    split[key,link['original_payment_id'],link['customer_count']].add(uid)
                    continue
                by_unit[key].append(status)
    for (key,original,total),ids in split.items():
        if len(ids)<total:
            by_unit[key].append(f'客户水单已关联 {len(ids)}/{total} 笔，待核对')
        else:
            by_unit[key].extend(by_payment[uid] for uid in sorted(ids))
            by_payment[original] = '、'.join(dict.fromkeys(by_payment[uid] for uid in sorted(ids)))
            payment_links[original] = [s for uid in sorted(ids) for s in payment_links[uid]]
    for payment in payments:
        uid = payment.get('payment_id')
        if uid:
            payment['review_status'] = by_payment.get(uid, '已人工登记付款（待流水进账核对）')
            if payment_links.get(uid):
                payment['review_links'] = payment_links[uid]
        else:
            payment['review_status'] = '旧记录缺少付款编号，核对状态待核实'
    for item in projects:
        statuses = by_unit.get(item.get('key'), [])
        if statuses:
            item['review_status'] = '、'.join(dict.fromkeys(statuses))
            if unit_links.get(item.get('key')):
                item['review_links'] = unit_links[item['key']]
        elif item.get('full') and item.get('balances') is not None:
            item['review_status'] = '已人工登记付款（待流水进账核对）'


def display_update(row, index):
    """展示快照只适用于当时的有效行，后续编辑、核对、重提自动失效。"""
    if any(row.get(k) for k in ('archived_override','excluded','duplicate_payment','duplicate_of','source_line')):
        return None
    patch = (index or {}).get(f"{row['image']}:{row['line']}")
    if patch and all(row.get(k) == v for k,v in patch['base'].items()):
        return patch['fields']


def attach_display_updates(db, rows):
    from finance_payment_screenshots import Receipt
    from uuid import UUID
    ids = {UUID(row['receipt']) for row in rows if row.get('receipt') and not row.get('archived_override')}
    if not ids:
        return
    updates = {str(uid):index for uid,index in db.query(
        Receipt.id,Receipt.results['_comparison_details']['_display']).filter(Receipt.id.in_(ids))}
    for row in rows:
        if fields := display_update(row, updates.get(row.get('receipt'))):
            row['display_update'] = fields


def read_details(db,user,receipt,row,*,assigned=False,mode='saved',display=False):
    from incoming_payments import client_directory, unit_matches_client
    prefix = 'display:' if display else ''
    snapshot = receipt.results.get('_comparison_details',{}).get(f"{prefix}{row['image']}:{row['line']}")
    saved = bool(snapshot and snapshot.get('ref') and snapshot['ref']==row.get('comparison_ref')
                 and snapshot.get('details') and row.get('amount_comparison'))
    if mode=='current':
        saved = False
    if saved:
        details = snapshot['details']
        report = row['amount_comparison']
        if details.get('proof_clock'):
            from incoming_proof_match import corrected_clock_snapshot
            items = list(corrected_clock_snapshot(details['proof_clock'],row))
            details = dict(details,proof_clock=items)
            report = dict(report,rank_counts=dict(report.get('rank_counts') or {},proof_clock=len(items)))
    elif mode!='current':
        return dict(saved=False,missing=True)
    else:
        details = {}
        report = compare_amount(db,user,row,{},details=details)
        if not report:
            raise HTTPException(422,'该流水缺少可比对的金额或币种')
    groups = tuple(k for k in DETAIL_GROUPS if k in details)
    if assigned:
        report = {k:v for k,v in report.items() if k!='customer_hint'}
        client = (row.get('delivery') or {}).get('client')
        directory = client_directory(db)
        # 未指定客户的多人通知也允许查看自己负责的候选。
        from incoming_thread_ranking import primary_lookup
        units = [item for group in groups for item in details[group]]
        lookup = primary_lookup(db,units) if db is not None else lambda unit: ()
        def visible(item):
            return (client and unit_matches_client(directory,client,item)) or any(
                str(p['id'])==str(user.id) for p in lookup(item))
        details = {**details,'names':{k:v for k,v in details['names'].items() if str(k)==str(client)}}
        for group in groups:
            details[group] = [dict(item,names=[n for n in item['names'] if n in details['names'].values()])
                              for item in details[group] if visible(item)]
    if lacks_payer_name(row):
        # 已分派的客户不能当作截图中识别的付款人。旧快照也按此口径展示。
        details = dict(details, names={}, projects=[])
        for group in groups:
            details[group] = [dict(item, names=[]) for item in details[group]]
    if mode=='orders':
        return dict(order_details=order_details(db,details))
    orders = {}
    details = dict(details)
    for group in groups:
        details[group] = [dict(item) for item in details[group]]
        for item in details[group]:
            if info := item.pop('order_info',None):
                orders.setdefault(item['module'],{}).setdefault(item['client'],{}).update(info)
    if db is not None:
        from incoming_thread_ranking import primary_lookup
        units=[item for group in groups for item in details[group]]
        display_primaries(db,units,lookup if assigned else primary_lookup(db,units))
    payment_review_states(db, details, row, assigned=assigned)
    if uses_ranked_dates(row):
        from incoming_comparison_dates import comparison_day, comparison_clock, proof_recommendation_key
        day = comparison_day(row)
        if not row.get('at'):
            if day:
                details['comparison_day'] = day.isoformat()
                for item in details['payments']:
                    item['date_status'] = payment_date_status(row, item)
                for item in details['exact'] + details.get('near', []):
                    dates = _compare_dates(row, [item], [])
                    item['eligible'] = None if dates['missing_unit'] else bool(dates['eligible'])
            elif clock := comparison_clock(row):
                details['comparison_clock'] = clock
        for group in ('payments', 'proof_clock'):
            for item in details.get(group, []):
                if item.get('proof'):
                    item['proof_rank'] = proof_recommendation_key(row, day, item)
    return dict(saved=saved,restricted=assigned,report=report,order_details=orders,
                **{**details, **ranked_details(row, details)})


def display_primaries(db, units, lookup, *, include_ids=False):
    """仅为可见候选排序，保留通知分派的原始负责人顺序。"""
    from client_primary_managers import MODELS, project_query, identities, identity

    pending = []
    wanted = defaultdict(set)
    for item in units:
        people = {}
        for person in lookup(item):
            if person.get('name'):
                key = str(person.get('id') or person.get('key') or 'name:'+person['name'])
                people.setdefault(key, person['name'])
        item['primary_names'] = list(people.values())
        if include_ids:
            item['primary_ids'] = list(people)
        if len(people) < 2:
            continue
        numbers = set(item.get('orders') or [])
        if item.get('orderNo'):
            numbers.add(item['orderNo'])
        module = item.get('module')
        if numbers and module in MODELS:
            wanted[module].update(numbers)
            pending.append((item, people, numbers))

    # 同一订单可能出现在多个选项卡，每类项目只批量读取一次。
    managers = defaultdict(set)
    aliases = None
    for module, numbers in wanted.items():
        model = MODELS[module]
        query, parent, manager_id, name = project_query(db, module)
        query = query.with_entities(parent, model.order_no, manager_id, name)
        for client, number, uid, label in query.filter(model.order_no.in_(numbers)):
            if not uid and label and aliases is None:
                aliases = identities(db)[1]
            key, _ = identity(uid, label, aliases or {})
            if key:
                managers[module, str(client), number].add(key)
    for item, people, numbers in pending:
        linked = set()
        for number in numbers:
            linked.update(managers.get((item['module'], str(item.get('client')), number), ()))
        keys = sorted(people, key=lambda key: key not in linked)
        item['primary_names'] = [people[key] for key in keys]
        if include_ids:
            item['primary_ids'] = keys
        item['linked_primary_count'] = sum(key in linked for key in keys)


def order_details(db, details):
    """只批量补齐当前用户可见的订单，旧快照也按订单号逐项定位，不能共用代表项目。"""
    from incoming_payments import project_models, incoming_search_date
    wanted = defaultdict(lambda: defaultdict(set))
    for group in DETAIL_GROUPS:
        for item in details.get(group,[]):
            if not item.get('module') or not item.get('client'):
                continue
            for number in [*item.get('orders',[]),item.get('orderNo')]:
                if number:
                    wanted[item['module']][number].add(str(item['client']))
    result = {}
    for module,model in project_models().items():
        if module not in wanted:
            continue
        numbers=wanted[module]
        fields=[getattr(model,k) for k in ('customer_reception_time','customer_confirmation_time','customer_consultation_time') if hasattr(model,k)]
        for project in db.query(model.id,model.client_id,model.order_no,model.project_name,*fields).filter(
                model.order_no.in_(list(numbers))):
            client=str(project.client_id)
            if client in numbers[project.order_no]:
                result.setdefault(module,{}).setdefault(client,{})[project.order_no]=dict(
                    id=str(project.id),name=project.project_name,date=incoming_search_date(project))
    return result
