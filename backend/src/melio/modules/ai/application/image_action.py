"""The action with which the agent asks for another image (task 5.11, FR-24)."""

from collections.abc import Mapping
from typing import Any, Self

from pydantic import Field, model_validator

from melio.infra.agent_actions import ActionInput, ActionScope, AgentAction, ApprovalLevel
from melio.infra.context import Context
from melio.modules.ai.application.images import LOGO_OPTIONS, images_left, request_images
from melio.modules.ai.domain.images import ImageKind


class RequestImageInput(ActionInput):
    kind: ImageKind = Field(
        description="`main` is the photo of the brand, with several dishes together."
    )
    dish: str | None = Field(
        None, description="Only with `dish`: the name of the dish on the menu."
    )
    how_many: int = Field(
        1, ge=1, le=LOGO_OPTIONS, description="Only for logos, to give the creator options."
    )

    @model_validator(mode="after")
    def _matches_its_kind(self) -> Self:
        if (self.dish is not None) is not (self.kind is ImageKind.DISH):
            raise ValueError("dish goes with the kind dish, and only with it")
        if self.how_many > 1 and self.kind is not ImageKind.LOGO:
            raise ValueError("how_many is only for logos")
        return self


async def _request_image(
    ctx: Context, scope: ActionScope, given: RequestImageInput
) -> Mapping[str, Any]:
    jobs = await request_images(
        ctx,
        scope.conversation_id,
        given.kind,
        dish_name=given.dish,
        how_many=given.how_many,
        creator_id=scope.creator_id,
    )
    return {
        "requested": len(jobs),
        "status": "being made, not ready yet",
        "images_left": await images_left(ctx, scope.conversation_id),
    }


REQUEST_IMAGE = AgentAction(
    name="request_image",
    description=(
        "Asks for a new image of the brand: a logo, the main photo, the packaging or a dish. "
        "Only when the creator asks for one, and only after they have accepted the written "
        "concept: the first images are made then without this action. The image is made from "
        "what is saved in the brand, so if the creator wants it to look different, save that "
        "first with `save_brand_draft`. It does not replace the earlier images. It returns at "
        "once, before the image is ready, with how many more the conversation can have."
    ),
    input_type=RequestImageInput,
    approval=ApprovalLevel.AUTO,
    run=_request_image,
)
