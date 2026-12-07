"""本机 WPS 原生 ET 验收：只打开临时样本，不修改已有文档，不退出已有实例。"""
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def run():
    import pythoncom
    import win32com.client
    from openpyxl import Workbook
    from document_word_count_worker import count_file
    pythoncom.CoInitialize()
    app=book=None
    owned=False
    try:
        try:
            app=win32com.client.dynamic.Dispatch(pythoncom.GetActiveObject('KET.Application').QueryInterface(pythoncom.IID_IDispatch))
        except pythoncom.com_error:
            ole=pythoncom.CoCreateInstanceEx(pythoncom.CLSIDFromProgID('KET.Application'),None,pythoncom.CLSCTX_LOCAL_SERVER,None,(pythoncom.IID_IDispatch,))[0]
            app=win32com.client.dynamic.Dispatch(ole);owned=True
        with tempfile.TemporaryDirectory(prefix='wps-et-qa-',dir=str(ROOT/'tmp')) as folder:
            base=Path(folder);source=base/'source.xlsx';native=base/'native.et'
            generated=Workbook();generated.active['A1']='hello world';generated.create_sheet('Second');generated.save(source)
            book=app.Workbooks.Open(str(source),UpdateLinks=0,ReadOnly=True)
            if book.Windows.Count:book.Windows.Item(1).Visible=False
            book.SaveAs(str(native),FileFormat=65521)
            book.Close(False);book=None
            assert native.is_file()
            before=native.read_bytes()
            full=count_file(native)
            pages=count_file(native,extraction_mode='pages_only')
            assert full['words']==2,full
            assert pages['pages']==2 and pages['words'] is None,pages
            assert native.read_bytes()==before
            print('PASS: native ET -> XLSX; words=2; visible worksheets=2; source unchanged')
    finally:
        if book is not None:book.Close(False)
        if app is not None and owned:app.Quit()
        pythoncom.CoUninitialize()


if __name__=='__main__':run()
