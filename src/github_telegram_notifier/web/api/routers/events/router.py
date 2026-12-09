from fastapi import APIRouter

from .....repositories import GithubEventRepository
from ...deps import SessionDep
from .schemes import EventOut

router = APIRouter(prefix="/events", tags=["events"])


@router.get("")
async def list_events(session: SessionDep) -> list[EventOut]:
    """GitHub events a subscription can be made to."""
    events = await GithubEventRepository(session).get_all()
    return [EventOut.model_validate(event) for event in events]
