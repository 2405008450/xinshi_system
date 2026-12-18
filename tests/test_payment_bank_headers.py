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


def gridded_bank(rows, split=True, merged_header=False):
    """收入列比支出列宽，实际分隔线在表头文字中点的右侧。"""
    import numpy as np
    xs=[8,188,252,360,412,552,744,842,923,1000]
    ys=[8+40*i for i in range(len(rows)+2)]
    image=np.full((ys[-1]+8,1008,3),255,dtype=np.uint8)
    for x in xs:
        if x!=360 or split:
            image[ys[0]:ys[-1]+1,x]=0
    for y in ys:
        image[y,xs[0]:xs[-1]+1]=0
    money_header=[(280,408,'收入 φ 支出')] if merged_header else [(270,312,'收入'),(367,403,'支出')]
    header=[(46,125,'交易时间'),(199,243,'币种'),*money_header,(442,516,'对方账号'),
            (613,686,'对方户名'),(775,807,'余额'),(863,897,'摘要'),(943,977,'备注')]
    words=[(l,18,r,37,text) for l,r,text in header]
    for i,values in enumerate(rows):
        body=[(17,178,'2026-12-15 17:21:28'),(195,243,'人民币'),*values,
              (419,541,'123456789'),(580,707,'模拟客户'),(757,825,'99,999.00')]
        words.extend((l,58+40*i,r,77+40*i,text) for l,r,text in body)
    return words,image


@pytest.mark.parametrize('merged_header',[True,False])
def test_real_grid_resolves_right_aligned_income_and_dash(merged_header):
    rows=[[(281,355,'6,542.19'),(382,391,'-')],[(292,356,'1,246.40'),(382,391,'-')]]
    data,image=gridded_bank(rows,merged_header=merged_header)
    assert bank_transaction_columns(data)['uncertain']==[2,3]
    table=bank_transaction_columns(data,image=image)
    assert table['uncertain']==[]
    entries=list(incoming.parse(table))
    assert [e['amount'] for e in entries]==['6542.19','1246.40']
    assert all(e['at']=='2026-12-15T17:21:28+08:00' for e in entries)


def test_physical_boundary_does_not_clear_real_ambiguity_or_book_debits():
    data,image=gridded_bank([[(300,373,'6,542.19')],[(281,355,'99.00'),(366,407,'19.00')],
                             [(363,408,'88.00')],[(280,316,'9.00'),(352,370,'-')]])
    table=bank_transaction_columns(data,image=image)
    assert table['uncertain']==[2,5]
    entries=list(incoming.parse(table))
    assert [e['line'] for e in entries]==[2,3,5]
    assert all('收支' in e['reason'] and 'fingerprint' not in e for e in entries)


def test_missing_physical_border_preserves_unresolved_amount():
    data,image=gridded_bank([[(281,355,'6,542.19'),(382,391,'-')]],split=False)
    result=bank_transaction_columns(data,image=image)
    assert result['uncertain']==[2]
    assert 'fingerprint' not in next(incoming.parse(result))


@pytest.mark.parametrize('case',['open','broken','absent','drift','single','cross'])
def test_guangfa_open_bottom_requires_stable_columns_and_continuous_vertical_lines(case):
    income=[(281,355,'6,542.19'),(382,391,'-')]
    last=[(300,373,'122.19')] if case=='cross' else income
    data,image=gridded_bank([income]*(1 if case=='single' else 2)+[last])
    top=image.shape[0]-48
    image[top+40:]=255
    # 最后一行使用接近网银原图的浅色竖线。
    for x in (252,360,412):
        image[top+1:top+40,x]=214
    if case=='broken':
        image[top+12:top+26,360]=255
    if case=='absent':
        image[top+1:,360]=255
    if case=='drift':
        image[49:88,360]=255
        image[49:88,369]=0
    result=bank_transaction_columns(data,image=image)
    last_line=len(result['rows'])
    entry=list(incoming.parse(result))[-1]
    if case=='open':
        assert not result['uncertain']
        assert entry['amount']=='6542.19' and entry['at']=='2026-12-15T17:21:28+08:00'
    else:
        assert last_line in result['uncertain']
        assert 'fingerprint' not in entry


def test_guangfa_real_income_boundary_is_shared_with_payer_reread(monkeypatch):
    """按九列表的实际列宽模拟两行，排序图标与表头中点均不能代替真实竖线。"""
    import numpy as np
    import payment_screenshot_table as module
    image=np.full((505,1550,3),255,dtype=np.uint8)
    for x in (8,242,331,455,539,817,1090,1240,1380,1540):
        image[310:496,x:x+2]=0
    for y in (310,371,433,494):
        image[y:y+2,8:1542]=0
    header=[(64,164,'交易时间'),(248,331,'币种'),(354,415,'收入'),(427,452,'€'),(458,535,'支出'),
            (635,734,'对方账号'),(887,993,'对方户名'),(1133,1187,'余额'),(1271,1333,'摘要'),(1427,1501,'备注')]
    data=[(l,326,r,358,text) for l,r,text in header]
    for y,l,r,text in [(385,351,443,'6,542.19'),(446,353,444,'1,246.40')]:
        data.extend([(12,y,236,y+31,'2026-12-15 17:21:28'),(245,y-1,327,y+34,'人民币'),
                     (l,y,r,y+31,text),(522,y+16,528,y+21,'-'),(588,y,769,y+31,'123456789'),
                     (901,y,1018,y+31,'模拟客户'),(1120,y,1217,y+31,'9,818.99')])
    assert bank_transaction_columns(data)['uncertain']==[2,3]
    closed=module._closed_cells
    calls=[]
    def detect(source,height):
        calls.append(height)
        return closed(source,height)
    monkeypatch.setattr(module,'_closed_cells',detect)
    result=bank_transaction_columns(data,image,lambda crops: [dict(rec_text='模拟客户',rec_score=.99) for _ in crops])
    assert len(calls)==1
    assert not result['uncertain']
    assert [r['amount'] for r in incoming.parse(result)]==['6542.19','1246.40']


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
