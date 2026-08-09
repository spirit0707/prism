from pydantic import BaseModel, ConfigDict


class PromptTemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    key: str
    version: int
    system_prompt: str
    user_template: str
    is_active: bool


class PromptTemplateUpdate(BaseModel):
    system_prompt: str | None = None
    user_template: str | None = None
    is_active: bool | None = None


class PromptTemplateCreateVersion(BaseModel):
    system_prompt: str
    user_template: str
    activate: bool = True
