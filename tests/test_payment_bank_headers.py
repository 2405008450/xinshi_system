from datetime import datetime

import pytest

import incoming_payments as incoming
from payment_screenshot_table import bank_transaction_columns


@pytest.fixture(autouse=True)
def business_clock(monkeypatch):
    monkeypatch.setattr(incoming,'now',lambda:datetime(2026,12,17,tzinfo=incoming.ZONE))


def words(line, boxes):
    return [(left,line*32,right,line*32+19,value) for left,right,value in boxes]


def bank_table(headings, values):
    header = [(43,103,'交易时间'),(136,149,'→'),(155,205,'币种'),*headings,
              (384,445,'对方账号'),(630,692,'对方户名')]
    body = [(12,146,'2026-12-15 17:21:28'),(155,202,'人民币'),*values,
            (340,490,'123456789'),(527,795,'模拟客户')]
    return bank_transaction_columns(words(0,header)+words(1,body))


@pytest.mark.parametrize('headings',[
    [(221,265,'收入'),(264,282,'φ'),(282,331,'支出')],
    [(221,331,'收入：支出：')],
    [(221,331,'本次收入（元） ↑ 支出金额（元）')],
    [(221,265,'↑交易收入（元）'),(282,331,'支出↓')],
])
def test_income_with_empty_expense(headings):
    table=bank_table(headings,[(213,276,'6,542.19')])
    assert [c['text'] for c in table['rows'][0]]==['交易时间','币种','收入','支出','对方账号','对方户名']
    assert not incoming.needs_column_recovery(table)
    item,=incoming.parse(table)
    assert item['amount']=='6542.19'
    assert item['payer']=='模拟客户' and item['counterparty']=='123456789'
    assert item['at']=='2026-12-15T17:21:28+08:00'


def test_preserve_other_columns():
    header=[(5,25,'序号'),(32,140,'↓银行交易时间（北京时间）'),(163,250,'摘要'),
            (270,312,'收入（元）'),(320,355,'支出'),(380,465,'对方户名'),(500,572,'流水号')]
    body=[(5,25,'1'),(32,140,'2026-12-15 09:30'),(162,244,'跨行'),
          (265,311,'124.00'),(376,472,'模拟客户'),(504,568,'123')]
    table=bank_transaction_columns(words(0,header)+words(1,body))
    item,=incoming.parse(table)
    assert table['columns']==7 and item['amount']=='124.00' and item['serial']=='123'


@pytest.mark.parametrize('title, extra', [
    ('对方户名 备注', ['对方户名','备注']),
    ('对方户名 付款方备注', ['对方户名','付款方备注']),
    ('对方户名 转账附言', ['对方户名','转账附言']),
])
def test_merged_remark_header_keeps_original_column_and_bank_fields(title, extra):
    header=[(5,145,'交易时间'),(150,200,'收入'),(210,260,'支出'),(300,500,title)]
    body=[(5,145,'2026-12-15 09:10:11'),(156,195,'98.25'),(300,364,'测试客户'),(435,498,'第 2 期')]
    table=bank_transaction_columns(words(0,header)+words(1,body))
    assert [cell['text'] for cell in table['rows'][0]]==['交易时间','收入','支出',*extra]
    assert table['rows'][1][-1]['text']=='第 2 期'
    row,=incoming.parse(table)
    assert row['amount']=='98.25' and row['payer']=='测试客户'


def test_separate_remarks_from_summary_and_keep_serial_number():
    header=[(5,145,'交易时间'),(150,200,'收入'),(210,260,'支出'),(270,380,'对方户名'),
            (390,510,'摘要 备注'),(530,720,'附言 交易流水号')]
    body=[(5,145,'2026-12-15 09:10:11'),(156,195,'98.25'),(288,350,'测试客户'),
          (393,434,'转账'),(463,501,'费用'),(535,571,'附加说明'),(635,691,'1234567')]
    table=bank_transaction_columns(words(0,header)+words(1,body))
    assert [cell['text'] for cell in table['rows'][0][-4:]]==['摘要','备注','附言','交易流水号']
    assert [cell['text'] for cell in table['rows'][1][-4:]]==['转账','费用','附加说明','1234567']
    assert next(incoming.parse(table))['serial']=='1234567'


def test_sorted_remark_header_preserves_chinese_label():
    header=[(5,145,'交易时间'),(150,200,'收入'),(210,260,'支出'),(270,380,'对方户名'),
            (390,510,'→付款方备注 φ'),(525,605,'附 言：↓')]
    body=[(5,145,'2026-12-15 09:10:11'),(156,195,'98.25'),(288,350,'测试客户'),
          (393,434,'第一项'),(535,571,'第二项')]
    table=bank_transaction_columns(words(0,header)+words(1,body))
    assert [cell['text'] for cell in table['rows'][0][-2:]]==['付款方备注','附言']
    assert [cell['text'] for cell in table['rows'][1][-2:]]==['第一项','第二项']


def test_pingan_preserves_raw_lines_per_icon_without_altering_payment(monkeypatch):
    from types import SimpleNamespace
    import payment_screenshot_table as table
    image=SimpleNamespace(shape=(700,800))
    monkeypatch.setattr(table,'bag_icons',lambda _: [(20,140,40,40),(20,420,40,40)])
    data=[(8,10,140,35,'2026-12-10'),(8,50,140,69,'2026-12-16'),(160,51,200,71,'收入')]
    for top, name, suffix in [(140,'客户甲','备注：第一笔'),(420,'客户乙','附言：第二笔')]:
        data.extend([(80,top,270,top+25,name),(600,top,698,top+25,'+123.45'),
                     (80,top+42,230,top+60,'尾号 6789 跨行转账'),
                     (80,top+74,260,top+92,'12-15 14:30'),(320,top+74,450,top+92,suffix),
                     (80,top+215,178,top+240,name+'补充')])
    result=table.pingan_mobile(image,data)
    assert result['columns']==4 and len(result['rows'])==3
    for index,(name,suffix) in enumerate([('客户甲','备注：第一笔'),('客户乙','附言：第二笔')],1):
        assert result['rows'][index][0]['ocr_lines']==[
            [name,'+123.45'],['尾号 6789 跨行转账'],['12-15 14:30',suffix],[name+'补充']]
    first,second=incoming.parse(result)
    assert first['payer']=='客户甲' and second['payer']=='客户乙'
    assert first['at']==second['at']=='2026-12-15T14:30:00+08:00'
    assert first['counterparty']=='尾号6789' and first['amount']=='123.45'


def pingan_amount_table(monkeypatch, pieces, direction='收入'):
    from types import SimpleNamespace
    import payment_screenshot_table as table
    monkeypatch.setattr(table,'bag_icons',lambda _: [(20,140,40,40)])
    data=[(8,10,140,35,'2026-12-10'),(8,50,140,69,'2026-12-16'),(160,51,200,71,direction),
          (80,140,300,165,'测试户名'),(80,182,230,200,'尾号 6789'),(80,214,260,232,'12-15 14:30')]
    # 符号可能单独识别成词框，间距本身也可能超过原先的户名分隔阈值。
    data.extend((400+60*i,140,440+60*i,165,text) for i,text in enumerate(pieces))
    return table.pingan_mobile(SimpleNamespace(shape=(450,900)),data)


@pytest.mark.parametrize('pieces,shown,expected',[
    (['+¥2,310.0000'],'+¥2,310.0000','2310.00'),
    (['¥+1,234.5000'],'¥+1,234.5000','1234.50'),
    (['＋￥','２','，','３１０','．','００００'],'+¥2,310.0000','2310.00'),
    (['￥','＋','1,234.50'],'¥+1,234.50','1234.50'),
    (['+','¥','1,','234,','567.0900'],'+¥1,234,567.0900','1234567.09'),
])
def test_pingan_complete_currency_and_signed_income(monkeypatch,pieces,shown,expected):
    table=pingan_amount_table(monkeypatch,pieces,direction='人民币')
    assert not table['uncertain']
    assert table['rows'][1][3]['text']==shown
    row,=incoming.parse(table)
    assert row['payer']=='测试户名' and row['amount']==expected


@pytest.mark.parametrize('pieces,shown',[
    (['¥−','1,234.0000'],'¥−1,234.0000'),
    (['－','￥','２，３１０．００００'],'-¥2,310.0000'),
    (['￥','－','123.40'],'¥-123.40'),
    (['-','+','123.40'],'-+123.40'),
    (['+¥12,34,','567.00'],'+¥12,34,567.00'),
    (['+','12,34.00'],'+12,34.00'),
    (['¥+1,234.0050'],'¥+1,234.0050'),
    (['¥+0.0000'],'¥+0.0000'),
    (['+','12','34.00'],'+1234.00'),
])
def test_pingan_invalid_prefix_or_amount_cannot_be_posted(monkeypatch,pieces,shown):
    table=pingan_amount_table(monkeypatch,pieces)
    assert table['uncertain']==[2]
    assert table['rows'][1][3]['text']==shown
    row,=incoming.parse(table)
    assert row['payer']=='测试户名' and 'fingerprint' not in row


def test_pingan_direction_and_currency(monkeypatch):
    assert pingan_amount_table(monkeypatch,['￥１，２３４．５０００'])['uncertain']==[]
    assert pingan_amount_table(monkeypatch,['￥１，２３４．５０００'],'人民币')['uncertain']==[2]
    assert pingan_amount_table(monkeypatch,['¥+1,234.5000'],'支出')['uncertain']==[2]


def test_expense_and_uncertain_amount():
    assert not list(incoming.parse(bank_table([(221,331,'收入支出')],[(282,331,'19.00')])))
    for amounts in ([(238,293,'19.00')],[(213,276,'22'),(286,331,'19')]):
        item,=incoming.parse(bank_table([(221,331,'收入支出')],amounts))
        assert '收支' in item['reason'] and 'fingerprint' not in item


@pytest.mark.parametrize('label',['收入（USD）','累计收入','收入余额'])
def test_foreign_currency_and_totals_only_prompt_review(label):
    table=bank_table([(221,265,label),(282,331,'支出')],[(213,276,'500.00')])
    item,=incoming.parse(table)
    assert 'fingerprint' not in item and '收支' in item['reason']


def test_two_keyword_header_alone_is_enough_for_detection_but_not_posting():
    header=words(0,[(10,140,'交易时间↑'),(160,240,'收入金额（人民币元）')])
    body=words(1,[(10,140,'2026-12-15 09:00'),(170,226,'500.00')])
    table=bank_transaction_columns(header+body)
    assert table['columns']==2
    item,=incoming.parse(table)
    assert item['reason'] and 'fingerprint' not in item


def test_old_merged_and_non_bank():
    def table(header,row):
        return {'rows':[[{'text':v} for v in values] for values in [header,row]]}
    old=table(['↓本次交易时间','收入 ↑ 支出','对方户名:'],['2026-12-15','999','模拟客户'])
    assert incoming.needs_column_recovery(old)
    item,=incoming.parse(old)
    assert '收支' in item['reason'] and 'fingerprint' not in item
    other=table(['交易日期','贷方发生额（元）','对方户名'],['2026-12-15','999','模拟客户'])
    assert not incoming.needs_column_recovery(other)
    assert next(incoming.parse(other))['amount']=='999.00'
