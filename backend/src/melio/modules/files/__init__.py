"""Uploads, file checks, text extraction and storage.

Public functions for other modules are exported here, and so is the socket that
`melio.integrations` plugs a storage into.
"""

from melio.modules.files.api.schemas import FileOut
from melio.modules.files.application.deletion import remove_unrecorded
from melio.modules.files.application.generated import add_generated_image
from melio.modules.files.application.reading import get_file, list_files, read_for_agent
from melio.modules.files.application.uploads import (
    add_file,
    check_upload,
    discard_upload,
    store_upload,
)
from melio.modules.files.domain.file import (
    MAX_FILE_SIZE,
    MAX_FILES,
    CreatorFile,
    FileType,
    Problem,
    ReadAs,
)
from melio.modules.files.ports import FileStorage

__all__ = [
    "MAX_FILES",
    "MAX_FILE_SIZE",
    "CreatorFile",
    "FileOut",
    "FileStorage",
    "FileType",
    "Problem",
    "ReadAs",
    "add_file",
    "add_generated_image",
    "check_upload",
    "discard_upload",
    "get_file",
    "list_files",
    "read_for_agent",
    "remove_unrecorded",
    "store_upload",
]
