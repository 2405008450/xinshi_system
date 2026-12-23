"""隔离 SQLite 上验证报价保存的跨项目同步与查询量。"""
from collections import Counter
from decimal import Decimal
from time import perf_counter
from sqlalchemy import event
from tests.test_chat_participant_access import environment
from tests.test_customer_translation_rates import context, item
import customer_translation_rates as rates
import translation_customer_finance as finance
import translation_document_requirements as docs


def test_shared_document_before_flush(environment):
    db, (user, _, _) = environment
    _, root, _, _ = context(db, user)
    db.autoflush = False
    docs.save(db, root, invoice_required=True, actor_id=user.id)
    from additional_service_fees import ServiceFees, save_translation
    save_translation(db, root, root.id, ServiceFees(), user.id)
    docs.save(db, root, statement_required=True, actor_id=user.id)
    db.flush()
    row = db.get(docs.TranslationProjectDocuments, root.id)
    assert str(root.id) in row.quotation_data['_additional_service_fees']
    assert row.statement_required and row.quotation_data['_invoice_required']


def test_eleven_project_sync(environment):
    db, (user, _, _) = environment
    client, root, _, leaf = context(db, user)
    leaves = [leaf]
    for i in range(10):
        _, peer, child, other = context(db, user)
        peer.client_id = client.id
        peer.order_no = f'TP-261102-{i+1:03}'
        child.sub_order_no = peer.order_no + '.001'
        other.sub_order_no = child.sub_order_no + '.001'
        leaves.append(other)
        db.commit()
    db.autoflush = False
    rates.write_library(db, user, client.id, [item(amount='.12')], rates.library(db, client.id)['version'])
    db.commit()
    from models import TranslationSubOrderChargeItem
    from uuid import UUID, uuid4
    ref = rates.library(db, client.id)['items'][0]
    for order in leaves:
        if not rates.order_rates(db, order):
            charge = TranslationSubOrderChargeItem(id=uuid4(), sub_order_id=order.id, pricing_mode='metric',
                item_name='翻译费', metric_type='foreign_words', unit_price=Decimal('.12'),
                unit_price_excl_tax=Decimal('.12'), currency='CNY', unit_size=1, sequence_no=1)
            db.add(charge)
            db.flush()
            db.add(rates.TranslationChargeDirection(charge_id=charge.id, language_pair=order.language_pair,
                reference_id=UUID(ref['id']), reference_revision=ref['revision']))
    db.commit()
    db.expire_all()
    rates.invalidate_metadata(db)
    payload = finance.TablePatch(version=finance.read(db, root.id)['version'], order_id=leaf.id,
                                 prices=[item(amount='.09').model_dump()])
    from translation_finance_audit import TranslationFinanceEvent
    previous = {row.id for row in db.query(TranslationFinanceEvent.id)}
    engine = db.get_bind()
    counts = Counter()
    def record(conn, cursor, sql, *args):
        counts[sql.split(' FROM ')[-1].split('FROM ')[-1].split()[0]] += 1
    event.listen(engine, 'before_cursor_execute', record)
    start = perf_counter()
    try:
        finance.update_table(root.id, payload, db, user)
    finally:
        event.remove(engine, 'before_cursor_execute', record)
    print('PATCH', sum(counts.values()), round(perf_counter()-start, 3))
    # 旧实现执行约 1017 次，给不同 SQLAlchemy 版本留出余量。
    assert sum(counts.values()) < 600, counts.most_common(10)
    assert counts['pricing_scope_metadata'] < 45
    events = db.query(TranslationFinanceEvent).filter(~TranslationFinanceEvent.id.in_(previous)).all()
    assert {event.project_id for event in events} == {order.parent_project_id for order in leaves}
    db.expire_all()
    for order in leaves:
        assert Decimal(rates.order_rates(db, order)[0]['amount']) == Decimal('.09')

