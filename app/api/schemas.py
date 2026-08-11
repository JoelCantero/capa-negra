from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    session_id: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )
    message: str = Field(min_length=1, max_length=4_000)


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    source_path: str
    score: float = Field(ge=0, le=1)
    section: str | None = None


class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str
    sources: list[Source] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str = "ok"
