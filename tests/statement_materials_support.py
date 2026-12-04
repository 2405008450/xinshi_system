"""隔离测试用公司资料；不读取或写入业务数据库。"""
STAMP='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l9sAAAAASUVORK5CYII='


def configure(db,key='company'):
    from customer_statements import CustomerStatementSettings
    row=db.get(CustomerStatementSettings,key)
    if row is None:
        row=CustomerStatementSettings(key=key,revision=0,bank_name='TEST BANK',account_name='TEST COMPANY',account_number='TEST ACCOUNT',stamp_image=STAMP)
        db.add(row);db.flush()
    return row
