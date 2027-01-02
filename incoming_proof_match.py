"""有客户水单的已登记实付，只能以一笔可核实的水单关联，绝不追加实收。"""
from collections import defaultdict
from decimal import Decimal
from uuid import UUID
from pydantic import ValidationError

from payment_proof_comparison import (PROOF_WINDOW_SECONDS, ProofFields, normalize, within_window,
                                      transaction_day, proof_name_basis, registered_stamp, parsed_stamp)
from receipt_payer import clean


def extraction_review(entry, index, *, clock_only=False):
    payer = entry.get("payer") or {}
    labels = {"payer.account_name":"付款方户名", "transaction_date":"交易日期",
              "transaction_time":"交易时间", "timestamp":"交易时间戳",
              "payer.amount":"付款方金额", "transaction_amount":"交易金额",
              "payer.currency":"付款方币种", "currency":"交易币种",
              "payee.account_name":"收款方户名", "payee.account_number":"收款方账号",
              "payer.account_number":"付款方账号", "payee.amount":"收款方金额",
              "payee.currency":"收款方币种", "payer.bank_name":"付款银行", "payee.bank_name":"收款银行",
              "amount_in_words":"大写金额", "posting_date":"记账日期", "transaction_serial_number":"交易流水号",
              "voucher_number":"凭证号", "receipt_number":"回单号", "reference_number":"参考号",
              "postscript":"附言", "remarks":"备注", "summary":"摘要", "purpose":"用途",
              "other_transaction_notes":"其他交易说明"}
    required = {"transaction_date", "transaction_time", "timestamp",
                "payer.amount" if payer.get("amount") else "transaction_amount"}
    if not clock_only:
        required.update({"payer.account_name", "payer.currency" if payer.get("amount") and payer.get("currency") else "currency"})
    prefix = f"transactions[{index}]."
    flagged = {key[len(prefix):] for key in entry.get("review_fields",[]) if key.startswith(prefix)}
    return [label for key,label in labels.items() if key in flagged], bool(required & flagged)


def proof_rows(doc):
    for index, entry in enumerate(doc.get("transactions", [])):
        payer = entry["payer"]
        fields = ProofFields(name=payer["account_name"], amount=payer["amount"] or entry["transaction_amount"],
            currency=(payer["currency"] if payer["amount"] else None) or entry["currency"],
            day=entry["transaction_date"], clock=entry["transaction_time"], timestamp=entry["timestamp"])
        item = normalize(fields)
        item["review_labels"],item["review_required"] = extraction_review(entry,index)
        yield index+1, item


def name_hits(db, row, cache):
    from incoming_bindings import lookup
    from incoming_payments import client_directory, short_name_ids, client_full_name
    from incoming_project_names import project_names
    from icbc_matching import (_owners, contact_clients, masked_name_clients, masked_aliases)
    name = clean(row.get("payer"))
    if not name or "[UNK]" in name or not any(c.isalnum() for c in name):
        return set()
    if "clients" not in cache:
        cache["clients"] = cache[None] if None in cache else client_directory(db)
    directory = cache["clients"]
    bound, warning = lookup(row, cache.get("payer_bindings", {}))
    if warning:
        return set()
    if bound:
        return {str(bound["client"])} if bound["client"] in directory.full_names else set()
    key = ("proof_names", row["account"], name)
    if key not in cache:
        if "*" in name:
            owners = {**masked_name_clients(db,name,cache), **masked_aliases(directory,name,cache)}
        else:
            owners = _owners(db,row,cache)
            owners.update({str(uid):client_full_name(directory,uid,name) for uid in short_name_ids(directory,name)})
        ids = set(owners) | set(contact_clients(db,row,cache))
        for group in project_names(row,directory,owners,cache).values():
            ids.update(group)
        cache[key] = ids
    return cache[key]


def review(reason):
    return dict(reason=reason+"，需人工核对", registration_checked=True, amount_review=True, options=[],
                match_details=["客户水单："+reason, "未关联原付款，未新增实收"])


def _customer_images(plan):
    return plan.get("customer_proof_images", plan.get("proof_images", []))


def _customer_parts(plan, docs):
    """仅生成核对用的分笔，不修改原登记。整组必须与登记和有效应收同时相符。"""
    from payment_proof_comparison import normalized_amount
    images = _customer_images(plan)
    seen = set()
    parts = []
    for image in images:
        doc = docs.get(image, {})
        digest = doc.get('_digest') or image
        if digest in seen:
            return [], "客户水单有重复图片"
        seen.add(digest)
        rows = doc.get("transactions") or []
        if len(rows) != 1:
            return [], "客户水单未识别到唯一交易，请逐张核实"
        tx = rows[0]
        payer = tx.get('payer') or {}
        key = 'payer.amount' if payer.get('amount') else 'transaction_amount'
        raw = payer.get('amount') or tx.get('transaction_amount')
        amount = normalized_amount(raw)
        if (not amount or Decimal(amount)<=0
                or 'transactions[0].'+key in (tx.get('review_fields') or [])):
            return [], "客户水单金额缺失或待复核"
        serial = (tx.get('transaction_serial_number') or '').strip()
        if serial and serial != '[UNK]' and '*' not in serial:
            if ('serial',serial) in seen:
                return [], "客户水单交易流水号重复"
            seen.add(('serial',serial))
        parts.append((image, format(Decimal(amount),'.2f')))
    total = sum(Decimal(amount) for _,amount in parts)
    balances = plan['unit'].get('balances') or []
    if plan['unit'].get('missing_projects') or len(balances)!=1 or balances[0].get('amount') is None:
        return [], "项目或结算单元应收总额未唯一确定"
    due = Decimal(str(balances[0]['amount']))
    if total != due or total != Decimal(plan['amount']):
        return [], f"客户水单合计 {total:.2f}、应收 {due:.2f}、登记实付 {plan['amount']} 不一致"
    return parts, ''


def expand_customer_proofs(db, plans):
    from payment_proof_store import available, documents
    ids = {UUID(uid) for p in plans if len(_customer_images(p))>1 for uid in _customer_images(p)}
    if not ids:
        return plans
    docs = documents(db,ids,with_digest=True) if available(db) else {}
    result = []
    for plan in plans:
        if len(_customer_images(plan))<2:
            result.append(plan)
            continue
        parts, issue = _customer_parts(plan, docs)
        if issue:
            result.append(dict(plan,proof_issue=issue))
        elif 'customer_proof_images' in plan:
            # 经理合并转款时，公司仍只核对经理水单。
            result.append(dict(plan,customer_sum=plan['amount'],customer_count=len(parts)))
        else:
            for image, amount in parts:
                result.append(dict(plan, amount=amount, proof_images=[image],
                    payment_id=plan['payment_id']+'~'+image, original_payment_id=plan['payment_id'],
                    proof_parts=parts, customer_sum=plan['amount'], customer_count=len(parts),
                    stage_label=plan['stage_label']+f"（{len(parts)} 张水单合计 {plan['amount']}，水单 {image[:8]} 为 {amount}）"))
    return result


def occupied_payments(previous, plans):
    # 同组其他水单可独立核对。整笔已关联、改图或改金额后不可再次拆分占用。
    links = [r['registered_link'] for r in previous if r.get('target') and r.get('registered_link')
             and not r.get('excluded') and not r.get('archived_override')]
    used = {link['payment_id'] for link in links}
    hits = {tuple(link['proof_hit']) for link in links if link.get('proof_hit')}
    groups = {link['original_payment_id']:link['proof_parts'] for link in links
              if link.get('original_payment_id') and link.get('proof_parts')}
    for plan in plans:
        uid = plan['payment_id']
        base = plan.get('original_payment_id')
        if uid in groups or (base and (base in used or (plan['proof_images'][0],1) in hits or
                (base in groups and list(map(tuple,groups[base]))!=plan['proof_parts']))):
            used.add(uid)
    return used


def prepare(db,cache):
    from payment_proof_store import documents
    if "proof_plans" not in cache:
        plans = [p for p in cache["plans"] if p.get("proof_images")]
        cache["proof_plans"] = plans
        cache["proof_docs"] = documents(db,{UUID(uid) for plan in plans
            for uid in plan["proof_images"] + plan.get("customer_proof_images", [])})
        # 一批流水只整理一次。登记金额有误时仍须找出同日水单，阻止绕过水单重复入账。
        by_amount, by_day = defaultdict(set), defaultdict(set)
        for pos, plan in enumerate(plans):
            by_amount[plan["currency"],Decimal(plan["amount"])].add(pos)
            if registered := plan_stamp(plan):
                by_day[registered.date().isoformat()].add(pos)
            for image in plan["proof_images"]:
                for _, proof in read_rows(cache,image):
                    if proof["day"]:
                        by_day[proof["day"]].add(pos)
        cache["proof_index"] = by_amount, by_day


def read_rows(cache,image):
    key = ("read",image)
    if key not in cache:
        try:
            cache[key] = list(proof_rows(cache["proof_docs"].get(image,{})))
        except (ValidationError, KeyError, TypeError, ValueError):
            cache[key] = []
    return cache[key]


def plan_stamp(plan):
    if not plan.get("is_range"):
        return registered_stamp(plan.get("start_date"),plan.get("time"))


def screen_clock_only(doc, registered):
    # 旧表单可能把状态栏时钟预填到付款时间，无法区分是否曾人工确认。
    if not registered or not doc.get("screen_time"):
        return False
    return registered == parsed_stamp(f"{registered.date()} {doc['screen_time']}")


def select_stamp(stamp, original, registered):
    """两套日期时间分别核对，同日命中优先，其次取时差较小者，平手保留水单。"""
    if not stamp or not registered:
        return original,False,""
    def rank(value):
        gap = abs((stamp-value).total_seconds())
        return (value.date()!=stamp.date() or gap>PROOF_WINDOW_SECONDS,gap)
    use_registration = not original or rank(registered)<rank(original)
    note = ""
    if registered!=original:
        source = "付款登记时间" if use_registration else "水单时间"
        note = f"按{source}比对 · 登记 {registered:%Y-%m-%d %H:%M:%S}"
        if original:
            note += f" · 水单 {original:%Y-%m-%d %H:%M:%S}"
    return registered if use_registration else original,use_registration,note


def clock_index(cache):
    """本页只按实付数值建索引，保留各自币种，不换汇。每批只读一次。"""
    if "proof_clock_index" in cache:
        return cache["proof_clock_index"]
    from payment_proof_comparison import currency, normalized_amount, proof_times
    index = defaultdict(list)
    for plan in cache["proof_plans"]:
        if plan.get("stage") not in ("full", "deposit", "mid"):
            continue
        for image in plan["proof_images"]:
            doc = cache["proof_docs"].get(image, {})
            for i, entry in enumerate(doc.get("transactions") or []):
                payer = entry.get("payer") or {}
                amount = normalized_amount(payer.get("amount") or entry.get("transaction_amount"))
                raw = (payer.get("currency") if payer.get("amount") else None) or entry.get("currency")
                code = "CNY" if raw == "元" else currency(raw)
                if not amount:
                    continue
                labels,required = extraction_review(entry,i,clock_only=True)
                day = transaction_day(entry.get("transaction_date"))
                clock = entry.get("transaction_time")
                manual = (not day and not entry.get("transaction_date") and not entry.get("timestamp")
                          and not plan.get("is_range") and bool(plan.get("start_date")))
                if manual:
                    day = plan["start_date"]
                # 无日期的时分仅用于比较钟点，不把流水日期补进水单。
                times = proof_times(day or (None if entry.get("timestamp") else "2000-01-01"),
                                    clock, entry.get("timestamp"))
                registered = plan_stamp(plan)
                if not times and screen_clock_only(doc,registered):
                    required = True
                    labels = [*labels,"登记时间与手机状态栏相同，水单无完整交易时间"]
                if not times and not registered:
                    continue
                if times and entry.get("timestamp"):
                    day = times[0].date().isoformat()
                index[Decimal(amount)].append((plan,image,i+1,day,manual,times,code or raw,labels,required,registered))
    cache["proof_clock_index"] = index
    return index


def requires_round_review(amount):
    return 0 < amount <= 2000 and amount % 100 == 0


def nearest_time(stamp, day, times):
    if len(times)==1 or not stamp or (day and day!=stamp.date().isoformat()):
        return times[0], ""
    chosen = min(times,key=lambda t:abs((stamp-t.replace(year=stamp.year,month=stamp.month,day=stamp.day)).total_seconds()))
    return chosen, (f"时间可能存在差异，水单未标明上下午，{times[0]:%H:%M:%S} 或 "
                    f"{times[1]:%H:%M:%S}，按 {chosen:%H:%M:%S} 比对")


def clock_ranking(stamp, day, clock, amount, delta):
    # 仅缺日期时才借用流水日计算钟点差，不将该日期写回水单。
    from datetime import date, datetime
    when = datetime.combine(date.fromisoformat(day) if day else stamp.date(), clock, stamp.tzinfo)
    gap = abs((stamp-when).total_seconds())
    cross_day = bool(day and when.date()!=stamp.date())
    if delta and gap > PROOF_WINDOW_SECONDS:
        return None
    kind = ("amount" if delta else "late" if cross_day or gap > PROOF_WINDOW_SECONDS else
            "round" if requires_round_review(amount) else "match")
    return dict(mode="A" if day else "B",kind=kind,gap=gap,cross_day=cross_day)


def corrected_clock_snapshot(items, row):
    """按保存的水单日期重排旧候选，不重新查询台账或改动原流水。"""
    from datetime import time
    from payment_proof_comparison import parsed_stamp
    stamp = parsed_stamp(row.get("at"))
    for item in items:
        proof = item["proof"]
        if not stamp or proof["mode"]!="B" or not proof.get("day"):
            yield item
            continue
        rank = clock_ranking(stamp, proof["day"], time.fromisoformat(proof["clock"]),
                             Decimal(proof["amount"]), Decimal(proof["delta"]))
        if rank:
            yield dict(item,proof=dict(proof,**rank,recommended=False))


def clock_candidates(db, row, cache, *, manual_candidates=False):
    from payment_proof_comparison import parsed_stamp
    from icbc_matching import _matches_account
    from payment_proof_store import available
    stamp = parsed_stamp(row.get("at"))
    from incoming_comparison_dates import comparison_clock, clock_distance
    only_clock = comparison_clock(row) if manual_candidates and not stamp else None
    if (not stamp and not only_clock) or row.get("date_only") or ("proof_plans" not in cache and
            not any(p.get("proof_images") for p in cache.get("plans",[]))):
        return
    if "proof_available" not in cache:
        cache["proof_available"] = available(db)
    if not cache["proof_available"]:
        return
    prepare(db,cache)
    amount = Decimal(row["amount"])
    for plan,image,number,day,manual,times,code,labels,required,registered in clock_index(cache).get(amount,()):
        if only_clock:
            choices = [(t, False) for t in times]
            if registered:
                choices.append((registered, True))
            if not choices:
                continue
            chosen, registered_used = min(choices, key=lambda pair:clock_distance(only_clock, pair[0]))
            notice, note = "流水日期缺失，仅比较时间点，需人工确认", ""
        else:
            chosen, notice = nearest_time(stamp,day,times) if times else (None,"")
            chosen, registered_used, note = select_stamp(stamp,chosen,registered)
        if registered_used:
            day,manual = chosen.date().isoformat(),True
        notice = " · ".join(filter(None, [notice if not registered_used else "",note]))
        clock = chosen.time()
        delta = abs(Decimal(plan["amount"])-amount)
        if only_clock:
            if delta:
                continue
            gap = clock_distance(only_clock, chosen)
            kind = "late" if gap > PROOF_WINDOW_SECONDS else "round" if requires_round_review(amount) else "match"
            rank = dict(mode="B", kind=kind, gap=gap, cross_day=False)
        else:
            rank = clock_ranking(stamp,day,clock,amount,delta)
        if not rank:
            continue
        issues = ["本规则使用了待复核字段，须人工确认"] if required else []
        if not _matches_account(row,plan):
            issues.append("收款账户不一致或未登记")
        if issue := transfer_issue(plan, cache, compare_currency=False):
            issues.append(issue)
        yield plan, image, dict(rank,day=day,manual=manual,registered_used=registered_used,clock=clock.isoformat(),time_notice=notice,
            delta=format(delta,'.2f'),number=number,image=image[:8],amount=format(amount,'.2f'),
            currency=code,issues=issues,review_labels=labels,review_required=required)


def transfer_issue(plan, cache, *, compare_currency=True):
    if plan.get('proof_issue'):
        return plan['proof_issue']
    customer = plan.get("customer_proof_images")
    if not customer:
        return ""
    from payment_proof_comparison import normalized_amount, currency
    amounts = []
    for label, ids in (("客户",customer), ("中转后",plan["proof_images"])):
        if label=="客户" and plan.get('customer_sum'):
            if compare_currency:
                for uid in ids:
                    tx = cache['proof_docs'].get(uid,{}).get('transactions') or []
                    if len(tx)!=1:
                        return "客户支付截图未识别到唯一交易"
                    payer = tx[0].get('payer') or {}
                    raw = (payer.get('currency') if payer.get('amount') else None) or tx[0].get('currency')
                    if ('CNY' if raw=='元' else currency(raw)) != plan['currency']:
                        return "客户支付截图币种缺失或与登记不一致"
            amounts.append(Decimal(plan['customer_sum']))
            continue
        if len(ids) != 1 or set(customer).intersection(plan["proof_images"]):
            return "两处付款截图重复或有多张，请人工核实"
        rows = cache["proof_docs"].get(ids[0],{}).get("transactions") or []
        if len(rows) != 1:
            return label+"支付截图未识别到唯一交易"
        entry = rows[0]
        payer = entry.get("payer") or {}
        amount = normalized_amount(payer.get("amount") or entry.get("transaction_amount"))
        raw_currency = (payer.get("currency") if payer.get("amount") else None) or entry.get("currency")
        code = "CNY" if raw_currency == "元" else currency(raw_currency)
        critical = {"payer.amount" if payer.get("amount") else "transaction_amount"}
        if compare_currency:
            critical.add("payer.currency" if payer.get("amount") and payer.get("currency") else "currency")
        if not amount or any("transactions[0]."+key in entry.get("review_fields",[]) for key in critical):
            return label+("支付截图金额或币种待核实" if compare_currency else "支付截图金额待核实")
        if compare_currency and code != plan["currency"]:
            return label+"支付截图币种缺失或与登记不一致"
        amounts.append(Decimal(amount))
    if amounts[0] != amounts[1]:
        return f"客户支付与中转后支付金额相差 {plan['currency']} {abs(amounts[0]-amounts[1]):.2f}"
    return ""


def inspect_plan(db,row,plan,cache):
    from incoming_payments import unit_matches_client
    from icbc_matching import _matches_account
    from payment_proof_comparison import parsed_stamp
    query = dict(row,payer=row.get("payer") or row.get("ocr_payer_text"))
    from incoming_comparison_dates import lacks_payer_name
    has_name = not lacks_payer_name(row)
    ids = name_hits(db,query,cache) if has_name else set()
    unit = plan["unit"]
    owners = {uid for uid in ids if unit_matches_client(cache["clients"],uid,unit)}
    amount = Decimal(row["amount"])
    code = row.get("currency") or "CNY"
    method = _matches_account(row,plan)
    same_payment = Decimal(plan["amount"])==amount and plan["currency"]==code and method
    operator = plan.get("transfer_operator")
    relevant = same_payment and (bool(owners) or not ids or bool(operator and operator in (query["payer"] or "")))
    conflict = transfer_issue(plan, cache)
    registered = plan_stamp(plan)
    stamp = None if row.get("date_only") else parsed_stamp(row.get("at"))
    choices = []
    for image in plan["proof_images"]:
        for number, proof in read_rows(cache,image):
            same_amount = bool(proof["amount"] and Decimal(proof["amount"])==amount)
            notice = ""
            if proof.get("alternate_at") and not row.get("date_only"):
                chosen, notice = nearest_time(parsed_stamp(row.get("at")),proof["day"],
                    (parsed_stamp(proof["at"]),parsed_stamp(proof["alternate_at"])))
                proof = dict(proof,at=chosen.isoformat())
            chosen, registered_used, note = select_stamp(stamp,parsed_stamp(proof["at"]),registered)
            if registered_used and not proof["at"] and screen_clock_only(cache["proof_docs"].get(image,{}),registered):
                proof = dict(proof,review_required=True,review_labels=[*proof["review_labels"],
                             "登记时间与手机状态栏相同，水单无完整交易时间"])
            notice = " · ".join(filter(None,[notice if not registered_used else "",note]))
            day = chosen.date().isoformat() if chosen else proof["day"]
            same_day = bool(day and day==transaction_day(row.get("at")))
            same_time = bool(stamp and chosen and within_window(row.get("at"),chosen.isoformat()))
            gap = abs((stamp-chosen).total_seconds()) if chosen and stamp else None
            common = False
            if owners or (same_amount and same_time):
                proof_ids = name_hits(db,dict(account=row["account"],payer=proof["name"]),cache)
                common = any(unit_matches_client(cache["clients"],uid,unit) for uid in proof_ids)
            direct = proof_name_basis(query["payer"],proof["name"]) if has_name else None
            if (same_day and same_amount and direct) or (same_time and (
                    (owners and common) or (same_amount and (same_payment or common)))):
                relevant = True
            issues = [conflict] if conflict else []
            if not method:
                issues.append("收款账户不一致或未登记")
            if not same_amount:
                issues.append("水单金额不符或缺失")
            if proof["currency"]!=code:
                issues.append("水单币种不符或未明确")
            if not same_time:
                issues.append("日期或时分缺失" if gap is None else "不同日或超过 5 分钟")
            if not owners and not direct:
                issues.append("流水户名未命中登记客户")
            if not common and not direct:
                issues.append("水单户名未命中登记客户")
            matched = same_payment and same_time and same_amount and proof["currency"]==code
            group = "proof_review"
            if matched and not conflict and not proof["review_required"]:
                group = "proof_exact" if owners and common else "proof_direct" if direct else "proof_time"
            if proof["review_required"]:
                issues.append("本规则使用了待复核字段，须人工确认")
            if requires_round_review(amount):
                issues.append("2000 元以内（含）的整百金额，须人工核对")
            item = dict(group=group,name_basis=direct,day=day,at=proof["at"],registered_used=registered_used,gap=gap,number=number,image=image[:8],time_notice=notice,
                        name=proof["name"],currency=proof["currency"],amount=proof["amount"],issues=issues,
                        review_labels=proof["review_labels"],review_required=proof["review_required"])
            choices.append(({"proof_exact":0,"proof_direct":1,"proof_time":2,"proof_review":3}[group],
                            gap if gap is not None else float("inf"),image,item))
    if not choices:
        return relevant,None,dict(group="proof_review",issues=[conflict or "水单尚未读取、无交易或关键字段待复核"],
                                  transfer_issue=conflict)
    _,_,image,item = min(choices,key=lambda choice:choice[:2])
    if conflict:
        item["transfer_issue"] = conflict
    return relevant,image,item


def payment_evidence(db,row,plan,cache):
    from payment_proof_store import available
    if not plan.get("proof_images"):
        return None
    if "proof_available" not in cache:
        cache["proof_available"] = available(db)
    if not cache["proof_available"]:
        return None
    prepare(db,cache)
    return inspect_plan(db,row,plan,cache)[2]


def proof_match(db,user,row,previous,cache):
    from icbc_matching import _units, payment_plans, _link, registration_signature, COMPANY, PERSONAL
    from incoming_payments import already_booked
    from payment_proof_store import available
    if not row.get("fingerprint") or row.get("account") not in {**COMPANY, **PERSONAL}:
        return None
    if "proof_available" not in cache:
        cache["proof_available"] = available(db)
    if not cache["proof_available"]:
        return None
    if "plans" not in cache:
        cache["plans"] = payment_plans(db,_units(db,user,cache))
    prepare(db,cache)
    plans = cache["proof_plans"]
    if not plans:
        return None
    amount = Decimal(row["amount"])
    code = row.get("currency") or "CNY"
    relevant = False
    matches = {}
    conflicts = set()
    used = occupied_payments(previous,plans)
    if "proof_index" in cache:
        by_amount, by_day = cache["proof_index"]
        day = transaction_day(row.get("at"))
        positions = by_amount.get((code,amount),set()) | by_day.get(day,set())
        plans = [plans[n] for n in sorted(positions)]
    for plan in plans:
        related,image,check = inspect_plan(db,row,plan,cache)
        relevant = relevant or related
        if related and check.get("transfer_issue"):
            issue = transfer_issue(plan,cache,compare_currency=plan.get("stage") not in ("full","deposit","mid"))
            if issue:
                conflicts.add(issue)
        if check["group"] in ("proof_exact","proof_direct"):
            key = (plan["unit"]["key"],plan["payment_id"])
            matches[key[0],key[1],image,check["number"]] = plan,check
    # 日期完整且吻合时可免户名。只比钟点、2000 以内整百和差异项均不得直接写入关联。
    recommendations = {}
    for plan,image,check in clock_candidates(db,row,cache):
        if check["review_required"] and check["kind"]!="late":
            relevant = True
        if check["issues"]:
            continue
        if check["kind"] == "late":
            continue
        relevant = True
        key = (plan["unit"]["key"],plan["payment_id"],image,check["number"])
        if check["mode"]=="A" and check["kind"]=="match":
            matches.setdefault(key,(plan,dict(check,group="proof_clock")))
        elif (check["mode"],check["kind"]) in (("A","round"),("B","match")):
            recommendations[key] = check
    if not relevant:
        return None
    if already_booked(row,previous):
        return dict(reason="重复流水，未重复登记",options=[])
    if conflicts and not matches:
        return review("、".join(sorted(conflicts)))
    if (row.get("date_only") or row.get("manual_input") or row.get("recheck_conflict")
            or row.get("unverified_amount") or row.get("possible_income")):
        return review("交易时分缺失或原流水需复核")
    occupied = {tuple(r["registered_link"]["proof_hit"]) for r in previous if r.get("target")
                and (r.get("registered_link") or {}).get("proof_hit")}
    if not matches and len(recommendations)==1:
        (unit_key,payment_id,image,number),check = next(iter(recommendations.items()))
        if payment_id not in used and (image,number) not in occupied:
            why = "同日整百金额" if check["mode"]=="A" else "仅比较时间点，未核对日期"
            return dict(review(why+"，水单、流水和登记同额，时差不超过 5 分钟"),
                        proof_recommended=dict(key=unit_key,payment_id=payment_id,image=image[:8],number=number))
        return review("该笔付款登记或水单已关联其他流水")
    if not matches and len(recommendations)>1:
        return review(f"有 {len(recommendations)} 笔水单推荐候选，需人工选择")
    if requires_round_review(amount):
        return review("2000 元以内（含）的整百金额")
    if not matches:
        return review("未找到唯一满足日期时间、三方金额和收款账户要求的水单")
    candidates = {(k,p) for k,p,_,_ in matches}
    if len(candidates)!=1:
        return review(f"有 {len(candidates)} 项水单与付款登记符合")
    if len(matches)!=1:
        return review("同一登记命中多笔水单")
    (_,payment_id,image,number),(plan,check) = next(iter(matches.items()))
    if payment_id in used:
        return review("该付款登记已关联其他流水")
    proof_hits = {(i,n) for _,_,i,n in matches}
    if occupied & proof_hits:
        return review("该笔水单已关联其他流水")
    unit = plan["unit"]
    fields = {k:v for k,v in plan.items() if k!="unit"}
    hit = _link(dict(unit=unit,payment=fields,signature=registration_signature(row,unit,fields)))
    hit["registered_link"]["proof_hit"] = [image,number]
    name_detail = "客户名：流水与水单均命中登记客户"
    if check["group"]=="proof_direct":
        name_detail = f"客户名：水单付款户名与流水对方户名{check['name_basis']}，按水单所在项目关联"
    elif check["group"]=="proof_clock":
        name_detail = "水单：日期时间＋金额，不要求客户名"+("，日期取自付款登记" if check["manual"] else "")
    amount_detail = f"金额：流水、水单与登记实付均为 {code} {amount:.2f}"
    if check["group"]=="proof_clock":
        amount_detail = (f"金额：流水 {code} {amount:.2f}、水单 {check['currency'] or '币种未识别'} {amount:.2f}、"
                         f"登记 {plan['currency']} {amount:.2f}，仅比较数值，不换汇")
    if plan.get('customer_sum'):
        amount_detail += f" · 客户水单 {plan['customer_count']} 张合计 {plan['customer_sum']}，与项目应收和登记实付一致"
    hit.update(reason="", match_details=[name_detail,amount_detail,
        f"日期：同日相差不超过 5 分钟 · 水单 {image[:8]} 第 {number} 笔",
        *([check["time_notice"]] if check.get("time_notice") else []),
        "已关联原付款登记，未新增实收"])
    return hit
