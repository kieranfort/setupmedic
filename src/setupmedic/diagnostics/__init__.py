"""Built-in checks. Importing a module registers the checks inside it."""

from setupmedic.core.registry import Registry, registry


def load() -> Registry:
    from setupmedic.diagnostics import (  # noqa: F401
        git_project,
        node_project,
        node_system,
        other_project,
        path_system,
        python_project,
        python_system,
        security,
        tools_system,
    )

    return registry
