"""广发原表户名单元格复读，只模拟 OCR 返回值，不需要识别模型。"""
from datetime import datetime

import numpy as np
import pytest

import incoming_payments as incoming
from payment_screenshot_table import bank_transaction_columns


ORIGINAL = '发银股份有限公司成都分'
COMPLETE = '广发银行股份有限公司成都分行'


@pytest.fixture(autouse=True)
def business_clock(monkeypatch):
    monkeypatch.setattr(incoming, 'now', lambda: datetime(2026, 12, 17, tzinfo=incoming.ZONE))


def bank_table(payer=ORIGINAL, *, open_tail=None):
    xs = [8, 184, 246, 344, 438, 588, 868]
    ys = [8, 48, 88, 128]
    image = np.full((166 if open_tail else 136, 876, 3), 255, dtype=np.uint8)
    vertical_end = image.shape[0] if open_tail else ys[-1]+1
    for x in xs:
        image[ys[0]:vertical_end, x] = 0
    for y in ys:
        image[y, xs[0]:xs[-1]+1] = 0
    words = []
    rows = [
        ['交易时间', '币种', '收入', '支出', '对方账号', '对方户名'],
        ['2026-12-15 17:21:28', '人民币', '6,542.19', '', '123456789', payer],
        ['2026-12-15 16:15:04', '人民币', '', '52.00', '123456789', ORIGINAL],
    ]
    if open_tail:
        rows.append(['2026-12-15 15:14:03', '人民币', '1,300.00', '', '987654321', open_tail])
    for y, cells in zip(ys, rows):
        for left, right, text in zip(xs, xs[1:], cells):
            if not text:
                continue
            width = min(right-left-10, sum(16 if ord(c)>127 else 8 for c in text))
            x = (left+right-width)//2
            words.append((x, y+11, x+width, y+29, text))
            # 用色块模拟单元格内的笔画，保留清晰的边框和间距。
            image[y+13:y+27, x:x+width:5] = (45, 20, 15)
    return words, image


@pytest.mark.parametrize(('payer', 'complete'), [
    (ORIGINAL, COMPLETE),
    ('州示例新能源股份有限公司', '广州示例新能源股份有限公司'),
    ('北京演示教育咨询有限公司州分公司', '北京演示教育咨询有限公司广州分公司'),
])
def test_reread_recovers_payer_and_preserves_original_identity(payer, complete):
    words, image = bank_table(payer)
    original = bank_transaction_columns(words)
    before, = incoming.parse(original)
    assert before['payer'] == payer
    crops_seen = []
    readings = iter([complete, complete, COMPLETE, COMPLETE])

    def recognize(crops):
        crops_seen.extend(crops)
        return [dict(rec_text=next(readings), rec_score=.99) for _ in crops]

    result = bank_transaction_columns(words, image=image, recognize=recognize)
    assert len(crops_seen) >= 2
    assert all(crop.ndim == 3 and crop.shape[2] == 3 for crop in crops_seen)
    assert np.any(np.all(crops_seen[0] == (15, 20, 45), axis=2))
    assert set(np.unique(crops_seen[1])) == {0, 255}
    for row, previous in zip(result['rows'], original['rows'], strict=True):
        assert row[:-1] == previous[:-1]
    assert result['rows'][1][-1]['ocr_original'] == before['payer']
    assert result['rows'][1][-1]['text'] == complete
    after, = incoming.parse(result)
    assert after['payer'] == complete and after['amount'] == '6542.19'
    assert after['ocr_fingerprint'] == before['fingerprint']
    assert after['fingerprint'] != before['fingerprint']
    previous = [dict(before, target={'key': 'paid', 'roots': ['project-1']})]
    same_amount = dict(key='unpaid', roots=['project-2'], amount='6542.19',
                       date='2026-12-10', created='', paid=False)
    duplicate = incoming.match(after, [same_amount], previous)
    assert '重复流水' in duplicate['reason'] and not duplicate.get('target')
    assert incoming.already_booked(before, [dict(after, target={'key': 'paid'})])


def test_first_character_near_account_column_keeps_booking_identity():
    words, image = bank_table('发银行股份有限公司成都分行')
    words.append((594, 59, 611, 77, '广'))
    before, = incoming.parse(bank_transaction_columns(words))
    assert before['counterparty'].endswith('广')
    result = bank_transaction_columns(words, image, lambda crops: [
        dict(rec_text=COMPLETE, rec_score=.99) for _ in crops
    ])
    after, = incoming.parse(result)
    assert after['payer'] == COMPLETE
    assert after['counterparty'] == '123456789'
    assert after['ocr_fingerprint'] == before['fingerprint']


def test_conflicting_payer_rereads_do_not_allow_automatic_booking():
    words, image = bank_table()
    readings = iter([COMPLETE])

    def recognize(crops):
        return [dict(rec_text=next(readings, ORIGINAL), rec_score=.99) for _ in crops]

    result = bank_transaction_columns(words, image=image, recognize=recognize)
    row = next(incoming.parse(result))
    assert row['line'] == 2 and row.get('reason')
    assert not row.get('fingerprint')


def test_focused_reread_recovers_two_missing_characters_without_losing_original():
    short, partial, full = '东省示例协会', '广东省示例协会', '广东省女示例协会'
    words, image = bank_table(short)
    # 两端另有落在初读文字框之外的笔画，追加复读必须完整保留。
    image[61:75,600] = (12, 12, 12)
    image[61:75,855] = (20, 20, 20)
    calls = []

    def recognize(crops):
        calls.append(crops)
        if len(calls)==1:
            return [dict(rec_text=partial,rec_score=.82),dict(rec_text=full,rec_score=.98)]
        return [dict(rec_text=full,rec_score=.99) for _ in crops]

    table = bank_transaction_columns(words,image,recognize)
    first, focused = calls
    assert len(first)==len(focused)==2
    assert focused[0].shape[0] < first[0].shape[0]
    assert focused[0].shape == focused[1].shape
    for crop in focused:
        ys,xs = np.where(crop[:,:,0]<160)
        assert xs.max()-xs.min()==255
        assert xs.min()>0 and ys.min()>0
        assert xs.max()<crop.shape[1]-1 and ys.max()<crop.shape[0]-1
    assert set(np.unique(focused[1])) == {0,255}
    assert table['rows'][1][-1]['ocr_original']==short
    assert 'ocr_candidates' not in table['rows'][1][-1]
    row, = incoming.parse(table)
    assert row['payer']==full and row['amount']=='6542.19' and row.get('fingerprint')
    old, = incoming.parse(bank_transaction_columns(words))
    assert incoming.already_booked(row,[dict(old,target={'key':'paid'})])


@pytest.mark.parametrize('second', [
    [(COMPLETE,.99),(COMPLETE,.99)],  # 第一轮已有另一种高置信补字，不能自动覆盖。
    [(COMPLETE,.99),(ORIGINAL,.99)],
    [(COMPLETE,.85),(COMPLETE,.84)],
    [(COMPLETE,.99)],  # 返回数量错误，不能错行。
])
def test_focused_reread_keeps_contradictory_names_for_review(second):
    partial = '广发银股份有限公司成都分'
    words, image = bank_table()
    rounds = iter([[(partial,.98),(COMPLETE,.99)],second])
    table = bank_transaction_columns(words,image,lambda crops: [
        dict(rec_text=name,rec_score=score) for name,score in next(rounds)
    ])
    assert table['rows'][1][-1]['ocr_candidates']==[partial,COMPLETE]
    row, = incoming.parse(table)
    assert row['payer']==ORIGINAL and row['payer_review'] and not row.get('fingerprint')


def test_no_grid_does_not_reread_or_change_payer():
    words, image = bank_table()

    def recognize(crops):
        pytest.fail('无表格边线时不应按估算位置复读户名')

    assert bank_transaction_columns(words, image=np.full_like(image, 255),
                                    recognize=recognize) == bank_transaction_columns(words)


def test_open_bottom_rereads_last_payer_without_affecting_other_cells():
    short, full = '东省示例协会', '广东省示例协会'
    words, image = bank_table(open_tail=short)
    # 首字笔画位于初读框左侧，确认复读裁图覆盖到这里，且没有混入相邻账号。
    image[141:155, 610] = (70, 20, 10)
    image[141:155, 580] = (90, 20, 10)
    original = bank_transaction_columns(words)
    _, before = incoming.parse(original)
    crops_seen = []

    def recognize(crops):
        crops_seen.extend(crops)
        return [dict(rec_text=name, rec_score=.99) for name in (ORIGINAL, ORIGINAL, full, full)]

    table = bank_transaction_columns(words, image, recognize)
    assert len(crops_seen) == 4
    assert np.any(np.all(crops_seen[2] == (10, 20, 70), axis=2))
    assert not np.any(np.all(crops_seen[2] == (10, 20, 90), axis=2))
    assert table['rows'][:-1] == original['rows'][:-1]
    assert table['rows'][-1][:-1] == original['rows'][-1][:-1]
    assert table['rows'][-1][-1]['ocr_original'] == short
    _, after = incoming.parse(table)
    assert after['line'] == 4 and after['payer'] == full
    assert after['amount'] == '1300.00' and after['counterparty'] == '987654321'
    assert after['at'] == '2026-12-15T15:14:03+08:00'
    assert after['ocr_fingerprint'] == before['fingerprint']


@pytest.mark.parametrize('damage', ['left', 'right', 'shifted_column', 'clipped_text'])
def test_open_bottom_skips_reread_if_payer_cell_is_uncertain(damage):
    words, image = bank_table(open_tail='东省示例协会')
    if damage in ('left', 'right'):
        image[129:, 588 if damage == 'left' else 868] = 255
    elif damage == 'shifted_column':
        image[49:88, 588] = 255
        image[49:88, 594] = 0
    else:
        image = image[:156]
    crops_seen = []

    def recognize(crops):
        crops_seen.extend(crops)
        return [dict(rec_text=COMPLETE, rec_score=.99) for _ in crops]

    table = bank_transaction_columns(words, image, recognize)
    assert len(crops_seen) == 2  # 仍复读第一笔，跳过支出与边界不稳的末行。
    assert table['rows'][1][-1]['text'] == COMPLETE
    assert table['rows'][-1] == bank_transaction_columns(words)['rows'][-1]
