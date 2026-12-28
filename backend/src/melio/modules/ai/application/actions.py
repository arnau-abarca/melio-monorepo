"""The action registry (task 2.11): the only things the agent can do."""

import json
from collections.abc import Iterable, Mapping
from typing import Any

from pydantic import ValidationError

from melio.infra.agent_actions import ActionScope, AgentAction, ApprovalLevel
from melio.infra.context import Context
from melio.kernel.errors import DomainError
from melio.modules import brands
from melio.modules.ai.application.image_action import REQUEST_IMAGE
from melio.modules.ai.ports import ActionCall, ActionDefinition, ActionResult


class ActionRegistry:
    def __init__(self, actions: Iterable[AgentAction[Any]]) -> None:
        self._actions: dict[str, AgentAction[Any]] = {}
        for action in actions:
            if action.approval is not ApprovalLevel.AUTO:
                raise ValueError(f"{action.name} needs a person, so the agent cannot have it")
            if action.name in self._actions:
                raise ValueError(f"There are two actions called {action.name}")
            self._actions[action.name] = action

    @property
    def definitions(self) -> tuple[ActionDefinition, ...]:
        """What the model is told. Always in the same order, so it can be reused at low cost."""
        return tuple(
            ActionDefinition(
                name=action.name,
                description=action.description,
                input_schema=action.input_type.model_json_schema(),
            )
            for action in self._actions.values()
        )

    async def run(self, ctx: Context, scope: ActionScope, call: ActionCall) -> ActionResult:
        """Checks what the model sent and runs the action.

        A mistake is explained to the model, so that it can correct it, and saves nothing.
        Anything unexpected is raised as usual.
        """
        action = self._actions.get(call.name)
        if action is None:
            return _error(call, "unknown_action", "This action does not exist")
        try:
            given = action.input_type.model_validate(dict(call.input))
            async with ctx.session.begin_nested():  # undoes a half-finished action
                outcome = await action.run(ctx, scope, given)
        except ValidationError as error:
            problems = [
                {"field": ".".join(map(str, e["loc"])), "problem": e["msg"]}
                for e in error.errors(include_url=False, include_context=False, include_input=False)
            ]
            return _error(call, "invalid_input", "Correct these fields", {"fields": problems})
        except DomainError as error:
            return _error(call, error.code, error.message, error.details)
        return ActionResult(call.id, _json(outcome))


def _error(
    call: ActionCall, code: str, message: str, details: Mapping[str, Any] | None = None
) -> ActionResult:
    content = {"saved": False, "code": code, "message": message, "details": details or {}}
    return ActionResult(call.id, _json(content), is_error=True)


def _json(content: Mapping[str, Any]) -> str:
    return json.dumps(content, ensure_ascii=False)


brand_builder_actions = ActionRegistry([*brands.AGENT_ACTIONS, REQUEST_IMAGE])
