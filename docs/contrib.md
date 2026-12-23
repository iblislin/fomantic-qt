# The contrib layer

`fomantic_qt.contrib` is a layer of composite widgets. A composite widget combines core
components into a new widget. This page states the rules of the layer.

## What belongs here

- A composite widget that Fomantic-UI does not have.
- A widget that Fomantic-UI has belongs in the core, not in contrib.

## How contrib depends on the core

- The core is every module of `fomantic_qt` except `contrib`.
- A contrib module imports the core. The core never imports a contrib widget.
- A contrib widget is built from the core components and their tokens.
- Some contrib modules also import private helpers of the core, whose names start with `_`.

## What is outside the acceptance work

- Contrib is not part of the acceptance specification ([acceptance-spec.md](acceptance-spec.md)).
- The browser harness does not compare a contrib widget with Fomantic-UI. Fomantic-UI has no
  such widget to compare with.
- Each contrib widget has its own behaviour tests. The progress widgets have pixel tests at
  several scales, including 1.0 and 1.5. The download row has tests for its English and its
  Traditional Chinese texts. The path field has pixel tests at the scales 1.0 and 1.5 in both
  languages.

## Adding a widget

1. A new widget gets its own issue.
2. The work starts when a second application needs the widget.

## Distribution

Contrib ships in the same distribution as the core. A separate distribution is only for a layer
that needs its own release dates.
