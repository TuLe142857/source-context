from pydantic import BaseModel


class RepositoryRequest(BaseModel):
    workspace_id: int


class ProjectsRequest(BaseModel):
    repository_id: int
