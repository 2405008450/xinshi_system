"""凯琛母订单银行流水版本，按项目 ID 存入已有单价附加信息。"""
from typing import get_args

import pricing_scope_metadata as metadata
from translation_certificates import BankVariant

KIND = 'translation_project_bank_variant'


def load_variants(db, project_ids):
    rows = metadata.read_many(db, KIND, project_ids)
    return {uid: data['variant'] for uid, data in rows.items()
            if data.get('variant') in get_args(BankVariant)}


def save_variant(db, project_id, variant):
    metadata.write(db, KIND, project_id, {'variant': variant} if variant else {})


def is_bank_file(file):
    return file.file_type == '证件类' and file.file_type_secondary == '银行流水'


def _applicable(db, project_ids):
    from models import Client, TranslationProject
    from translation_certificate_rates import CLIENT
    if not project_ids:
        return set()
    rows = db.query(TranslationProject.id, Client.client_short_name).join(
        Client, Client.id == TranslationProject.client_id
    ).filter(TranslationProject.id.in_(list(project_ids)))
    return {uid for uid, name in rows if (name or '').strip() == CLIENT}


def attach_variants(db, files):
    from translation_certificate_review import pending_projects
    pending = pending_projects(db, [file.translation_project_id for file in files if file.file_type == '证件类'])
    variants = load_variants(db, [file.translation_project_id for file in files if is_bank_file(file)])
    applicable = _applicable(db, variants)
    for file in files:
        key = file.translation_project_id
        file.bank_variant = variants.get(key) if key in applicable and is_bank_file(file) else None
        review = pending.get(key)
        file.certificate = None
        if review and file.file_type == '证件类' and review.get('category') == file.file_type_secondary:
            file.certificate = dict(review, variant=file.bank_variant)
    return files


def save_file_variant(db, file, variant):
    key = file.translation_project_id
    if variant and is_bank_file(file) and key in _applicable(db, [key]):
        save_variant(db, key, variant)
    elif getattr(file, 'bank_variant', None):
        save_variant(db, key, None)
