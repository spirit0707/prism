from pydantic import BaseModel, ConfigDict


class RubricBase(BaseModel):
    name: str
    description: str | None = None
    color: str | None = None
    enabled: bool = True
    sort_order: int = 0


class RubricCreate(RubricBase):
    pass


class RubricUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    color: str | None = None
    enabled: bool | None = None
    sort_order: int | None = None


class RubricOut(RubricBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
