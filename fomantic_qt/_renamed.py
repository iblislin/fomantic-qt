# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A value that had the name of a method of Qt has another name since 0.19.0 (#74). A read of the old name
gives the method of Qt, and nothing can be said there without another object in its place. A write would
hide the method again and do nothing else, so it says where the value went."""


def renamed(old: str, new: str):
    """A class decorator: ``obj.old = value`` raises an ``AttributeError`` that names ``new``."""
    def wrap(cls):
        base = cls.__setattr__

        def __setattr__(self, name, value):
            if name == old:
                raise AttributeError(f"{cls.__name__}.{old} is renamed to {cls.__name__}.{new} (0.19.0); "
                                     f"{old}() is the method of Qt")
            base(self, name, value)

        cls.__setattr__ = __setattr__
        return cls
    return wrap
