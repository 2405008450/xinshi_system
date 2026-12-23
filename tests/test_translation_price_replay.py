"""笔译报价四步回放，使用内存 SQLite 和模拟订单，pytest -s 显示 SQL 与耗时。"""
from collections import Counter
from decimal import Decimal
from time import perf_counter
from uuid import uuid4

from sqlalchemy import event
from sqlalchemy.orm import Session

from tests.test_chat_participant_access import environment
from models import AppUser, Client, TranslationProject, TranslationSubOrder, TranslationSubOrderChargeItem
from interpretation_models import InterpretationLanguage
from word_count_models import WordCountMetric
from translation_finance_audit import TranslationFinanceEvent
import customer_translation_rates as rates
import translation_customer_finance as finance
import translation_quantity_basis as basis
import pricing_scope_metadata as scope

PAIR = '中文（简体）→英语（美国）'


def seed(db, user):
    client = Client(id=uuid4(), client_name='模拟客户', client_short_name='模拟')
    db.add(client)
    db.add_all(InterpretationLanguage(id=uuid4(), label=name, is_active=True) for name in PAIR.split('→'))
    db.commit()
    rates.write_library(db, user, client.id, [
        rates.RateInput(language_pair=PAIR, metric='company_words', project_subtype='翻译',
                        amount='.12', tax_prices={'unit_price_incl_tax': '.12'})
    ], rates.library(db, client.id)['version'])
    db.commit()
    ref = db.query(rates.CustomerTranslationRate).filter_by(client_id=client.id).one()
    roots, children, charges = [], [], []
    # 11 个联动项目及其他项目的子单数量分布。只使用汇总值。
    distribution = {0:162, 1:3, 2:25, 3:9, 4:4, 5:2, 6:4, 7:1, 8:1, 9:1, 11:2, 17:1, 21:1}
    counts = [2, 9, 3, 2] + [0]*7 + [n for n, freq in distribution.items() for _ in range(freq)]
    for i, count in enumerate(counts):
        pair = PAIR if i < 11 else '英语（美国）→中文（简体）'
        root = TranslationProject(id=uuid4(), client_id=client.id, order_no=f'TP-261118-{i+1:03}',
                                  project_name='模拟项目', project_status='confirmed', created_by=user.id,
                                  language_pair=pair, service_content='翻译')
        roots.append(root)
        db.add(root)
        owners = []
        for j in range(count):
            suffix = f'.{j+1:03}'
            if i == 1:
                suffix = f'.{j//3+1:03}' + (f'.{j%3:03}' if j%3 else '')
            child = TranslationSubOrder(id=uuid4(), parent_project_id=root.id, sub_order_no=root.order_no+suffix,
                                        sub_project_name='模拟子单', status='confirmed', language_pair=pair)
            db.add(child)
            children.append(child)
            if i != 1 or j%3:
                owners.append(child)
        for j, owner in enumerate(owners or [root]):
            keys = {'project_id':root.id} if owner is root else {'sub_order_id':owner.id}
            db.add(WordCountMetric(id=uuid4(), **keys, dimension='company', metric_type='words',
                                   count_value=(685, 629)[j] if i == 0 else 100))
            charge = TranslationSubOrderChargeItem(id=uuid4(), sub_order_id=None if owner is root else owner.id,
                translation_project_id=root.id if owner is root else None, pricing_mode='metric',
                item_name='翻译费', metric_type='words', unit_price_incl_tax=Decimal('.12'),
                currency='CNY', unit_size=1, sequence_no=1)
            db.add(charge)
            charges.append((charge, pair, i < 11 and (i != 0 or j == 0)))
    assert len(roots) == 227 and len(children) == 230
    db.flush()
    for charge, pair, linked in charges:
        db.add(basis.TranslationChargeQuantityBasis(charge_id=charge.id, mode='customer_auto'))
        db.add(rates.TranslationChargeDirection(charge_id=charge.id, language_pair=pair,
            reference_id=ref.id if linked else None, reference_revision=ref.revision if linked else None))
        if linked:
            scope.write(db, 'translation_charge', charge.id, {'project_subtype': '翻译'})
    db.commit()
    return ([r.id for r in roots], [c.id for c in children], [c.id for c, _, _ in charges],
            {c.id for c, _, linked in charges if linked})


def test_four_price_edits(environment):
    db, (user, _, _) = environment
    engine = db.get_bind()
    assert engine.dialect.name == 'sqlite' and not engine.url.database
    roots, orders, charges, linked = seed(db, user)
    uid = user.id
    db.close()
    previous = set()
    for method, position, value, expected in [
        ('PATCH', 0, '9', ('9', '.12')),
        ('PATCH', 1, None, ('9', None)),
        ('PUT', 0, '.09', ('.09', None)),
        ('PUT', 1, '.09', ('.09', '.09')),
    ]:
        with Session(engine, autoflush=False) as reader:
            version = finance.read(reader, roots[0])['version']
        table = method == 'PATCH'
        payload = (finance.TablePatch if table else finance.PriceWrite)(
            version=version, order_id=orders[position], prices=[dict(id=charges[position], language_pair=PAIR,
            metric='customer_auto', amount=value, tax_prices={'unit_price_incl_tax': value},
            project_subtype='翻译' if not position else None)])
        counts = Counter()
        reads = Counter()

        def record(conn, cursor, statement, *args):
            counts[statement.split()[0]] += 1
            if 'FROM ' in statement:
                reads[statement.split('FROM ', 1)[1].split()[0]] += 1

        with Session(engine, autoflush=False) as session:
            actor = session.get(AppUser, uid)
            event.listen(engine, 'before_cursor_execute', record)
            start = perf_counter()
            try:
                result = (finance.update_table if table else finance.update)(roots[0], payload, session, actor)
            finally:
                elapsed = perf_counter()-start
                event.remove(engine, 'before_cursor_execute', record)
        with Session(engine) as check:
            values = dict(check.query(TranslationSubOrderChargeItem.id, TranslationSubOrderChargeItem.unit_price_incl_tax).all())
            events = check.query(TranslationFinanceEvent.id, TranslationFinanceEvent.project_id).all()
            changed = {pid for eid, pid in events if eid not in previous}
            previous.update(eid for eid, _ in events)
            print('REPLAY', method, position+1, value, sum(counts.values()), round(elapsed, 3),
                  len(changed), values.get(charges[0]), values.get(charges[1]), dict(counts), flush=True)
            print('READS', reads.most_common(6))
            if value is None:
                # 提交后不可逐条刷新同月项目，审计重算也应批量补齐单价附表。
                assert sum(counts.values()) < 500, reads.most_common(10)
                for name in ('translation_project', 'translation_sub_order',
                             'translation_sub_order_charge_item', 'pricing_scope_metadata'):
                    assert reads[name] < 40, (name, reads[name])
                fresh = finance.read(check, roots[0])
                assert result['version'] == fresh['version']
                for key in ('billing_totals', 'effective_billing_tax_mode', 'incomplete'):
                    assert result['item'][key] == fresh['item'][key]
                cleared = next(c for c in result['item']['children'] if c['id'] == str(orders[1]))
                assert cleared['prices'][0]['amount'] is None
                assert cleared['incomplete']
            # 回写参考价与确认同步项目已分开，未确认时不得改动其他已关联项目。
            assert changed == {roots[0]}
            assert [values[c] for c in charges[:2]] == [Decimal(v) if v else None for v in expected]
            assert all(values[c] == Decimal('.12') for c in linked - {charges[0]})
            assert all(values[c] == Decimal('.12') for c in set(charges[2:]) - linked)

