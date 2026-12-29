"""对账单文件导出：中文字体嵌入、固定业务排版，不包含浏览器页眉页脚。"""
import base64
import re
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape


@lru_cache(maxsize=1)
def chinese_font():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    for path,bold_path in (
        ('C:/Windows/Fonts/msyh.ttc','C:/Windows/Fonts/msyhbd.ttc'),
        ('C:/Windows/Fonts/simsun.ttc',None),
        ('/usr/share/fonts/truetype/arphic/uming.ttc',None),
        ('/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',None),
    ):
        if Path(path).is_file():
            try:
                pdfmetrics.registerFont(TTFont('StatementChinese',path))
            except Exception:
                continue
            bold='StatementChinese'
            if bold_path and Path(bold_path).is_file():
                try:
                    pdfmetrics.registerFont(TTFont('StatementChineseBold',bold_path))
                    bold='StatementChineseBold'
                except Exception:
                    pass
            pdfmetrics.registerFontFamily('StatementChinese',normal='StatementChinese',bold=bold)
            return 'StatementChinese'
    pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))
    return 'STSong-Light'


def paginated_tables(cells, widths, shared_spans, date_column, first_height, page_height,trailing_columns=2,shared_columns=None,single_footer=False,column_spans=None,*,price_rows=None,amount_column=0):
    """先按完整数据行分组，再为各页单独建立表头及页内合并单元格。"""
    from reportlab.lib import colors
    from reportlab.platypus import LongTable, TableStyle

    rows = cells[1:-1]
    price_rows = price_rows or {}
    columns = shared_columns if shared_columns is not None else (date_column, date_column + 1, date_column + 3)
    ranges = {column:shared_spans for column in columns}
    ranges.update(column_spans or {})

    def build(start, end):
        include_total = end == len(rows)
        page_cells = [list(cells[0])] + [list(row) for row in rows[start:end]]
        commands = [
            ('GRID', (0, 0), (-1, -2 if include_total else -1), .5, colors.HexColor('#888888')),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 7),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
            ('LEFTPADDING', (date_column, 0), (date_column, -1), 2),
            ('RIGHTPADDING', (date_column, 0), (date_column, -1), 2),
        ]
        for column, spans in ranges.items():
            for first, last in spans:
                left, right = max(first, start), min(last, end - 1)
                if left > right:
                    continue
                page_cells[left - start + 1][column] = rows[first][column]
                if right > left:
                    commands.append(('SPAN', (column, left - start + 1), (column, right - start + 1)))
        if price_rows and amount_column>1:
            for index in range(start,end):
                if index in price_rows:
                    page_row=index-start+1
                    commands.append(('SPAN',(0,page_row),(amount_column-1,page_row)))
        if include_total:
            page_cells.append(list(cells[-1]))
            if single_footer:
                commands.extend([('SPAN',(0,-1),(-1,-1)),('LEFTPADDING',(0,-1),(-1,-1),0),('RIGHTPADDING',(0,-1),(-1,-1),0),('TOPPADDING',(0,-1),(-1,-1),0),('BOTTOMPADDING',(0,-1),(-1,-1),0)])
            else:
                commands.extend([('SPAN', (0, -1), (-(trailing_columns+1), -1)), ('SPAN', (-trailing_columns, -1), (-1, -1))])
                commands.extend([
                ('LINEAFTER', (-(trailing_columns+1), -1), (-(trailing_columns+1), -1), .5, colors.HexColor('#888888')),
                ('LINEAFTER', (-1, -1), (-1, -1), .5, colors.HexColor('#888888')),
                ('LINEBELOW', (-trailing_columns, -1), (-1, -1), .5, colors.HexColor('#888888')),
                ])
        table = LongTable(page_cells, colWidths=widths, repeatRows=1, splitInRow=0)
        table.setStyle(TableStyle(commands))
        return table

    start = 0
    available = first_height
    if not rows:
        yield build(0, 0)
        return
    while start < len(rows):
        chosen = None
        discount_break = None
        end = start
        for candidate_end in range(start + 1, len(rows) + 1):
            candidate = build(start, candidate_end)
            height = candidate.wrap(sum(widths), available)[1]
            if height > available and (chosen or not discount_break or height > page_height):
                break
            # 价格汇总与上方最后一条明细放在同一页。大量子单各有折扣时保留备用分页点。
            if candidate_end in price_rows:
                if height<=available and price_rows[candidate_end]==price_rows.get(candidate_end-1)=='discount':
                    discount_break = candidate,candidate_end
                continue
            if height>available:
                # 当前页不够，但下一整页能容纳所有折扣，优先保持整组。
                discount_break=None
                break
            chosen, end = candidate, candidate_end
        if chosen is None:
            if available < page_height and not discount_break:
                # 第一页抬头占用较多空间时，将表格完整移到下一页。
                yield None
                available = page_height
                continue
            if discount_break:
                chosen,end=discount_break
            else:
                # 单行超过整页时由 ReportLab 拆分内容，普通订单始终整行分页。
                chosen = build(start, start + 1)
                chosen.splitInRow = 1
                end = start + 1
        yield chosen
        start = end
        available = page_height


def pdf_bytes(statements):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle, PageBreak, Flowable, KeepTogether, Image as ReportImage
    from customer_statements import (
        is_fixed_statement_row, statement_amount, statement_has_unit_column, statement_shared_cell_spans,
        statement_customer_label, statement_title, statement_unit_amount, statement_money, tax_label,
    )
    from statement_columns import export_data,hidden_columns,table_keys
    output=BytesIO();font=chinese_font()
    bold_font='StatementChineseBold' if font=='StatementChinese' and 'StatementChineseBold' in pdfmetrics.getRegisteredFontNames() else font
    class StatementCanvas(Canvas):
        def beginText(self,*args,**kwargs):
            text=super().beginText(*args,**kwargs)
            if getattr(self,'statement_bold_fallback',False):text.setTextRenderMode(2)
            return text
    class StatementParagraph(Paragraph):
        def draw(self):
            if not getattr(self.style,'statement_bold_fallback',False):return super().draw()
            canvas=self.canv
            previous=getattr(canvas,'statement_bold_fallback',False)
            canvas.saveState()
            canvas.statement_bold_fallback=True
            canvas.setLineWidth(self.style.fontSize*.025)
            canvas.setStrokeColor(self.style.textColor)
            try:return super().draw()
            finally:
                canvas.statement_bold_fallback=previous
                canvas.restoreState()
    document=SimpleDocTemplate(output,pagesize=landscape(A4),leftMargin=14*mm,rightMargin=14*mm,topMargin=14*mm,bottomMargin=14*mm,title='客户对账单',author='信实翻译')
    styles={key:ParagraphStyle(key,fontName=font,fontSize=size,leading=size*1.45,alignment=alignment,wordWrap='CJK') for key,size,alignment in [('cell',9,TA_CENTER),('date',8,TA_CENTER),('company',15,TA_CENTER),('title',16.5,TA_CENTER),('text',10,TA_LEFT),('footer',8,TA_LEFT),('right',10,TA_RIGHT),('heading',9,TA_CENTER),('total',9,TA_CENTER),('total_label',9,TA_RIGHT),('account',11.25,TA_LEFT),('pending',9,TA_LEFT)]}
    for key in ('company','title','heading','total','total_label','account'):
        styles[key].fontName=bold_font
        # 云端没有独立中文粗体时，用填充加描边保留字重和可检索文本。
        styles[key].statement_bold_fallback=bold_font==font
    styles['footer'].textColor=colors.HexColor('#64748b')
    styles['price']=ParagraphStyle('price',parent=styles['cell'],alignment=TA_RIGHT)
    styles['pending'].textColor=colors.HexColor('#a54a21')
    def paragraph(value,style='cell'):
        return StatementParagraph(escape(str(value if value is not None else '')).replace('\n','<br/>'),styles[style])
    class Stamp(Flowable):
        def __init__(self,image):Flowable.__init__(self);self.image=image;self.width=document.width;self.height=0
        def draw(self):
            self.canv.drawImage(ImageReader(self.image),document.width*.44,-8,width=34*mm,height=34*mm,mask='auto')
    story=[]
    for index,data in enumerate(statements):
        data=export_data(data)
        if index:story.append(PageBreak())
        intro_start = len(story)
        heading=paragraph(data['company'],'company')
        if data.get('logo_image'):
            logo=ReportImage(BytesIO(base64.b64decode(data['logo_image'].split(',',1)[1])))
            ratio=min(36*mm/logo.imageWidth,14*mm/logo.imageHeight);logo.drawWidth=logo.imageWidth*ratio;logo.drawHeight=logo.imageHeight*ratio
            heading=LongTable([['',heading,logo]],colWidths=[40*mm,document.width-80*mm,40*mm],style=TableStyle([('VALIGN',(0,0),(-1,-1),'MIDDLE'),('ALIGN',(2,0),(2,0),'RIGHT'),('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),0)]))
        story.extend([heading,Spacer(1,4*mm),paragraph(statement_title(data),'title'),Spacer(1,6*mm)])
        from statement_presentation import billing_label,field_visible
        billing=billing_label(data)
        if data.get('statement_number') and field_visible(data,'statement_number'):
            billing=f"对账单编号：{data['statement_number']}\n"+billing
        customer_label=statement_customer_label(data)
        customer_width=min(document.width*.45,max(document.width*.28,max((pdfmetrics.stringWidth(line,font,10) for line in customer_label.splitlines()),default=0)+12))
        meta=LongTable([[paragraph(customer_label,'text'),paragraph(billing,'right')]],colWidths=[customer_width,document.width-customer_width])
        meta.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'BOTTOM'),('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),0)]));story.extend([meta,Spacer(1,3*mm)])
        customer_order=any(str(row.get('customer_order_no') or '').strip() for row in data['rows'])
        origin=any(row.get('origin_client_id') or row.get('origin_client_name') for row in data['rows'])
        decimals=data.get('total_decimals',data.get('amount_decimals',2))
        unit_decimals=data.get('unit_price_decimals',4)
        subtotal_decimals=data.get('subtotal_decimals',data.get('amount_decimals',2))
        show_unit = statement_has_unit_column(data['rows'])
        mixed_tax = field_visible(data,'tax_label') and '按项目' in tax_label(data)
        show_sub=data.get('sub_client_display')=='column'
        trailing_columns=3 if show_sub else 2
        from statement_row_presentation import workload_heading,workload_text,received_date_text,project_name_text
        headings=(['原客户'] if origin else [])+(['客户单号'] if customer_order else [])+['序号','需求日期' if data.get('module') in ('annotation','recruitment','development') else '来稿日期','职位名称' if data.get('module')=='recruitment' else '项目名称','翻译方向',workload_heading(data)]
        if data.get('module') == 'interpretation':
            offset = int(origin) + int(customer_order) + 1
            headings[offset:offset + 3] = ['订单日期', '项目名称', '口译方向']
        elif data.get('module') in ('annotation','recruitment','development'):
            headings[int(origin)+int(customer_order)+3]={'annotation':'收费类型','recruitment':'职位／服务费类型', 'development': '服务内容'}[data['module']]
        headings += (['单价','小计'] if show_unit else ['固定价格']) + (['子客户名称'] if show_sub else []) + ['备注']
        weights=([24] if origin else [])+([24] if customer_order else [])+[8,24,35.7,17.6,29.7]+([30] if show_unit else [])+[22]+([24] if show_sub else [])+[34]
        student = data.get('student_statement', False)
        project_column = int(origin) + int(customer_order) + 2
        if student:
            headings[project_column:project_column+1]=['学生姓名','项目名称','文件类型']
            weights[project_column:project_column+1]=[16,35.7,22]
        cells=[[paragraph(label,'heading') for label in headings]]
        row_number=0
        price_rows={}
        for position,row in enumerate(data['rows']):
            if row.get('price_summary'):
                price_rows[position]=row['price_summary']
                cells.append(['']*len(headings))
                continue
            row_number+=1
            basis=re.sub(r'[（(]每1(?:\.0+)?计价[）)]','',row.get('basis') or '')
            unit=statement_unit_amount(row,mixed_tax,unit_decimals,student=student)
            fixed = is_fixed_statement_row(row)
            remark=('汇总参考，不重复计入合计。' if row.get('counted_in_total') is False and not row.get('direction_parent_summary') and not row.get('price_detail') else '')+(row.get('remarks') or '')
            values=([row.get('origin_client_name') or data['client_name']] if origin else [])+([row.get('customer_order_no') or ''] if customer_order else [])+[row_number,received_date_text(row),project_name_text(row),row['language_pair'],workload_text(row,data)]
            if student:
                values[project_column:project_column+1]=[row.get('student_name',''),project_name_text(row),row.get('file_type_secondary','')]
            if show_unit:
                values.append('' if fixed or row.get('direction_parent_summary') else unit)
            values.extend([statement_amount(row,mixed_tax,subtotal_decimals,student=student)]+([row.get('sub_client_name') or ''] if show_sub else [])+[remark])
            cells.append([paragraph(value,'date' if column==int(origin)+int(customer_order)+1 else 'cell') for column,value in enumerate(values)])
        hidden=set(hidden_columns(data.get('hidden_columns')))&set(table_keys(data,show_unit,origin,customer_order))
        keys=table_keys(data,show_unit,origin,customer_order)
        if student:
            from statement_row_presentation import student_spans, student_widths
            weights=student_widths(data['rows'],keys,weights)
        if hidden:
            indexes=[index for index,key in enumerate(keys) if key not in hidden]
            keys=[keys[index] for index in indexes];weights=[weights[index] for index in indexes]
            headings=[headings[index] for index in indexes]
            cells=[[row[index] for index in indexes] for row in cells]
        column_spans = {}
        if student:
            column_spans = {keys.index(key):list(student_spans(data['rows'],key))
                            for key in ('received_date','student_name') if key in keys}
            if 'language_pair' in keys:
                column=keys.index('language_pair')
                available=document.width*weights[column]/sum(weights)-12
                for row, cells_row in zip(data['rows'],cells[1:]):
                    if row.get('price_summary') or row.get('parent_rates'):
                        continue
                    direction=' '.join((row.get('language_pair') or '').splitlines())
                    size=9
                    while True:
                        style=ParagraphStyle('direction',parent=styles['cell'],fontSize=size,leading=size*1.45)
                        line=StatementParagraph(escape(direction),style)
                        if line.wrap(available,1000)[1] <= style.leading*2 or size <= 1:
                            break
                        size *= .9
                    cells_row[column]=line
        amount_column=keys.index('subtotal') if price_rows else 0
        for position in price_rows:
            row=data['rows'][position]
            amount=statement_amount(row,decimals=subtotal_decimals,student=student)
            label=row['price_label']
            if amount_column:
                cells[position+1][0]=paragraph(label,'price')
            else:
                amount=f'{label}　{amount}'
            cells[position+1][amount_column]=paragraph(amount,'price')
        label_width=document.width*sum(weights[:-trailing_columns])/sum(weights)-12 if not hidden else document.width*.7
        issue_label=('账单日期：'+(data.get('issue_date') or '—')) if field_visible(data,'issue_date') else ''
        summary=LongTable([[paragraph(issue_label,'footer'),paragraph('合计（已登记金额）' if data['pending'] else '合计','total_label')]],colWidths=[label_width*.6,label_width*.4])
        summary.setStyle(TableStyle([('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),0),('TOPPADDING',(0,0),(-1,-1),0),('BOTTOMPADDING',(0,0),(-1,-1),0)]))
        amount=paragraph('\n'.join(f'{key} {statement_money(value,decimals)}' for key,value in data['totals'].items()),'total')
        if hidden:
            summary=LongTable([[paragraph(issue_label,'footer'),paragraph('合计（已登记金额）' if data['pending'] else '合计','total_label'),amount]],colWidths=[document.width*.5,document.width*.2,document.width*.3])
            summary.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'MIDDLE'),('BOX',(-1,0),(-1,0),.5,colors.HexColor('#888888')),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]))
            cells.append([summary]+['']*max(0,len(headings)-1))
        else:cells.append([summary]+['']*(len(headings)-trailing_columns-1)+[amount]+['']*(trailing_columns-1))
        date_column=keys.index('received_date') if 'received_date' in keys else 0
        page_height = document.height - 12
        intro_height = sum(item.wrap(document.width, document.height)[1]
                           + item.getSpaceBefore() + item.getSpaceAfter() for item in story[intro_start:])
        pages = paginated_tables(
            cells, [document.width*weight/sum(weights) for weight in weights],
            list(statement_shared_cell_spans(data['rows'])), date_column,
            page_height - intro_height, page_height,trailing_columns,
            shared_columns=[keys.index(key) for key in ('received_date','student_name','project_name','file_type_secondary','workload') if key in keys] if hidden or student else None,single_footer=bool(hidden),column_spans=column_spans,
            price_rows=price_rows,amount_column=amount_column,
        ) if headings else [summary]
        table_page_started = False
        for table in pages:
            if table is None:
                story.append(PageBreak())
                continue
            if table_page_started:
                story.append(PageBreak())
            story.append(table)
            table_page_started = True
        if data.get('stamp_image'):
            story.append(Stamp(BytesIO(base64.b64decode(data['stamp_image'].split(',',1)[1]))))
        from statement_collection_accounts import account_view,uses_personal
        if (uses_personal(data) or data.get('private_settings_available',True)) and field_visible(data,'account_information'):
            account=[Spacer(1,8*mm),paragraph('收款账户信息','account')]
            details=account_view(data)
            if details['kind']=='bank':
                for label,key in [('开户行','bank_name'),('账户名','account_name'),('账号','account_number')]:account.extend([Spacer(1,2*mm),paragraph(label+'：'+(details.get(key) or ''),'text')])
            elif details['kind']=='wallet':
                account.extend([paragraph(details['name'],'text'),Spacer(1,2*mm)])
                image=ReportImage(BytesIO(base64.b64decode(details['image'].split(',',1)[1])));scale=min(50*mm/image.imageWidth,50*mm/image.imageHeight);image.drawWidth=image.imageWidth*scale;image.drawHeight=image.imageHeight*scale;image.hAlign='LEFT';account.append(image)
            elif details['kind']=='cash':account.append(paragraph('收款方式：现金','text'))
            else:
                notice=ParagraphStyle('personal-account-notice',parent=styles['text'],textColor=colors.red);account.append(StatementParagraph('请选择个人收款信息',notice))
            story.append(KeepTogether(account))
        if data.get('settlement_mode_notices'):
            notice_style=ParagraphStyle('settlement-mode-notice',parent=styles['text'],textColor=colors.HexColor('#dc2626'))
            for notice in data['settlement_mode_notices']:story.extend([Spacer(1,3*mm),StatementParagraph(escape(notice['message']),notice_style)])
        if data['pending']:story.extend([Spacer(1,3*mm),paragraph('待补资料：'+'；'.join(data['pending']),'pending')])
    document.build(story,canvasmaker=StatementCanvas)
    return output.getvalue()
