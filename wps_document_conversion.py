"""WPS 文件转换：优先识别兼容 OOXML，其余使用本机 WPS COM 或 LibreOffice。"""
import os
import shutil
from pathlib import Path
from zipfile import ZipFile, is_zipfile

TARGETS = {'.doc': '.docx', '.xls': '.xlsx', '.ppt': '.pptx', '.wps': '.docx', '.et': '.xlsx', '.dps': '.pptx'}


def copy_compatible_package(source, target):
    if not is_zipfile(source):
        return False
    marker = {'.docx': 'word/document.xml', '.xlsx': 'xl/workbook.xml', '.pptx': 'ppt/presentation.xml'}[target.suffix]
    with ZipFile(source) as package:
        if marker not in package.namelist():
            return False
    shutil.copyfile(source, target)
    return True


def convert_with_wps(source, target):
    """仅处理临时副本；已有 WPS 实例只关闭本次打开的文档，绝不退出用户应用。"""
    if os.name != 'nt':
        return False
    try:
        import pythoncom
        import win32com.client
        import win32event
        import win32api
    except ImportError:
        return False
    kind = target.suffix
    progid = {'.docx': 'KWPS.Application', '.xlsx': 'KET.Application', '.pptx': 'KWPP.Application'}[kind]
    pythoncom.CoInitialize()
    app = document = None
    owned_app = False
    security = None
    staged = target.parent / ('wps-source' + Path(source).suffix)
    mutex = win32event.CreateMutex(None, False, 'Local\\XinshiDocumentConvert-' + progid)
    locked = False
    try:
        locked = win32event.WaitForSingleObject(mutex, 60000) in (win32event.WAIT_OBJECT_0, win32event.WAIT_ABANDONED)
        if not locked:
            return False
        # WPS 会复用实例，不能依赖 DispatchEx 推断应用归属，更不能退出已有实例。
        try:
            app = win32com.client.dynamic.Dispatch(pythoncom.GetActiveObject(progid).QueryInterface(pythoncom.IID_IDispatch))
        except pythoncom.com_error:
            ole = pythoncom.CoCreateInstanceEx(pythoncom.CLSIDFromProgID(progid), None,
                pythoncom.CLSCTX_LOCAL_SERVER, None, (pythoncom.IID_IDispatch,))[0]
            app = win32com.client.dynamic.Dispatch(ole)
            owned_app = True
        shutil.copyfile(source, staged)
        try:
            security = app.AutomationSecurity
            app.AutomationSecurity = 3
        except (AttributeError, pythoncom.com_error):
            pass
        if kind == '.docx':
            document = app.Documents.Open(str(staged.resolve()), ReadOnly=True, AddToRecentFiles=False,
                Visible=False, PasswordDocument='xinshi-no-password', PasswordTemplate='xinshi-no-password')
            if security is not None:
                app.AutomationSecurity = security
                security = None
            try:
                document.SaveAs2(str(target.resolve()), FileFormat=12)
            except AttributeError:
                document.SaveAs(str(target.resolve()), FileFormat=12)
        elif kind == '.xlsx':
            if owned_app:
                app.DisplayAlerts = False
            document = app.Workbooks.Open(str(staged.resolve()), UpdateLinks=0, ReadOnly=True,
                Password='xinshi-no-password', WriteResPassword='xinshi-no-password')
            if security is not None:
                app.AutomationSecurity = security
                security = None
            if document.Windows.Count:
                document.Windows.Item(1).Visible = False
            document.SaveAs(str(target.resolve()), FileFormat=51)
        else:
            document = app.Presentations.Open(str(staged.resolve()), ReadOnly=True, WithWindow=False)
            if security is not None:
                app.AutomationSecurity = security
                security = None
            document.SaveAs(str(target.resolve()), FileFormat=24)
        return target.is_file()
    except (AttributeError, pythoncom.com_error):
        return False
    finally:
        if document is not None:
            try:
                document.Close(False) if kind != '.pptx' else document.Close()
            except Exception:
                pass
        if app is not None and security is not None:
            try:
                app.AutomationSecurity = security
            except Exception:
                pass
        if app is not None and owned_app:
            try:
                app.Quit()
            except Exception:
                pass
        if locked:
            win32event.ReleaseMutex(mutex)
        win32api.CloseHandle(mutex)
        pythoncom.CoUninitialize()
