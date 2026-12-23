"""切换语言对后读取、保存与参考价保护，使用独立内存库。"""
from decimal import Decimal

import pytest
from fastapi import HTTPException

import customer_translation_rates as rates
import translation_customer_finance as finance
from tests.test_chat_participant_access import environment
from tests.test_customer_translation_rates import context, item, write
from translation_finance_audit import TranslationFinanceEventItem


@pytest.mark.parametrize('reference', [True, False])
def test_changed_order_direction(environment, reference):
    db, (actor, *_) = environment
    client, root, _, leaf = context(db, actor)
    old, new = '英语→简中', '简中→英语'
    write(db, actor, root, leaf, [item(amount='.08')])
    original = leaf.customer_charge_items[0].id
    if reference:
        rates.write_library(db, actor, client.id, [item(new, '.12', metric='foreign_words')],
                            rates.library(db, client.id)['version'], merge=True)
    leaf.language_pair = new
    db.commit()
    db.info.clear()
    def get_leaf(result):
        return result['item']['children'][0]['children'][0]
    read = finance.read(db, root.id)
    node = get_leaf(read)
    price, = node['prices']
    assert node['previous_price_directions'] == [old]
    assert node['recorded_prices'][0]['amount'] == '0.08'
    assert price['language_pair'] == new
    assert bool(price['reference_id']) == reference
    if reference:
        assert Decimal(price['amount']) == Decimal('.12')
    else:
        assert price['amount'] is None and node['incomplete']
        assert not node['totals_incl_tax'] and not node['totals_excl_tax']
    assert db.get(rates.TranslationChargeDirection, original).language_pair == old
    with pytest.raises(HTTPException) as stale:
        write(db, actor, root, leaf, [item(amount='.09', id=original)])
    assert stale.value.status_code == 422
    db.rollback()
    read = finance.read(db, root.id)
    patch = finance.TablePatch(version=read['version'], order_id=leaf.id, prices=[
        dict(id=original,language_pair=new,metric='foreign_words',amount='.07',
             tax_prices={'unit_price_incl_tax':'.07'})])
    result = finance.update_table(root.id, patch, db, actor)
    current = get_leaf(result)
    assert 'previous_price_directions' not in current
    assert current['prices'][0]['language_pair'] == new
    assert Decimal(current['prices'][0]['amount']) == Decimal('.07')
    assert db.get(rates.TranslationChargeDirection, original).language_pair == new
    assert any(r['language_pair']==old and Decimal(r['amount'])==Decimal('.08')
               for r in rates.library(db,client.id)['items'])
    audits = db.query(TranslationFinanceEventItem).filter_by(order_id=leaf.id).all()
    assert any(a.before_snapshot.get('recorded_prices') and
               a.before_snapshot['recorded_prices'][0]['language_pair']==old for a in audits)


def test_multiple_directions_keep_valid_price_and_drop_ambiguous_amounts():
    kept = dict(language_pair='英语→简中',amount='0.15')
    old = dict(language_pair='日语→简中',amount='0.45',reference_id='old')
    node = dict(language_pair='英语→简中；简中→日语',prices=[old,kept],amount='0.45')
    finance.reconcile_price_directions(node)
    assert node['prices'][0] is kept
    new = node['prices'][1]
    assert new['language_pair']=='简中→日语' and new['amount'] is None
    assert new['reference_id'] is None and node['amount'] is None
    assert node['recorded_prices'][0] == old


def test_changed_direction_prefers_sub_client(environment):
    from models import SubClient
    from uuid import uuid4
    db, (actor,*_) = environment
    client,root,_,leaf = context(db,actor)
    write(db,actor,root,leaf,[item(amount='.08')])
    sub = SubClient(id=uuid4(),parent_client_id=client.id,sub_client_code='QA.01',client_name='子客户')
    db.add(sub)
    db.commit()
    for scope,amount in [(None,'.11'),(sub.id,'.13')]:
        rates.write_library(db,actor,client.id,[item('简中→英语',amount,metric='foreign_words')],
                            rates.library(db,client.id,scope)['version'],sub_client_id=scope,merge=True)
        db.commit()
    root.sub_client_id = sub.id
    leaf.language_pair = '简中→英语'
    db.commit()
    db.info.clear()
    price, = finance.read(db,root.id)['item']['children'][0]['children'][0]['prices']
    assert Decimal(price['amount']) == Decimal('.13')
    assert price['reference_scope']=='sub_client'
