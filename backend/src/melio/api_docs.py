"""What `/docs` and `backend/openapi.json` say about the API as a whole (task 7.11).

Each request is described next to its code.
"""

from fastapi.routing import APIRoute

DESCRIPTION = """\
What the Melio website and the Melio team can ask for.

- **Studio** (`/v1/studio`): what creators do. A creator only reaches what is theirs. Anything
  that belongs to somebody else is answered as if it did not exist.
- **HQ** (`/v1/hq`): what the Melio team does.

### Who is asking

For now this only works on a developer's computer, with a stand-in for the login: Studio requests
send the header `X-Dev-Creator-Id`, and HQ requests send `X-Dev-HQ-User`. On this page, fill them
in with the **Authorize** button. The real login will replace both.

### Errors

Every error has the same format:

```json
{"code": "email_taken", "message": "...", "details": {}}
```

`code` never changes, so use it to decide what to do. `message` is in English and for developers.
`details` depends on the code, and can be empty.

| Status | Meaning |
|---|---|
| 401 | `not_authenticated`: the header that says who is asking is missing or not valid. |
| 403 | It is not allowed yet. |
| 404 | It does not exist, or it belongs to somebody else. |
| 409 | It is valid, but not possible as things are now. Each request says when. |
| 422 | Something sent is not valid. With `invalid_request`, `details.errors` has the `field` and \
the `problem` of each mistake. Other codes, such as `invalid_city`, are about one rule. |
| 500 | `internal_error`: something went wrong on our side. |

### Formats

- **Money** is in cents, never with decimals: `{"amount_minor": 1250, "currency": "EUR"}` is
  €12.50. What the AI costs is apart, in millionths of a dollar.
- **Dates** are in UTC, such as `2026-12-30T09:00:00Z`.
- **Empty** values are sent as `null`. They are never left out.
- **Long lists** come in pages of up to `limit`. To get the next page, send the `next_before` of
  the last one as `before`. It is `null` on the last page.
- **Texts** written by creators or the assistant can contain anything: show them as plain text.
"""

TAGS = [
    {"name": "Studio: profile", "description": "The creator's own details and privacy notice."},
    {
        "name": "Studio: conversations",
        "description": "Talking with the assistant that builds the brand. Each conversation "
        "makes one brand.",
    },
    {"name": "Studio: files", "description": "What the creator attached, and their images."},
    {
        "name": "Studio: brands",
        "description": "The brand that comes out of a conversation, and the decisions that only "
        "the creator can take: accepting the concept, choosing the logo and confirming.",
    },
    {"name": "HQ: creators", "description": "The people who make brands with Melio."},
    {"name": "HQ: brands", "description": "The brands of all creators."},
    {"name": "HQ: files", "description": "The files and images of all creators."},
    {"name": "HQ: metrics", "description": "Counts of concepts and conversations."},
    {"name": "Health", "description": "For whoever keeps the service running."},
]


def operation_id(route: APIRoute) -> str:
    """A short name for each request, such as `studio_open_brand`. Tools that write the code of a
    website from the contract use it, so changing the name of a function changes their code.
    """
    parts = route.path_format.strip("/").split("/")
    return f"{parts[1]}_{route.name}" if parts[0] == "v1" else route.name
