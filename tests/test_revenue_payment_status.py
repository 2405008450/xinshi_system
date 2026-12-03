from uuid import uuid4
import pytest
from revenue_payment_status import payment_state,matches_payment
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context,project
import translation_revenue as revenue


def test_payment_filters_distinguish_planned_partial_and_full():
    assert payment_state({'payment_registration':{'confirmation':{'is_paid':False},'payments':[{'stage_type':'deposit','planned_amount':100,'actual_amount':None}]}})=='unpaid'
    assert payment_state({'settlement':{'payment_status':'deposit','payments':[{'amount':20,'currency':'CNY','stage_type':'deposit'}]}})=='partial'
    assert payment_state({'settlement':{'payment_status':'full','payments':[{'amount':100,'currency':'CNY','stage_type':'full'}]}})=='full'
    assert [state for state in ['unpaid','partial','full'] if matches_payment(state,'paid')]==['partial','full']
    assert [state for state in ['unpaid','partial','full'] if matches_payment(state,'full')]==['full']


@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
def test_revenue_payment_filter_applies_to_totals_rankings_and_details(context,module):
    from translation_payment_confirmation import TranslationPaymentConfirmation
    from interpretation_models import InterpretationProject
    from annotation_models import AnnotationProject
    from recruitment_models import RecruitmentProject
    import interpretation_customer_finance as oral
    import business_finance as business
    http,db,clients,_,actor=context
    http.app.include_router(revenue.router)
    ids=[]
    for index,state in enumerate(['unpaid','partial','full']):
        if module=='translation':
            row=project(db,clients[0],str(index),fixed=True)
            if state!='unpaid':db.add(TranslationPaymentConfirmation(project_id=row.id,revision=1,is_paid=True,payment_option='full' if state=='full' else 'deposit',proofs=''))
        else:
            Model={'interpretation':InterpretationProject,'annotation':AnnotationProject,'recruitment':RecruitmentProject}[module]
            prefix={'interpretation':'IP','annotation':'AP','recruitment':'HP'}[module]
            row=Model(id=uuid4(),order_no=f'{prefix}-261101-{index:03}',project_name='收款状态测试',client_id=clients[0].id)
            if module=='annotation':row.project_types=['text']
            db.add(row);db.flush()
            payload=oral.FinanceWrite(revision=0).model_dump(mode='json') if module=='interpretation' else business.record(db,module,row.id).payload
            if payload.get('settlement') is None:
                from interpretation_finance_schemas import InterpretationSettlement
                payload['settlement']=InterpretationSettlement().model_dump(mode='json')
            payload['rates']=[{'direction':'服务','amount':'100','quantity':1,'unit':'天' if module=='interpretation' else '个','currency':'CNY','tax_prices':{'unit_price_excl_tax':100,'unit_price_incl_tax':106}}]
            payload['settlement'].update(tax_basis='excl_tax',payment_status={'unpaid':'unrecorded','partial':'deposit','full':'full'}[state],payments=[] if state=='unpaid' else [{'amount':100 if state=='full' else 20,'currency':'CNY','stage_type':'full' if state=='full' else 'deposit'}])
            if module=='interpretation':db.add(oral.InterpretationCustomerFinance(project_id=row.id,revision=1,payload=payload))
            else:payload['salary_pricing']=False;business.append(db,module,row,payload,actor)
        ids.append(str(row.id))
    db.commit()
    base={'anchor':'2026-11-15','client_id':str(clients[0].id),'project_type':module}
    unit=500 if module=='translation' else 100
    for condition,indices in [('all',[0,1,2]),('paid',[1,2]),('full',[2]),('unpaid',[0])]:
        response=http.get('/translation-revenue',params={**base,'payment_status':condition})
        assert response.status_code==200,response.text
        value=response.json()
        assert value['overall']['amount']==f'{len(indices)*unit}.00'
        assert value['items'][0]['projects']==len(indices)
        detail=http.get('/translation-revenue',params={**base,'payment_status':condition,'detail_client':str(clients[0].id)})
        assert detail.status_code==200,detail.text
        returned={item['id'].split(':')[-1] for item in detail.json()['items']}
        assert returned=={ids[index] for index in indices}
