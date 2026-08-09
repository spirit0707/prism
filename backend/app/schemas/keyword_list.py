from pydantic import BaseModel, ConfigDict, Field


class KeywordListBase(BaseModel):
    name: str
    kind: str = Field(..., pattern="^(stopword|required)$")
    words: list[str] = []
    enabled: bool = True


class KeywordListCreate(KeywordListBase):
    pass


class KeywordListUpdate(BaseModel):
    name: str | None = None
    kind: str | None = Field(None, pattern="^(stopword|required)$")
    words: list[str] | None = None
    enabled: bool | None = None


class KeywordListOut(KeywordListBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
