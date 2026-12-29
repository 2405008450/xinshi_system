"""单据局部日期调整及工作量显示；不修改源项目。"""
from datetime import date
import re
from fastapi import HTTPException

WORKLOAD_MODES={'all','quantity','basis','hidden'}


def validate_date_change(row,fields,module=None):
    label={'annotation':'需求日期','recruitment':'需求日期', 'development': '需求日期','interpretation':'订单日期'}.get(module,'来稿日期')
    if 'received_date' in fields and fields['received_date']:
        value=fields['received_date']
        try:
            if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):raise ValueError()
            date.fromisoformat(value)
        except ValueError:raise HTTPException(422,label+'格式应为YYYY-MM-DD，且为有效日期')
    changed='received_date' in fields and (fields['received_date'] or '')!=(row.get('received_date') or '')
    reason=fields.get('received_date_reason',row.get('received_date_reason',''))
    if not isinstance(reason,str) or len(reason)>500:raise HTTPException(422,label+'调整事由最多500字')
    if (changed or row.get('received_date_reason')) and not reason.strip():raise HTTPException(422,'调整'+label+'必须填写事由，事由将显示在对账单中')
    if 'received_date_reason' in fields:fields['received_date_reason']=reason.strip()


def workload_heading(data):
    if data.get('module')=='recruitment':return '入职人数／计价方式'
    return {'all':'工作量（计价方式）','quantity':'工作量','basis':'计价方式','hidden':'工作量'}.get(data.get('workload_display','all'),'工作量（计价方式）')


def workload_text(row,data):
    mode=data.get('workload_display','all')
    quantity=str(row['quantity']) if row.get('quantity') is not None else ''
    if quantity and data.get('student_statement') and row.get('workload_unit'):
        unit=row['workload_unit']
        quantity = '字数：'+quantity if unit=='字数' else quantity+unit
    basis=re.sub(r'[（(]每1(?:\.0+)?计价[）)]','',row.get('basis') or '')
    return '\n'.join(value for value in [quantity if mode in ('all','quantity') else '',basis if mode in ('all','basis') else ''] if value)


def received_date_text(row):
    return (row.get('received_date') or '-')+ ('\n调整事由：'+row['received_date_reason'] if row.get('received_date_reason') else '')


def project_name_text(row):
    split = row.get('page_split') or {}
    if split.get('role') in ('source', 'child'):
        return f"{row['project_name']}\n{row['order_no']} · {split['label']}"
    return row['project_name']


def student_spans(rows, key):
    # 不跨过空值或不同的日期调整事由，避免覆盖说明。
    start = 0
    previous = None
    for index, row in enumerate(rows):
        value = (row.get(key) or '').strip()
        current = (value, row.get('received_date_reason') or '' if key == 'received_date' else '')
        if value and current == previous:
            continue
        if index - start > 1:
            yield start, index - 1
        start, previous = index, current
    if len(rows) - start > 1:
        yield start, len(rows) - 1


def student_widths(rows, keys, widths):
    from unicodedata import east_asian_width
    def length(row):
        return sum(2 if east_asian_width(c) in 'WFA' else 1 for c in (row.get('language_pair') or ''))
    longest = max(map(length, rows), default=0)
    sizes = {'unit_price':20, 'subtotal':22*2/3, 'remarks':34*2/3,
             'language_pair':max(20, min(46, longest + 3))}
    return [sizes.get(key, width) for key, width in zip(keys, widths, strict=True)]
