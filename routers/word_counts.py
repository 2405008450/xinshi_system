"""多维工作量统计统一接口。"""
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from models import AppUser
from permission_service import user_has_permission
from routers.auth import get_current_user, require_any_permission, require_permission
from word_count_schemas import WordCountMatrixPatch, WordCountMatrixResponse
from word_count_service import folder_summary_changes, get_word_count_matrix, patch_word_count_matrix


router = APIRouter(
    prefix="/word-count-matrices",
    tags=["word_count_matrices"],
    dependencies=[Depends(require_any_permission("projects:read", "projects:write"))],
)


@router.get("/{entity_type}/{entity_id}", response_model=WordCountMatrixResponse)
def read_word_count_matrix(
    entity_type: Literal["project", "suborder"],
    entity_id: UUID,
    dispatch_id: Optional[UUID] = None,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    read_files = user_has_permission(db, current_user.id, 'project_files:read')
    write_source = user_has_permission(db, current_user.id, 'projects:write') and (
        entity_type == 'suborder' or (read_files and user_has_permission(db, current_user.id, 'project_files:write'))
    )
    return get_word_count_matrix(db, entity_type, entity_id, dispatch_id,
                                 read_files=read_files, write_source=write_source)


@router.get("/{entity_type}/{entity_id}/folder-summary")
def preview_folder_summary(entity_type: Literal["project", "suborder"], entity_id: UUID,
                           pages_only: bool = False, db: Session = Depends(get_db)):
    return folder_summary_changes(db, entity_type, entity_id, pages_only=pages_only)


@router.post("/{entity_type}/{entity_id}/folder-summary")
def refresh_folder_summary(entity_type: Literal["project", "suborder"], entity_id: UUID,
                           confirmed: list[dict], pages_only: bool = False, db: Session = Depends(get_db),
                           current_user: AppUser = Depends(get_current_user)):
    require_permission('projects:write')(current_user, db)
    return folder_summary_changes(db, entity_type, entity_id, pages_only=pages_only,
                                  confirmed=confirmed, actor_id=current_user.id)


@router.get("/{entity_type}/{entity_id}/certificate-reviews")
def read_certificate_reviews(
    entity_type: Literal["project", "suborder"],
    entity_id: UUID,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    from translation_certificate_review import review_history
    from word_count_service import _load_entity
    if entity_type == 'project':
        require_permission('project_files:read')(current_user, db)
    _load_entity(db, entity_type, entity_id)
    return review_history(db, entity_type, entity_id)


@router.patch("/{entity_type}/{entity_id}", response_model=WordCountMatrixResponse)
def update_word_count_matrix(
    entity_type: Literal["project", "suborder"],
    entity_id: UUID,
    payload: WordCountMatrixPatch,
    dispatch_id: Optional[UUID] = None,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    if payload.source_path is not None or 'certificate' in payload.model_fields_set or any('expected_value' in c.model_fields_set for c in payload.changes):
        require_permission('projects:write')(current_user, db)
        if entity_type == 'project' and payload.source_path is not None:
            require_permission('project_files:read')(current_user, db)
        if entity_type == 'project' and (payload.source_path is not None or payload.certificate):
            require_permission('project_files:write')(current_user, db)
    return patch_word_count_matrix(
        db,
        entity_type,
        entity_id,
        payload,
        updated_by=current_user.id,
        dispatch_id=dispatch_id,
    )
