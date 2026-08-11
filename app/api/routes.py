import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

from app.agent.graph import AgentRuntime
from app.api.schemas import ChatRequest, ChatResponse, HealthResponse
from app.config import Settings

router = APIRouter()


async def require_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> None:
    settings: Settings = request.app.state.settings
    expected = settings.agent_api_key.get_secret_value()
    if not expected:
        return

    supplied = x_api_key
    if not supplied and authorization and authorization.lower().startswith("bearer "):
        supplied = authorization[7:].strip()
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
            headers={"WWW-Authenticate": "Bearer"},
        )


@router.get("/health", response_model=HealthResponse, tags=["operations"])
async def health() -> HealthResponse:
    return HealthResponse()


@router.post(
    "/chat",
    response_model=ChatResponse,
    tags=["agent"],
    dependencies=[Depends(require_api_key)],
)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    runtime: AgentRuntime = request.app.state.runtime
    return await runtime.answer(payload.message, payload.session_id)
