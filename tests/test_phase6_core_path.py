from app.multi_agent.core_path import CorePath, select_core_path


def test_no_reviewer_is_the_default_core_path() -> None:
    assert select_core_path() == CorePath.no_reviewer


def test_reviewer_requires_an_explicit_experimental_flag() -> None:
    assert (
        select_core_path(enable_experimental_reviewer=True)
        == CorePath.experimental_reviewer
    )
