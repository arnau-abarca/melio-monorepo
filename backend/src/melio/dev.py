"""Development commands (task 1.24). They only work on local and test data."""

import asyncio
from uuid import UUID

from melio.infra.context import Context
from melio.infra.dev_login import refuse_outside_local
from melio.infra.settings import Settings, get_settings
from melio.kernel.cities import City
from melio.main import create_app, migrate
from melio.modules.partners.application.creators import NewCreator, create_creator
from melio.modules.partners.domain.creator import SocialAccount, SocialPlatform


async def _create(settings: Settings) -> UUID:
    app = create_app(settings)
    try:
        async with app.state.database.transaction() as session:
            ctx = Context.from_state(app.state, session)
            # A different email each time, so the command can be repeated.
            label = f"sample-{ctx.ids.new_id().hex[-8:]}"
            new = NewCreator(
                email=f"{label}@example.com",
                social_account=SocialAccount(SocialPlatform.INSTAGRAM, label),
                name="Sample Creator",
                city=City.from_text("Barcelona"),
                is_internal_tester=True,
            )
            creator = await create_creator(ctx, new, hq_user="sample-command")
        return creator.id
    finally:
        await app.state.database.dispose()


def create_sample_creator(settings: Settings) -> UUID:
    refuse_outside_local(settings)
    migrate(settings)
    return asyncio.run(_create(settings))


def sample_creator() -> None:
    """The command: `uv run melio-sample-creator`."""
    creator_id = create_sample_creator(get_settings())
    print("Sample creator created. On /docs, choose Authorize and paste this ID in DevCreator:")
    print(creator_id)
