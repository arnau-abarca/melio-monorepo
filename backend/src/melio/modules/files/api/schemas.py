"""How a file looks in a response."""

from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field

from melio.modules.files.domain.file import CreatorFile, FileType, Problem


class FileOut(BaseModel):
    id: UUID
    name: str
    type: FileType = Field(description="Found out from the content, not from the name")
    size: int = Field(description="In bytes")
    can_be_read: bool = Field(
        description="If not, the assistant tells the creator and the conversation continues"
    )
    problem: Problem | None = Field(description="Only if it cannot be read: why")
    created_at: datetime

    @classmethod
    def from_domain(cls, file: CreatorFile) -> Self:
        return cls(
            id=file.id,
            name=file.name,
            type=file.type,
            size=file.size,
            can_be_read=file.can_be_read,
            problem=file.problem,
            created_at=file.created_at,
        )
