"""以候选人已保存薪资派生招聘收费分组，不复制或修改候选人档案。"""
from copy import deepcopy
from uuid import UUID
from decimal import Decimal
from sqlalchemy import inspect
from recruitment_models import RecruitmentCandidate
from recruitment_candidate_salary import RecruitmentCandidateSalary


def candidates(db, projects):
    cache=db.info.setdefault('recruitment_pricing_candidates',{})
    missing=[uid for uid in projects if uid not in cache]
    if missing:
        for uid in missing:cache[uid]=[]
        if inspect(db.connection()).has_table(RecruitmentCandidateSalary.__tablename__):
            rows=db.query(RecruitmentCandidate,RecruitmentCandidateSalary).outerjoin(
                RecruitmentCandidateSalary,RecruitmentCandidateSalary.candidate_id==RecruitmentCandidate.id
            ).filter(RecruitmentCandidate.project_id.in_(missing)).order_by(RecruitmentCandidate.created_at,RecruitmentCandidate.id).all()
            for person,salary in rows:
                cache[person.project_id].append(dict(id=str(person.id),name=person.candidate_name,
                    actual_onboard_date=person.actual_onboard_date.isoformat() if person.actual_onboard_date else None,
                    dispatch_salary=(salary.history[-1].get('after') or {}).get('dispatch_salary') if salary and salary.history else None,
                    monthly_salary=str(salary.monthly_salary) if salary and salary.monthly_salary is not None else None,
                    annual_salary=str(salary.annual_salary) if salary and salary.annual_salary is not None else None,
                    currency=salary.currency if salary else 'CNY',onboarded=bool(person.actual_onboard_date or person.stage=='onboarded')))
    return cache


def bind(payload, people):
    if not payload.get('salary_pricing'):return payload
    if not people:
        return {**payload,'rates':[]} if any(row.get('salary_candidate_ids') for row in payload.get('rates',[])) else payload
    people=[person for person in people if person.get('onboarded',True)]
    if not people:return {**payload,'rates':[]}
    result=deepcopy(payload);old=result.get('rates') or [];by_id={};seen=set()
    for row in old:
        for uid in row.get('salary_candidate_ids') or []:
            uid=str(uid)
            if uid in seen:raise ValueError('同一候选人不能重复计费')
            seen.add(uid);by_id[uid]=row
    groups={}
    for person in people:
        row=by_id.get(person['id'])
        period=(row or {}).get('salary_period') or result.get('salary_period') or 'monthly'
        if row is None and person.get(period+'_salary') is None:
            other='annual' if period=='monthly' else 'monthly'
            if person.get(other+'_salary') is not None:period=other
        value=person.get(period+'_salary');value=str(Decimal(str(value))) if value is not None else None
        template=row or next((r for r in old if r.get('salary_period',result.get('salary_period','monthly'))==period),None) or (old[0] if old else {})
        multiple=template.get('salary_multiplier') if template.get('salary_group') else result.get('salary_multiplier')
        key=(period,Decimal(value) if value is not None else None,person['currency'],Decimal(str(multiple)) if multiple is not None else None)
        if key not in groups:
            groups[key]={**template,'direction':template.get('direction') or '招聘服务费','unit':'人',
                'salary_group':True,'salary_period':period,'salary_basis':value,'salary_multiplier':multiple,
                'currency':person['currency'],'quantity':0,'salary_candidate_ids':[],'tax_prices':None}
        groups[key]['quantity']+=1;groups[key]['salary_candidate_ids'].append(person['id'])
    result['rates']=list(groups.values())
    return result


def resolve(db, project, payload):
    return bind(payload,candidates(db,[project.id])[project.id])
