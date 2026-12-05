# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Discover component plug-ins under harness/components/."""

from __future__ import annotations

import importlib
import pkgutil

from harness import components as _pkg
from harness.component import Component


class RegistryError(RuntimeError):
    pass


def module_name(component_name: str) -> str:
    return component_name.replace("-", "_")


def discover() -> dict[str, Component]:
    """{component name: Component} for every module in harness/components/."""
    found: dict[str, Component] = {}
    for info in sorted(pkgutil.iter_modules(_pkg.__path__), key=lambda i: i.name):
        if info.name.startswith("_"):
            continue
        mod = importlib.import_module(f"{_pkg.__name__}.{info.name}")
        comp = getattr(mod, "COMPONENT", None)
        if not isinstance(comp, Component):
            raise RegistryError(f"harness/components/{info.name}.py has no COMPONENT "
                                f"(a harness.component.Component instance)")
        if module_name(comp.name) != info.name:
            raise RegistryError(f"harness/components/{info.name}.py declares component "
                                f"{comp.name!r}; the module must be named "
                                f"{module_name(comp.name)}.py")
        found[comp.name] = comp
    return found
