"""对账单 PDF 几何位置与无粗体字体环境的回归，不读取真实业务数据。"""
from io import BytesIO

import pytest
from pypdf import PdfReader
from pypdf.generic import ContentStream
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont

import statement_pdf
from tests.test_statement_branding_presentation import paper


@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
@pytest.mark.parametrize('with_logo',[False,True])
def test_company_and_title_share_page_center_with_or_without_logo(module,with_logo):
    data=paper();data['module']=module
    if not with_logo:data.pop('logo_image')
    reader=PdfReader(BytesIO(statement_pdf.pdf_bytes([data])))
    page=reader.pages[0];positions={}
    def visit(text,cm,tm,font,size):
        if text.strip() in (data['company'],'对账单'):
            positions[text.strip()]=(cm[0]*tm[4]+cm[2]*tm[5]+cm[4],size)
    page.extract_text(visitor_text=visit)
    font=statement_pdf.chinese_font()
    bold='StatementChineseBold' if font=='StatementChinese' and 'StatementChineseBold' in pdfmetrics.getRegisteredFontNames() else font
    for label in (data['company'],'对账单'):
        left,size=positions[label]
        center=left+pdfmetrics.stringWidth(label,bold,size)/2
        assert abs(center-float(page.mediabox.width)/2)<.1


def test_missing_cjk_bold_font_still_boldens_headings_and_totals(monkeypatch):
    pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))
    monkeypatch.setattr(statement_pdf,'chinese_font',lambda:'STSong-Light')
    data=paper();data['private_settings_available']=True
    reader=PdfReader(BytesIO(statement_pdf.pdf_bytes([data])))
    page=reader.pages[0];text=page.extract_text()
    assert text.count(data['company'])==1
    assert '收款账户信息' in text and 'CNY 10.00' in text
    # 填充加描边只在粗体段落内启用，普通正文仍为正常填充模式。
    mode=0;stack=[];modes=[]
    for args,operator in ContentStream(page.get_contents(),reader).operations:
        if operator==b'q':stack.append(mode)
        elif operator==b'Q':mode=stack.pop()
        elif operator==b'Tr':mode=int(args[0])
        elif operator in (b'Tj',b'TJ'):modes.append(mode)
    assert modes.count(2)>=12
    assert 0 in modes
    assert not stack and mode==0
