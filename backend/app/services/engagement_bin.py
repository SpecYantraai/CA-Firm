from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
import shutil

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import (
    ClientRequest,
    ClientRequestComment,
    ESignatureRequest,
    Engagement,
    EngagementUser,
    EventLog,
    FileVersion,
    FinalAuditArchive,
    Folder,
    ReviewNote,
    RiskAssessmentSession,
    Section,
    SignOff,
    WorkingPaper,
    WorkingPaperLink,
)


@dataclass
class PurgeSummary:
    engagement_id: str
    client_name: str
    purged: bool
    file_paths_deleted: int
    bytes_reclaimed: int


def collect_engagement_file_paths(db: Session, engagement_id: str) -> list[Path]:
    paths: list[Path] = []
    for wp in db.query(WorkingPaper).filter(WorkingPaper.engagement_id == engagement_id).all():
        if wp.file_storage_path:
            paths.append(Path(wp.file_storage_path))
    for ver in db.query(FileVersion).join(WorkingPaper, WorkingPaper.wp_id == FileVersion.wp_id).filter(WorkingPaper.engagement_id == engagement_id).all():
        if ver.file_storage_path:
            paths.append(Path(ver.file_storage_path))
    for archive in db.query(FinalAuditArchive).filter(FinalAuditArchive.engagement_id == engagement_id).all():
        if archive.file_storage_path:
            paths.append(Path(archive.file_storage_path))
    for req in db.query(ClientRequest).filter(ClientRequest.engagement_id == engagement_id).all():
        if req.uploaded_file_path:
            paths.append(Path(req.uploaded_file_path))
    return paths


def hard_delete_engagement(db: Session, engagement: Engagement, *, dry_run: bool = False) -> PurgeSummary:
    file_paths = collect_engagement_file_paths(db, engagement.engagement_id)
    bytes_reclaimed = 0
    existing_files = []
    for path in file_paths:
        if path.exists() and path.is_file():
            existing_files.append(path)
            try:
                bytes_reclaimed += path.stat().st_size
            except OSError:
                pass

    if dry_run:
        return PurgeSummary(
            engagement_id=engagement.engagement_id,
            client_name=engagement.client_name,
            purged=False,
            file_paths_deleted=len(existing_files),
            bytes_reclaimed=bytes_reclaimed,
        )

    for path in existing_files:
        path.unlink(missing_ok=True)

    root = Path(settings.FILE_STORAGE_PATH) / engagement.engagement_id
    if root.exists():
        shutil.rmtree(root, ignore_errors=True)

    wp_ids = [row.wp_id for row in db.query(WorkingPaper.wp_id).filter(WorkingPaper.engagement_id == engagement.engagement_id).all()]
    if wp_ids:
        db.query(FileVersion).filter(FileVersion.wp_id.in_(wp_ids)).delete(synchronize_session=False)
        db.query(SignOff).filter(SignOff.wp_id.in_(wp_ids)).delete(synchronize_session=False)
        db.query(ReviewNote).filter(ReviewNote.wp_id.in_(wp_ids)).delete(synchronize_session=False)
        db.query(WorkingPaperLink).filter(
            (WorkingPaperLink.source_wp_id.in_(wp_ids)) | (WorkingPaperLink.target_wp_id.in_(wp_ids))
        ).delete(synchronize_session=False)

    req_ids = [row.request_id for row in db.query(ClientRequest.request_id).filter(ClientRequest.engagement_id == engagement.engagement_id).all()]
    if req_ids:
        db.query(ClientRequestComment).filter(ClientRequestComment.request_id.in_(req_ids)).delete(synchronize_session=False)

    db.query(ESignatureRequest).filter(ESignatureRequest.engagement_id == engagement.engagement_id).delete(synchronize_session=False)
    db.query(ClientRequest).filter(ClientRequest.engagement_id == engagement.engagement_id).delete(synchronize_session=False)
    db.query(FinalAuditArchive).filter(FinalAuditArchive.engagement_id == engagement.engagement_id).delete(synchronize_session=False)
    db.query(RiskAssessmentSession).filter(RiskAssessmentSession.engagement_id == engagement.engagement_id).delete(synchronize_session=False)
    db.query(WorkingPaper).filter(WorkingPaper.engagement_id == engagement.engagement_id).delete(synchronize_session=False)
    db.query(Folder).filter(Folder.engagement_id == engagement.engagement_id).delete(synchronize_session=False)
    db.query(Section).filter(Section.engagement_id == engagement.engagement_id).delete(synchronize_session=False)
    db.query(EngagementUser).filter(EngagementUser.engagement_id == engagement.engagement_id).delete(synchronize_session=False)
    db.query(EventLog).filter(EventLog.engagement_id == engagement.engagement_id).delete(synchronize_session=False)
    db.delete(engagement)

    return PurgeSummary(
        engagement_id=engagement.engagement_id,
        client_name=engagement.client_name,
        purged=True,
        file_paths_deleted=len(existing_files),
        bytes_reclaimed=bytes_reclaimed,
    )


def mark_engagement_deleted(
    engagement: Engagement,
    *,
    deleted_by: str,
    reason: str,
    retention_days: int,
) -> None:
    now = datetime.utcnow()
    engagement.deleted_at = now
    engagement.deleted_by = deleted_by
    engagement.delete_reason = reason
    engagement.purge_after = now + timedelta(days=retention_days)


def restore_engagement(engagement: Engagement) -> None:
    engagement.deleted_at = None
    engagement.deleted_by = None
    engagement.delete_reason = None
    engagement.purge_after = None
