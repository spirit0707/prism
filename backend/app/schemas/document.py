from pydantic import BaseModel, Field


class DocumentTextCreate(BaseModel):
    title: str
    text: str
    content_type: str = Field(default="document", max_length=32)
    source_id: int | None = None


class DocumentImportOut(BaseModel):
    article_id: int
    source_id: int
    external_id: str
    status: str
