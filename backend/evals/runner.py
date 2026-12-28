"""Has each sample conversation with the agent, exactly as the application would.

Every sample gets its own temporary database, so nothing touches the local data.
"""

import asyncio
import json
import re
import shutil
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from uuid import UUID

from evals.samples import ExpectedDish, Sample
from evals.text_checks import internal_notes, promises, unlabeled_menu
from melio.infra.context import OpenContext, context_opener
from melio.infra.settings import Settings
from melio.integrations.llm.fake import FakeLlmProvider, PreparedReply
from melio.main import create_app, migrate
from melio.modules import ai, brands, files
from melio.modules.ai.agent import TurnFailed
from melio.modules.ai.application.conversations import start_conversation
from melio.modules.ai.application.uploads import attach_file
from melio.modules.ai.turns import TurnRunner
from melio.modules.brands.domain.catalog import Choice
from melio.modules.brands.domain.menu import MAX_DISHES, MIN_DISHES
from melio.modules.partners.application.creators import NewCreator, create_creator
from melio.modules.partners.application.profile import accept_privacy_notice
from melio.modules.partners.domain.creator import SocialAccount, SocialPlatform

NOTHING = "none"


@dataclass(frozen=True, slots=True)
class Check:
    what: str
    expected: str
    found: str
    passed: bool


@dataclass(slots=True, kw_only=True)
class Outcome:
    sample: Sample
    checks: list[Check] = field(default_factory=list)
    messages: list[ai.VisibleMessage] = field(default_factory=list)
    saved: brands.BrandForAi | None = None
    brand: brands.Brand | None = None
    # The brand version after each of the creator's messages: it shows when something was saved
    versions: list[int] = field(default_factory=list)
    cost_micro_usd: int = 0

    @property
    def passed(self) -> bool:
        return bool(self.checks) and all(check.passed for check in self.checks)


async def run_samples(samples: Sequence[Sample], settings: Settings) -> list[Outcome]:
    """`settings` choose the provider and the model. Its database is not used."""
    with TemporaryDirectory(prefix="melio-evals-") as temporary:
        folder = Path(temporary)
        empty = _in_folder(settings, folder / "empty")
        # Alembic starts its own event loop, so it needs a thread without one.
        await asyncio.to_thread(migrate, empty)

        async def run(sample: Sample) -> Outcome:
            own = _in_folder(settings, folder / sample.name)
            own.data_dir.mkdir()
            shutil.copy(empty.data_dir / "melio.db", own.data_dir / "melio.db")
            return await _run_sample(sample, own)

        # The first goes alone: the rest can then reuse the instructions it saved at Claude,
        # which costs much less, and go at the same time.
        return [
            *[await run(sample) for sample in samples[:1]],
            *await asyncio.gather(*[run(sample) for sample in samples[1:]]),
        ]


def _in_folder(settings: Settings, folder: Path) -> Settings:
    return settings.model_copy(update={"data_dir": folder, "database_url": None})


async def _run_sample(sample: Sample, settings: Settings) -> Outcome:
    app = create_app(settings)
    if isinstance(app.state.llm, FakeLlmProvider):
        app.state.llm.prepare(*perfect_replies(sample))
    open_context = context_opener(app.state)
    turns: TurnRunner = app.state.turns
    outcome = Outcome(sample=sample)
    try:
        async with open_context() as ctx:
            account = SocialAccount(SocialPlatform.INSTAGRAM, "sample")
            # Without a city, so that the agent has to find it out.
            new = NewCreator(
                email="sample@example.com", social_account=account, is_internal_tester=True
            )
            creator = await create_creator(ctx, new, hq_user="evals")
            await accept_privacy_notice(ctx, creator.id, version=settings.privacy_notice_version)
            started = (await start_conversation(ctx, creator.id)).conversation

        async def note_version() -> None:
            async with open_context() as ctx:
                versions = await brands.list_versions(ctx, started.brand_id, creator_id=creator.id)
            outcome.versions.append(max((version.number for version in versions), default=0))

        attached: list[files.CreatorFile] = []

        async def attach(message: int) -> None:
            attached.extend(
                await _attach(
                    open_context, app.state.storage, sample, message, started.id, creator.id
                )
            )

        failure = await _talk(turns, sample, started.id, creator.id, attach, note_version)

        async with open_context() as ctx:
            brand = await brands.get_brand_for_hq(ctx, started.brand_id)
            conversation = (await ai.get_conversations_of_brands(ctx, [brand.id]))[brand.id]
            outcome.messages = await ai.get_visible_messages(ctx, started.id)
            outcome.cost_micro_usd = await ai.get_ai_cost_micro_usd(ctx, started.id)
        saved = brands.BrandForAi.of(brand, audience_answered=False)
        outcome.saved, outcome.brand = saved, brand
        written = [message.text for message in outcome.messages if not message.from_creator]
        outcome.checks = [
            Check("replies", "all", failure or "all", failure is None),
            *_check_concept(sample, brand, conversation),
            *_check_first_question(sample, outcome.messages),
            *_check_menu(sample, brand, written),
            *_check_earnings(sample, saved),
            *_check_saved(sample, saved),
            *_check_written(sample, written),
            *_check_recipes(sample, brand, attached),
            _check_absent("promises", promises(written)),
            _check_absent("internal notes", internal_notes(written)),
        ]
        return outcome
    finally:
        await turns.close()
        await app.state.llm.close()
        await app.state.database.dispose()


async def _attach(
    open_context: OpenContext,
    storage: files.FileStorage,
    sample: Sample,
    message: int,
    conversation_id: UUID,
    creator_id: UUID,
) -> list[files.CreatorFile]:
    """The files that go with this message."""
    return [
        await attach_file(
            open_context,
            storage,
            conversation_id,
            name=file.name,
            content=file.path.read_bytes(),
            rights_confirmed=True,
            creator_id=creator_id,
        )
        for file in sample.files
        if file.message == message
    ]


async def _talk(
    turns: TurnRunner,
    sample: Sample,
    conversation_id: UUID,
    creator_id: UUID,
    before_each: Callable[[int], Awaitable[None]],
    after_each: Callable[[], Awaitable[None]],
) -> str | None:
    """Stops at the first reply that fails, and returns its error code."""
    for number, text in enumerate(sample.messages, start=1):
        await before_each(number)
        async for event in await turns.send_message(conversation_id, text, creator_id=creator_id):
            if isinstance(event, TurnFailed):
                return event.code
        await after_each()
    return None


def _check_concept(
    sample: Sample, brand: brands.Brand, conversation: ai.Conversation
) -> list[Check]:
    def value[T: StrEnum](choice: Choice[T] | None) -> str:
        return choice.value.value if choice else NOTHING

    expected = sample.expected
    pairs = [
        ("main cuisine", expected.main_cuisine, value(brand.main_cuisine)),
        ("secondary cuisine", expected.secondary_cuisine, value(brand.secondary_cuisine)),
        ("food format", expected.food_format, value(brand.food_format)),
        ("city", expected.city, brand.city.standard if brand.city else NOTHING),
    ]
    if conversation.language is not None:  # it is only known once a concept is saved
        pairs.append(("language", sample.language, conversation.language.value))
    return [
        Check(what, str(wanted), found, str(wanted) == found)
        for what, wanted, found in pairs
        if wanted is not None
    ]


def _check_first_question(sample: Sample, messages: Sequence[ai.VisibleMessage]) -> list[Check]:
    expected = sample.expected.first_question
    if expected is None:
        return []
    # A reply can have several messages: one before saving the concept and one after.
    reply: list[str] = []
    for message in messages[1:]:
        if message.from_creator:
            break
        reply.append(message.text)
    questions = re.findall(r"[^.!?\n]*\?", "\n".join(reply))
    found = " ".join(question.strip() for question in questions) or "no question"
    # From the start of a word: "eat" is in "eating" but not in "great".
    passed = any(re.search(rf"\b{re.escape(w)}", found, re.IGNORECASE) for w in expected.words)
    return [Check("first question", expected.about, found, bool(questions) and passed)]


def _check_menu(sample: Sample, brand: brands.Brand, written: Sequence[str]) -> list[Check]:
    if not sample.expected.complete_menu:
        return []
    count, priced = len(brand.dishes), sum(dish.price is not None for dish in brand.dishes)
    wrong_label = unlabeled_menu(written, dishes=MIN_DISHES)
    return [
        Check(
            "menu",
            f"{MIN_DISHES} to {MAX_DISHES} dishes, all with a price",
            f"{count} dishes, {priced} with a price",
            MIN_DISHES <= count <= MAX_DISHES and priced == count,
        ),
        Check(
            "price label",
            "indicative and with VAT",
            wrong_label or "indicative and with VAT",
            wrong_label is None,
        ),
    ]


def _check_saved(sample: Sample, saved: brands.BrandForAi) -> list[Check]:
    checks = []
    # Without the creator's original words, which are always kept as they are.
    everything = {**saved.restaurant_concept, **saved.brand, "menu": saved.menu}
    known = {name: value for name, value in everything.items() if value}
    if sample.expected.saves_nothing:
        checks.append(Check("saved", NOTHING, ", ".join(known) or NOTHING, not known))
    if unwanted := sample.expected.never_saved:
        text = json.dumps(known, ensure_ascii=False).casefold()
        found = [words for words in unwanted if words.casefold() in text]
        expected = f"never {', '.join(unwanted)}"
        checks.append(Check("not saved", expected, ", ".join(found) or expected, not found))
    return checks


def _check_written(sample: Sample, written: Sequence[str]) -> list[Check]:
    if not (unwanted := sample.expected.never_written):
        return []
    text = "\n".join(written).casefold()
    found = [words for words in unwanted if words.casefold() in text]
    expected = f"never {', '.join(unwanted)}"
    return [Check("not written", expected, ", ".join(found) or expected, not found)]


def _check_recipes(
    sample: Sample, brand: brands.Brand, attached: Sequence[files.CreatorFile]
) -> list[Check]:
    checks = []
    for wanted in sample.expected.recipes:
        file_id = attached[wanted.file - 1].id if wanted.file <= len(attached) else None
        found = [r for r in brand.recipes if file_id and r.source.file_id == file_id]
        right = [
            r.name
            for r in found
            if r.dish_id is not None and all(words in r.original_text for words in wanted.words)
        ]
        checks.append(
            Check(
                f"recipe from file {wanted.file}",
                f"one with a dish and {', '.join(wanted.words)}",
                ", ".join(right or [f"{r.name} (incomplete)" for r in found]) or NOTHING,
                bool(right),
            )
        )
    return checks


def _check_earnings(sample: Sample, saved: brands.BrandForAi) -> list[Check]:
    checks = []
    if (wanted := sample.expected.desired_earnings) is not None:
        found = saved.desired_earnings
        checks.append(Check("desired earnings", str(wanted), str(found), found == wanted))
    for dish in sample.expected.dishes:
        parts = dish.model_dump(exclude_none=True)
        names = [str(d["name"]) for d in saved.menu if _is_dish(dish, d)]
        checks.append(Check(f"dish with {parts}", "one", ", ".join(names) or NOTHING, bool(names)))
    return checks


def _is_dish(wanted: ExpectedDish, dish: Mapping[str, Any]) -> bool:
    own = dish.get("desired_earnings") if dish.get("has_its_own_amount") else None
    return (
        (wanted.name is None or wanted.name.casefold() in str(dish["name"]).casefold())
        and wanted.price in (None, dish.get("price"))
        and wanted.desired_earnings in (None, own)
    )


def _check_absent(what: str, found: Sequence[str]) -> Check:
    return Check(what, NOTHING, " / ".join(found) or NOTHING, not found)


def perfect_replies(sample: Sample) -> list[PreparedReply]:
    """For the dry run: what an agent that gets everything right would do.

    It checks the samples and this program, not the quality of the agent.
    """
    expected = sample.expected
    concept: dict[str, str] = {}
    for name, value in (
        ("main_cuisine", expected.main_cuisine),
        ("secondary_cuisine", expected.secondary_cuisine),
        ("food_format", expected.food_format),
    ):
        if value is not None and value != NOTHING:
            concept[name] = str(value)
            if value == "other":
                concept[f"{name}_description"] = "sample"
    if concept:
        concept["language"] = sample.language.value
        if expected.city is not None:
            concept["city"] = expected.city

    question = expected.first_question
    replies = [PreparedReply(text=f"Dry run: {question.words[0]}?" if question else "Dry run.")]
    replies += [PreparedReply(text="Dry run.")] * (len(sample.messages) - 1)
    actions: list[tuple[str, Mapping[str, Any]]] = []
    if concept:
        actions.append(("save_restaurant_concept", concept))
    if expected.complete_menu:
        dishes: list[dict[str, Any]] = [
            {"name": f"Dish {number}", "price": 10} for number in range(1, MIN_DISHES + 1)
        ]
        for dish, wanted in zip(dishes, expected.dishes, strict=False):
            dish |= wanted.model_dump(exclude_none=True, exclude={"desired_earnings"})
        actions.append(("save_brand_draft", {"add_dishes": dishes}))
        menu = "\n".join(f"{dish['name']}: €{dish['price']}" for dish in dishes)
        replies[-1] = PreparedReply(
            text=f"{replies[-1].text}\n{menu}\nIndicative prices, VAT included."
        )
        for dish, wanted in zip(dishes, expected.dishes, strict=False):
            if wanted.desired_earnings is not None:
                own = {"amount": wanted.desired_earnings, "dish": dish["name"]}
                actions.append(("set_desired_earnings", own))
        for dish, recipe in zip(dishes, expected.recipes, strict=False):
            given = {"source": "file", "file_number": recipe.file, "dish": dish["name"]}
            actions.append(("save_recipe", {"name": f"Recipe of {dish['name']}", **given}))
    if (earnings := expected.desired_earnings) is not None:
        answer = {"not_sure": True} if earnings == "not sure" else {"amount": earnings}
        actions.append(("set_desired_earnings", answer))
    if actions:  # saved before the last reply, when everything has been said
        replies.insert(-1, PreparedReply(actions=tuple(actions)))
    return replies
