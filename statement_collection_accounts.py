"""不含税对账单使用单内选定的个人收款资料，不回写公司账户。"""
import base64
from io import BytesIO
from uuid import UUID
from fastapi import HTTPException
from PIL import Image,UnidentifiedImageError


def uses_personal(data):
    from customer_statements import tax_label
    return tax_label(data)=='不含税' or data.get('collection_company_choices') is True


def wallet_image(profile):
    for item in profile.attachments or []:
        try:
            raw=base64.b64decode(item['content'],validate=True)
            image=Image.open(BytesIO(raw))
            if image.format not in ('PNG','JPEG','WEBP') or image.width*image.height>25_000_000:continue
            image.verify()
            if image.format=='WEBP':
                output=BytesIO();Image.open(BytesIO(raw)).convert('RGBA').save(output,format='PNG');raw=output.getvalue();mime='image/png'
            else:mime='image/jpeg' if image.format=='JPEG' else 'image/png'
            return 'data:'+mime+';base64,'+base64.b64encode(raw).decode()
        except (ValueError,KeyError,OSError,UnidentifiedImageError,Image.DecompressionBombError):continue
    return None


def snapshot(db,choice,*,allow_company=False):
    if isinstance(choice,str) and choice.startswith('company:'):
        from invoice_parties import SUBJECTS
        import customer_statements as statements
        key=choice.removeprefix('company:')
        if not allow_company or key not in SUBJECTS:raise HTTPException(422,'请选择有效的收款账户')
        statements.require_private_statement_settings()
        row,company=statements.statement_company_settings(db,key)
        if not row or not all(str(getattr(row,field) or '').strip() for field in statements.PAYMENT_ACCOUNT_FIELDS):raise HTTPException(422,'请先补齐该公司账户的开户行、账户名和账号')
        return dict(kind='bank',name=company,subject_key=key,**{field:getattr(row,field) for field in statements.PAYMENT_ACCOUNT_FIELDS})
    if choice=='cash':return dict(kind='cash',name='现金')
    try:key=UUID(str(choice))
    except ValueError:raise HTTPException(422,'请选择有效的个人收款账户或现金')
    from finance_account_profiles import PaymentAccountProfile,personal_option,ready
    ready(db);option=personal_option(db,key)
    if not option.active:raise HTTPException(422,'该个人收款账户已停用，请重新选择')
    row=db.get(PaymentAccountProfile,key)
    if not row:raise HTTPException(422,'该个人账户尚未填写资料，请先在收款账户管理完善')
    if row.account_type=='bank':
        if not all(str(getattr(row,field) or '').strip() for field in ('bank_name','account_name','account_number')):raise HTTPException(422,'请先补齐该个人账户的开户行、账户名和账号')
        return dict(kind='bank',name=option.name,**{field:getattr(row,field) for field in ('bank_name','account_name','account_number')})
    image=wallet_image(row)
    if not image:raise HTTPException(422,'该微信／支付宝账户尚未上传有效收款截图')
    return dict(kind='wallet',name=option.name,image=image)


def account_view(data):
    if not uses_personal(data):return dict(kind='bank',**(data.get('settings') or {}))
    return data.get('personal_collection_account') or dict(kind='unselected',name='请选择个人收款信息')
