"""项目资料按逻辑文件计数，历史版本和回收站不重复计入。"""
from sqlalchemy import func, inspect
from annotation_material_models import AnnotationMaterialFile


def attach_material_counts(db, projects):
    ids=[project.id for project in projects]
    counts={}
    if ids and inspect(db.connection()).has_table(AnnotationMaterialFile.__tablename__):
        counts=dict(db.query(AnnotationMaterialFile.project_id,func.count(AnnotationMaterialFile.id)).filter(
            AnnotationMaterialFile.project_id.in_(ids),AnnotationMaterialFile.deleted_at.is_(None)
        ).group_by(AnnotationMaterialFile.project_id).all())
    for project in projects:
        project.material_file_count=counts.get(project.id,0)
