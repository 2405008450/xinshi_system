from types import SimpleNamespace
from uuid import uuid4
from datetime import datetime, timezone
from tests.test_chat_participant_access import environment
from annotation_material_models import AnnotationMaterialFile, AnnotationMaterialVersion
from annotation_material_counts import attach_material_counts


def test_counts_are_per_project_and_exclude_trash_and_versions(environment):
    db,_=environment
    first,second,empty=[SimpleNamespace(id=uuid4()) for _ in range(3)]
    file=AnnotationMaterialFile(id=uuid4(),project_id=first.id,category='project')
    db.add_all([file,AnnotationMaterialFile(id=uuid4(),project_id=first.id,category='contract'),
        AnnotationMaterialFile(id=uuid4(),project_id=first.id,category='project',deleted_at=datetime.now(timezone.utc)),
        AnnotationMaterialFile(id=uuid4(),project_id=second.id,category='project')])
    for number in (1,2):db.add(AnnotationMaterialVersion(id=uuid4(),file_id=file.id,version_no=number,upload_id=uuid4()))
    db.flush()
    attach_material_counts(db,[first,second,empty])
    assert [row.material_file_count for row in (first,second,empty)]==[2,1,0]
