"""What every use case needs: the open transaction, events, IDs, time and settings."""

from dataclasses import dataclass
from typing import Annotated, Self

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import State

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

    @classmethod
    def from_state(cls, state: State, session: AsyncSession) -> Self:
        """From what `create_app` set up. Commands outside a request use this too."""
        return cls(
            session=session,
            events=state.events,
            ids=state.ids,
            clock=state.clock,
            settings=state.settings,
        )

    async def publish(self, event: DomainEvent) -> None:
        await self.events.publish(self.session, event)


def _request_context(request: Request, session: DbSession) -> Context:
    return Context.from_state(request.app.state, session)


RequestContext = Annotated[Context, Depends(_request_context)]
