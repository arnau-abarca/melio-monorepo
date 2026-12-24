"""What every use case needs: the open transaction, events, IDs, time and settings."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from melio.infra.database import DbSession
from melio.infra.events import EventBus
from melio.infra.settings import Settings
from melio.kernel.clock import Clock
from melio.kernel.events import DomainEvent
from melio.kernel.ids import IdGenerator


@dataclass(frozen=True, slots=True)
class Context:
    session: AsyncSession
    events: EventBus
    ids: IdGenerator
    clock: Clock
    settings: Settings

    async def publish(self, event: DomainEvent) -> None:
        await self.events.publish(self.session, event)


def _request_context(request: Request, session: DbSession) -> Context:
    state = request.app.state
    return Context(
        session=session,
        events=state.events,
        ids=state.ids,
        clock=state.clock,
        settings=state.settings,
    )


RequestContext = Annotated[Context, Depends(_request_context)]
