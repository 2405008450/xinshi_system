"""对账单显示列：仅投影输出，不改变订单、金额和合计。"""
import json
from fastapi import HTTPException

COLUMNS=('sequence','received_date','project_name','language_pair','workload','unit_price','subtotal','remarks')
INFORMATION=('statement_number','billing_month','tax_label','issue_date','account_information')


def hidden_columns(value):
    if value is None:return []
    if isinstance(value,str):
        try:value=json.loads(value)
        except (ValueError,TypeError):raise HTTPException(422,'显示列设置格式不正确')
    allowed=COLUMNS+INFORMATION+('parent_unit_price',)
    if not isinstance(value,list) or len(value)>len(allowed) or any(key not in allowed for key in value):
        raise HTTPException(422,'显示列设置包含无效栏目')
    return list(dict.fromkeys(value))


def table_keys(data,show_unit,origin=False,customer_order=False):
    core = list(COLUMNS[:5])
    if data.get('student_statement'):
        core[2:3] = ['student_name','project_name','file_type_secondary']
    return (['origin_client'] if origin else [])+(['customer_order_no'] if customer_order else [])+core+(['unit_price'] if show_unit else [])+['subtotal']+(['sub_client'] if data.get('sub_client_display')=='column' else [])+['remarks']


def export_data(data):
    """价格说明仅展示折扣及折后金额，底稿和最终合计保持不变。"""
    hidden = hidden_columns(data.get('hidden_columns'))
    hide_prices = 'subtotal' in hidden
    return {**data, 'rows': [dict(row, hide_parent_rate=True)
                             if row.get('parent_rates') and 'parent_unit_price' in hidden else row
                             for row in data['rows']
                             if not row.get('price_summary') or
                             (not hide_prices and row['price_summary'] in ('discount', 'discounted'))]}


def format_price_summaries(sheet,data,keys):
    """在可见列重排后写入汇总标签，固定收费或隐藏单价时仍与小计对齐。"""
    from openpyxl.styles import Alignment, Font
    from project_export_excel import _safe_text
    hidden=set(hidden_columns(data.get('hidden_columns')))
    if 'subtotal' in hidden:
        return
    column=[key for key in keys if key not in hidden].index('subtotal')+1
    for number,row in enumerate(data['rows'],6):
        if not row.get('price_summary'):
            continue
        amount=sheet.cell(number,column)
        label=sheet.cell(number,1)
        text=row['price_label']
        if column>2:
            sheet.merge_cells(start_row=number,end_row=number,start_column=1,end_column=column-1)
        label.value=_safe_text(text if column>1 else f'{text}    {amount.value}')
        for cell in (label,amount):
            cell.font=Font(name='微软雅黑',size=10)
            cell.alignment=Alignment(horizontal='right',vertical='center',indent=1,shrink_to_fit=True)


def project_excel(sheet,data,keys,total_row):
    """重建可见列，导出文件中不保留被隐藏的项目明细。"""
    from copy import copy
    from io import BytesIO
    from openpyxl.styles import Alignment,Border,Font,Side
    from openpyxl.drawing.image import Image
    from openpyxl.utils import get_column_letter
    from openpyxl.utils.cell import coordinate_from_string
    from customer_statements import statement_customer_label,statement_title,tax_label,statement_money
    from statement_presentation import billing_label,field_visible
    from project_export_excel import _safe_text
    hidden=set(hidden_columns(data.get('hidden_columns')))&set(keys)
    if not hidden:return
    source_total=total_row
    selected=[index+1 for index,key in enumerate(keys) if key not in hidden]
    count=max(1,len(selected));book=sheet.parent;title=sheet.title
    target=book.create_sheet(index=book.index(sheet))
    target.sheet_view.showGridLines=False
    for destination,source in enumerate(selected,1):
        for row in range(5,total_row):
            original=sheet.cell(row,source);cell=target.cell(row,destination,original.value)
            cell._style=copy(original._style)
    if selected:
        for merged in sheet.merged_cells.ranges:
            if merged.min_row>=6 and merged.max_row<total_row and merged.min_col==merged.max_col and merged.min_col in selected:
                column=selected.index(merged.min_col)+1
                target.merge_cells(start_row=merged.min_row,end_row=merged.max_row,start_column=column,end_column=column)
    for row in range(1,total_row+1):target.row_dimensions[row]=copy(sheet.row_dimensions[row])
    for row,text,size in [(1,data['company'],15),(2,statement_title(data),16.5)]:
        target.cell(row,1,_safe_text(text));target.merge_cells(start_row=row,end_row=row,start_column=1,end_column=count)
        target.cell(row,1).font=Font(name='微软雅黑',size=size,bold=True)
        target.cell(row,1).alignment=Alignment(horizontal='center',vertical='center',wrap_text=True)
    billing=billing_label(data)
    split=max(1,count//2)
    target['A3']=_safe_text(statement_customer_label(data)+(('\n'+billing) if count==1 else ''))
    target.merge_cells(start_row=3,end_row=3,start_column=1,end_column=split)
    if count>1:
        target.cell(3,split+1,_safe_text(billing));target.merge_cells(start_row=3,end_row=3,start_column=split+1,end_column=count)
        target.cell(3,split+1).alignment=Alignment(horizontal='right',vertical='center',wrap_text=True)
    target['A3'].alignment=Alignment(horizontal='left',vertical='center',wrap_text=True)
    target['A3'].font=Font(name='微软雅黑',size=10)
    if count>1:target.cell(3,split+1).font=Font(name='微软雅黑',size=10)
    target.row_dimensions[3].height=max(40,sheet.row_dimensions[3].height or 0)
    if data.get('statement_number') and field_visible(data,'statement_number'):
        target['A4']=_safe_text('对账单编号：'+data['statement_number']);target.merge_cells(start_row=4,end_row=4,start_column=1,end_column=count)
        target['A4'].alignment=Alignment(horizontal='right',wrap_text=True)
    if not selected:total_row=6
    target.cell(total_row,1,('账单日期：'+(data.get('issue_date') or '-')) if field_visible(data,'issue_date') else '')
    target.cell(total_row,1).font=Font(name='微软雅黑',size=9,color='64748B')
    target.cell(total_row,1).alignment=Alignment(horizontal='left',vertical='center',wrap_text=True)
    amount='\n'.join(f'{code} {statement_money(value,data.get("total_decimals",data.get("amount_decimals",2)))}' for code,value in data['totals'].items()) or '-'
    label='合计（已登记金额）' if data['pending'] else '合计'
    if count>=3:
        target.merge_cells(start_row=total_row,end_row=total_row,start_column=1,end_column=count-2)
        target.cell(total_row,count-1,label).alignment=Alignment(horizontal='right',vertical='center')
        target.cell(total_row,count-1).font=Font(name='微软雅黑',bold=True)
    elif count==2:target.cell(total_row,1).value+='\n'+label
    else:
        total_row+=1;amount=label+'：'+amount
    cell=target.cell(total_row,count,amount);cell.font=Font(name='微软雅黑',size=10,bold=True)
    cell.alignment=Alignment(horizontal='center',vertical='center',wrap_text=True)
    side=Side(style='thin',color='777777');cell.border=Border(left=side,right=side,top=side,bottom=side)
    target.row_dimensions[total_row].height=max(45,len(data['totals'])*20)
    # 账户资料和待补说明沿用原文，排在新的合计行之后。
    for row in range((source_total or sheet.max_row)+1,sheet.max_row+1):
        value=sheet.cell(row,1).value
        target.append([value]);number=target.max_row
        target.merge_cells(start_row=number,end_row=number,start_column=1,end_column=count)
        target.cell(number,1)._style=copy(sheet.cell(row,1)._style)
        target.row_dimensions[number].height=sheet.row_dimensions[row].height
    widths=[sheet.column_dimensions[get_column_letter(column)].width for column in selected] or [100]
    scale=max(1,180/sum(widths))
    for column,width in enumerate(widths,1):target.column_dimensions[get_column_letter(column)].width=width*scale
    for original in sheet._images:
        from openpyxl.drawing.spreadsheet_drawing import AnchorMarker,OneCellAnchor
        from openpyxl.drawing.xdr import XDRPositiveSize2D
        from openpyxl.utils.units import pixels_to_EMU
        image=Image(BytesIO(original._data()));image.width=original.width;image.height=original.height
        _,row=coordinate_from_string(original.anchor)
        if row==1:
            offset=max(0,widths[-1]*scale*7+5-image.width)
            image.anchor=OneCellAnchor(_from=AnchorMarker(col=count-1,row=0,colOff=pixels_to_EMU(offset)),ext=XDRPositiveSize2D(pixels_to_EMU(image.width),pixels_to_EMU(image.height)))
            target.add_image(image)
        elif row>source_total:target.add_image(image,f'A{total_row+row-source_total}')
        else:target.add_image(image,f'{get_column_letter(max(1,count//2))}{max(5,total_row-1)}')
    target.sheet_properties.pageSetUpPr=copy(sheet.sheet_properties.pageSetUpPr)
    target.page_setup=copy(sheet.page_setup);target.print_title_rows='1:5';target.print_options.horizontalCentered=True
    book.remove(sheet);target.title=title
