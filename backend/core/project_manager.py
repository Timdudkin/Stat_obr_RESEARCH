"""Тонкий фасад работы с проектами; можно расширять без изменения UI."""
from .project_storage import ProjectStorage


class ProjectManager:
    def __init__(self, storage: ProjectStorage):
        self.storage = storage

    def create(self, name: str, description: str = "") -> dict:
        return self.storage.create_project(name, description)

    def list(self) -> list[dict]:
        return self.storage.list_projects()

    def get(self, project_id: str) -> dict:
        return self.storage.get_project(project_id)

    def rename(self, project_id: str, name: str) -> None:
        self.storage.rename_project(project_id, name)
