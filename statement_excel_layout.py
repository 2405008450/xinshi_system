"""所有对账单 Excel 共用的整页抬头及右上角 Logo 定位。"""
from openpyxl.styles import Alignment
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
from openpyxl.drawing.xdr import XDRPositiveSize2D
from openpyxl.utils import get_column_letter
from openpyxl.utils.units import pixels_to_EMU
from openpyxl.utils.cell import coordinate_from_string


def align_header(sheet):
    count=sheet.max_column
    for merged in list(sheet.merged_cells.ranges):
        if merged.min_row==merged.max_row==1:sheet.unmerge_cells(str(merged))
    if count>1:sheet.merge_cells(start_row=1,end_row=1,start_column=1,end_column=count)
    sheet['A1'].alignment=Alignment(horizontal='center',vertical='center',wrap_text=True)
    sheet['A4'].alignment=Alignment(horizontal='right',vertical='center',wrap_text=True)
    for image in sheet._images:
        anchor=image.anchor
        header=(isinstance(anchor,str) and coordinate_from_string(anchor)[1]==1) or (not isinstance(anchor,str) and anchor._from.row==0)
        if not header:continue
        # 从整个表格右边缘倒推图片左边缘；跨列也不会因列宽不等而偏移。
        widths=[sheet.column_dimensions[get_column_letter(column)].width*7+5 for column in range(1,count+1)]
        left=max(0,sum(widths)-image.width-8)
        column=0
        while column<count-1 and left>=widths[column]:left-=widths[column];column+=1
        image.anchor=OneCellAnchor(_from=AnchorMarker(col=column,row=0,colOff=pixels_to_EMU(left),rowOff=pixels_to_EMU(4)),
            ext=XDRPositiveSize2D(pixels_to_EMU(image.width),pixels_to_EMU(image.height)))
    sheet.print_area=f'A1:{get_column_letter(count)}{sheet.max_row}'
