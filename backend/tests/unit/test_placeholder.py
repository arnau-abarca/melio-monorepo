"""Placeholder so the test suite runs before the first real tests exist (task 1.3)."""

import melio


def test_package_imports() -> None:
    assert melio.__doc__ == "Melio Core backend."


async def test_async_tests_run() -> None:
    assert True
