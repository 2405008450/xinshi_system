from uuid import uuid4

import pytest

from tests.test_chat_participant_access import environment
from tests.test_project_delivery import delivery
from tests.test_translation_chat_delivery import chat_case


def test_translation_child_prices_in_text_and_html(chat_case, monkeypatch):
    import translation_customer_finance as finance
    from discussion_chat_models import DiscussionMessage
    db, actor, _, project, service = chat_case
    read = finance.read

    def priced(*args, **kwargs):
        data = read(*args, **kwargs)
        rate = dict(language_pair='中译英', currency='CNY', metric='characters_no_spaces',
                    unit_size='1E+3', tax_prices=dict(unit_price_excl_tax='120.55', unit_price_incl_tax='125'))
        data['item'].update(billing_totals={'CNY':'120'}, totals_incl_tax={'CNY':'125'},
                            children=[dict(order_no='TP-001.001', prices=[rate])])
        return data

    monkeypatch.setattr(finance,'read',priced)
    key = uuid4()
    service.send(db,actor,project.id,key)
    message = db.query(DiscussionMessage).one().content
    html = db.query(service.TranslationChatDispatch).filter_by(request_key=key).one().snapshot['body_html']
    for value in ['TP-001.001','不含税 CNY 120.55/1000字符','含税 CNY 125/1000字符','含税总价：CNY 125.00','项目金额：CNY 120.00']:
        assert value in message and value in html
    assert message.count('项目金额：') == 1


@pytest.mark.parametrize('module',['interpretation','annotation','recruitment'])
def test_saved_finance_in_project_message(delivery,module,monkeypatch):
    import business_finance
    import interpretation_customer_finance
    from annotation_creation_chat import creation_card
    from discussion_chat_models import DiscussionMessage
    from models import ChatProjectMessage
    db, users, projects, service = delivery
    project = projects[module]
    rate = dict(direction='服务',amount='2.3456',currency='USD',unit='小时')
    quote = dict(items=[dict(quantity=2,unit_price='12.50',currency='USD')],notes='内部备注')
    node = dict(payload=dict(rates=[rate]), billing_totals={'USD':'21'},received_totals={'USD':'5','CNY':'22'})
    if module=='interpretation':
        node['quotation']=quote
        monkeypatch.setattr(interpretation_customer_finance,'context',lambda *a:node)
    else:
        node['payload']['quotation']=quote
        monkeypatch.setattr(business_finance,'context',lambda *a,**kw:node)
    service.send(db,users[0],module,project.id,uuid4())
    message = db.query(ChatProjectMessage if module=='annotation' else DiscussionMessage).one().content
    if module=='annotation':
        fields = {f['label']:f['value'] for f in creation_card(project,db)['fields']}
        assert fields['项目金额']=='USD 21.00'
    for text in ['USD 2.3456/小时','项目金额：USD 21.00','已付款金额：CNY 22.00；USD 5.00','报价合计：25.00 USD']:
        assert text in message
    assert '内部备注' not in message
