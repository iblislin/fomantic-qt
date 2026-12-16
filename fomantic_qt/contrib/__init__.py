# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``fomantic_qt.contrib``: widgets that the Fomantic-UI core does not have, composed from it.

What this layer is: ready-made pieces that an application needs again and again (a download
row, ...), built only from the core components and their tokens, written in the look of the
core, each with its own behaviour tests.

What it is not: a port. Nothing here corresponds to a Fomantic-UI module, so none of it is
compared against Fomantic in the acceptance harness and none of it makes the one-to-one claim
the core makes. The core never imports this package; a module here may import the core, never
the other way round. A contrib module is imported by name (``fomantic_qt.contrib.download``);
importing this package imports nothing.
"""
