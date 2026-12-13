from uuid import uuid4

import pytest
from fastapi import HTTPException

import customer_translation_rates as rates
import translation_certificate_rates as certificates
import translation_customer_finance as finance
from interpretation_models import InterpretationLanguage
from tests.test_chat_participant_access import environment
from tests.test_customer_translation_rates import context, item, write


def test_certificate_catalog_is_separate_and_versioned(environment):
    db, (user, _, _) = environment
    client, root, _, _ = context(db, user)
    assert 'certificate_rates' not in rates.library(db, client.id)
    client.client_short_name = certificates.CLIENT
    db.commit()
    from models import ProjectFile
    from translation_order_inheritance import TranslationOrderInheritance
    child = min(root.sub_orders,key=lambda row:row.sub_order_no)
    db.add(ProjectFile(id=uuid4(), translation_project_id=root.id, file_name='test', storage_path='test',
                       file_type='证件类',file_type_secondary='成绩单'))
    db.add(TranslationOrderInheritance(sub_order_id=child.id,overrides={'certificate':{'category':'银行流水'}}))
    db.commit()
    db.expire_all()
    data = rates.library(db, client.id)
    catalog = data['certificate_rates']
    assert len(catalog['directions']) == 3
    amounts = {row['key']:row['amount'] for row in catalog['items']}
    assert list(map(int, amounts.values())) == [11,15,18,25,30,20,20,65,35,25,35,25,125]
    result = finance.read(db, root.id)
    assert result['reference_prices']['certificate_rates'] == catalog
    assert result['item']['certificate_category'] == '成绩单'
    assert result['item']['children'][0]['certificate_category'] == '银行流水'
    amounts['银行流水下载版'] = '26'
    payload = rates.LibraryWrite(certificate_only=True, version=data['version'], items=[], certificate_amounts=amounts)
    updated = rates.put(client.id, payload, db, user)
    assert updated['items'] == []
    assert updated['certificate_rates']['items'][9]['amount'] == '26'
    assert updated['certificate_rates']['items'][8]['amount'] == '35'
    with pytest.raises(HTTPException) as error:
        rates.put(client.id, payload, db, user)
    assert error.value.status_code == 409


def test_certificate_charge_does_not_create_generic_reference(environment):
    db, (user, _, _) = environment
    client, root, child, leaf = context(db, user)
    client.client_short_name = certificates.CLIENT
    db.add(InterpretationLanguage(id=uuid4(),label='中文（简体）',is_active=True))
    for order in (root, child, leaf):
        order.language_pair = certificates.DIRECTIONS[1]
        order.service_content = '翻译'
    db.commit()
    write(db, user, root, leaf, [item(leaf.language_pair, '125', metric='company_characters_no_spaces',
                                    project_subtype='翻译', unit_size=1000, tax_prices={'unit_price_incl_tax':'125'})])
    assert rates.library(db, client.id)['items'] == []
    price = rates.order_rates(db, leaf)[0]
    assert float(price['unit_size']) == 1000
    assert float(price['tax_prices']['unit_price_incl_tax']) == 125
    assert price['tax_prices'].get('unit_price_excl_tax') is None
