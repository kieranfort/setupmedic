"""Built-in checks. Importing a module registers the checks inside it."""

from devsetup_doctor.core.registry import Registry, registry


def load() -> Registry:
    from devsetup_doctor.diagnostics import (  # noqa: F401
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
