from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.source_file import SourceLanguage
from app.enums import ProjectIndexStatus
from app.util.project_path import normalize_project_path


def _normalize_path(value: str | None) -> str | None:
    return None if value is None else normalize_project_path(value)


class ProjectCreateRequest(BaseModel):
    path: str = Field(
        default="",
        description=(
            "Project root relative to the repository root: '' for the root, "
            "'backend/' for a sub-directory. Normalized by the server."
        ),
    )
    language: SourceLanguage = Field(
        ...,
        description="Primary language of the project, e.g. 'python', 'typescript'",
    )

    _normalize = field_validator("path")(_normalize_path)


class ProjectUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str | None = None
    language: SourceLanguage | None = None

    _normalize = field_validator("path")(_normalize_path)


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    repo_id: int
    path: str
    language: SourceLanguage
    indexed_commit_sha: str | None = None
    index_status: ProjectIndexStatus
