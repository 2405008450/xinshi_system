from io import BytesIO
import pytest
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.units import EMU_to_pixels
from customer_statements import excel_bytes
from tests.test_statement_split_precision import paper
from copy import deepcopy


@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
@pytest.mark.parametrize('hidden',[[],['sequence','received_date'],['sequence','received_date','project_name','language_pair','workload','unit_price','subtotal','remarks']])
def test_excel_company_center_and_logo_right_edge_follow_visible_table(module,hidden):
    data=paper();data.update(module=module,hidden_columns=hidden,statement_number='TEST-001')
    sheet=load_workbook(BytesIO(excel_bytes(data))).active
    count=sheet.max_column
    assert sheet['A1'].alignment.horizontal=='center' and sheet['A1'].font.bold
    assert count==1 or any(item.min_row==item.max_row==1 and item.min_col==1 and item.max_col==count for item in sheet.merged_cells.ranges)
    logo=next(image for image in sheet._images if image.anchor._from.row==0)
    widths=[sheet.column_dimensions[get_column_letter(column)].width*7+5 for column in range(1,count+1)]
    left=sum(widths[:logo.anchor._from.col])+EMU_to_pixels(logo.anchor._from.colOff)
    right=left+EMU_to_pixels(logo.anchor.ext.cx)
    assert abs(sum(widths)-right-8)<1
    assert sheet['A4'].alignment.horizontal=='right'


def test_stamp_on_row_eleven_is_not_misclassified_as_header_logo():
    data=paper();data['stamp_image']=data['logo_image']
    data['rows']=[deepcopy(data['rows'][0]) for _ in range(6)]
    sheet=load_workbook(BytesIO(excel_bytes(data))).active
    assert len(sheet._images)==2
    assert sorted(image.anchor._from.row for image in sheet._images)==[0,10]
