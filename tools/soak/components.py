# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""
What tools/soak repeats (#69):

- `<component>: delete`, `: drop` and `: collect` put a new one in a window, show it, start its
  animations and destroy it, each in another way (see ``build``);
- `<component>: use` keeps one and repeats what a user or a program does to it;
- `pyside: ...` is what PySide itself keeps for calls that this library makes often.
"""

WAYS = ('delete', 'drop', 'collect')
ACTIONS = {}


def picture():
    from PySide6.QtGui import QImage
    image = QImage(60, 40, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0xff2185d0)
    return image


def hosted(make):
    from PySide6.QtWidgets import QWidget
    host = QWidget()
    host.setMinimumSize(300, 200)
    host.kept = make(host)
    return host


def components():
    """{name: a function that makes one}."""
    from fomantic_qt import card, comment, feed, form_ui, item, message, nag, step, transition
    from fomantic_qt.accordion import Accordion
    from fomantic_qt.button import Button, LabeledButton
    from fomantic_qt.calendar import CalendarField
    from fomantic_qt.checkbox import Checkbox
    from fomantic_qt.contrib.download import DownloadRow
    from fomantic_qt.contrib.file_path import FilePathField
    from fomantic_qt.contrib.striped_progress import StripedProgress
    from fomantic_qt.contrib.underline_link import UnderlineLinkText
    from fomantic_qt.dimmer import Dimmer
    from fomantic_qt.dropdown import Dropdown
    from fomantic_qt.emoji import Emoji
    from fomantic_qt.flyout import FlyoutContext
    from fomantic_qt.form import FormField
    from fomantic_qt.header import Header
    from fomantic_qt.icon import Icon
    from fomantic_qt.input import Input
    from fomantic_qt.label import Label
    from fomantic_qt.link import Link, LinkText, TextLink
    from fomantic_qt.list import List
    from fomantic_qt.loader import Loader
    from fomantic_qt.menu import Menu
    from fomantic_qt.modal import Modal
    from fomantic_qt.number_input import NumberInput
    from fomantic_qt.placeholder import Placeholder, line
    from fomantic_qt.popup import Popup
    from fomantic_qt.progress import Progress
    from fomantic_qt.rating import Rating
    from fomantic_qt.reveal import Reveal
    from fomantic_qt.search import Search
    from fomantic_qt.segment import Segment
    from fomantic_qt.shape import Shape
    from fomantic_qt.sidebar import Pushable
    from fomantic_qt.slider import Slider
    from fomantic_qt.state import State
    from fomantic_qt.tab import Tab
    from fomantic_qt.table import RowSpec, Span, Table
    from fomantic_qt.toast import Toast

    def loading_button():
        button = Button('Save')
        button.set_loading(True)
        return button

    def state():
        button = Button('Save')
        State(button, {'flash': 'Saved'})
        return button

    def toast():
        toast = Toast()
        toast.show_toast('A message', 'A title')
        return toast

    spec = comment.CommentSpec('A name', text='a text', actions=('Reply',))
    return {
        'accordion': lambda: Accordion([('a', 'b'), ('c', 'd')]),
        'button': lambda: Button('Save'),
        'button loading': loading_button,
        'calendar': CalendarField,
        'cards': lambda: card.Cards([card.CardSpec(header='A card')], link=True),
        'checkbox': lambda: Checkbox('x', 'toggle'),
        'comments': lambda: comment.Comments([spec], minimal=True),
        'dimmer': lambda: hosted(lambda host: Dimmer(host, 'wait')),
        'download': DownloadRow,
        'dropdown': lambda: Dropdown(['a', 'b']),
        'emoji': lambda: Emoji(loading=True),
        'feed': lambda: feed.Feed([feed.EventSpec(like='4 Likes')]),
        'file path': lambda: FilePathField(value='/a', label='A folder', default_text=lambda: 'b',
                                           validate=lambda path: 'a problem'),
        'flyout': lambda: FlyoutContext(None, 'left', 'A title', 'a text'),
        'form': lambda: form_ui.Form([form_ui.Field('a', 'A')]),
        'form field': lambda: FormField('Name', error=True, prompt='Wrong'),
        'form field wrapped': lambda: FormField('Name', control=Input()),
        'header': lambda: Header('A header'),
        'icon': lambda: Icon('home', loading=True),
        'input': Input,
        'input action': lambda: Input(action=Button('Add'), error=True),
        'items': lambda: item.Items([item.ItemSpec('A header', header_link=True)]),
        'label': lambda: Label('A label'),
        'labeled button': lambda: LabeledButton('x', '1'),
        'link': lambda: Link('A link', 'a'),
        'link text': lambda: LinkText(['Read the ', TextLink('manual', 'm'), ' or ', TextLink('ask', 'q'), '.']),
        'list': lambda: List(['a', 'b'], 'selection'),
        'loader': lambda: hosted(Loader),
        'menu': lambda: Menu(('a', 'b'), 'vertical'),
        'message': lambda: message.Message('A header', 'a text', closable=True),
        'modal': lambda: hosted(lambda host: Modal(host, 'A title', 'a text', (('OK', 'primary'),))),
        'nag': nag.Nag,
        'number input': lambda: NumberInput(0, 100, 1),
        'placeholder': lambda: Placeholder([line()]),
        'popup': lambda: hosted(lambda host: Popup(host, 'Tip')),
        'progress': lambda: Progress(40, 'a label', active=True),
        'rating': Rating,
        'reveal': lambda: Reveal(picture(), picture()),
        'search': lambda: Search(['a'], loading=True),
        'segment': lambda: Segment('some text'),
        'shape': lambda: Shape(['a', 'b', 'c', 'd', 'e', 'f']),
        'sidebar': Pushable,
        'slider': Slider,
        'state': state,
        'steps': lambda: step.Steps([step.StepSpec('a'), step.StepSpec('b')]),
        'striped progress': lambda: StripedProgress(40),
        'tab': lambda: Tab([('First', 'a pane'), ('Second', 'a pane')]),
        'table': lambda: Table(('a', 'b'), (
            RowSpec((Span('t', 2),), collapsible=True, expanded=True), RowSpec(('x', Button('y'))))),
        'toast': toast,
        'transition': lambda: transition.TransitionBox(80, 40),
        'underline link': lambda: UnderlineLinkText(['Read the ', TextLink('manual', 'm'), '.']),
    }


def shown(make):
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    window = QWidget()
    widget = make()
    QVBoxLayout(window).addWidget(widget)
    window.show()
    return window, widget


def build(name, how):
    """Make one, show it, start its animations, and destroy its window: ``delete`` (deleteLater),
    ``drop`` (its last reference goes), ``collect`` (only a reference cycle refers to it, and the
    collector runs while Qt's animation timer goes from animation to animation)."""
    def prepare(program):
        import gc
        import weakref

        from PySide6.QtCore import QAbstractAnimation, QVariantAnimation
        make = components()[name]
        tick = QVariantAnimation()              # its slot is where the collector runs
        tick.setStartValue(0.0)
        tick.setEndValue(1.0)
        tick.setDuration(1)
        tick.valueChanged.connect(lambda value: gc.collect() if value == 1.0 else None)

        def once(_i):
            track = None
            window, widget = shown(make)
            for part in (widget, *widget.findChildren(type(window))):
                for name in ('tracks', 'animations'):       # a track makes its animation at its first use
                    for track in getattr(part, name, tuple)():
                        getattr(track, 'anim', None)
                getattr(part, 'prompt_animation', int)()    # (of a form field)
                for animation in getattr(part, "_fqt_stage", tick).children():
                    if isinstance(animation, QAbstractAnimation) and animation.group() is None:
                        animation.start()
            animation = part = track = None
            program.loop(4)
            if how == "collect":
                window.me = window
                gone = weakref.ref(window)
                del window, widget
                gc.disable()                    # nothing but the tick may collect it
                tick.start()
                for _ in range(200):
                    program.loop(5)
                    if gone() is None:
                        break
                gc.enable()
                if gone() is not None:
                    raise RuntimeError("the collector did not free the window in a tick")
                program.loop(1)                 # what waits for its deletion
                return
            del widget
            if how == "delete":
                window.deleteLater()
        return once
    return prepare


def uses():
    """{name: (component, what to do with it at repeat i)}."""
    from fomantic_qt.button import Button

    def table(widget, i):
        from fomantic_qt.table import RowSpec
        widget.set_rows([RowSpec((f'r{i}', str(n))) for n in range(5)])

    return {
        'accordion': lambda w, i: w.toggle(i % 2),
        'calendar': lambda w, i: w.show_popup() if i % 2 else w.hide_popup(),
        'button': lambda w, i: (w.setText(f'text {i}'), w.set_loading(i % 2 == 0)),
        'checkbox': lambda w, i: w.setChecked(i % 2 == 0),
        'dropdown': lambda w, i: (w.open(), w.close_menu()),
        'file path': lambda w, i: (w.set_value(f'/a/{i}' if i % 2 else None), w.set_problem(f'wrong {i}')),
        'form field': lambda w, i: w.set_error(i % 2 == 0, f'wrong {i}'),
        'input': lambda w, i: w.set_error(i % 2 == 0),
        'input action': lambda w, i: w.set_action(Button(f'Add {i % 2}') if i % 3 else None),
        'label': lambda w, i: w.set_text(f'label {i}'),
        'menu': lambda w, i: w.set_active_index(i % 2),
        'modal': lambda w, i: w.kept.show_modal() if i % 2 else w.kept.hide_modal(),
        'popup': lambda w, i: w.kept.show_popup() if i % 2 else w.kept.hide_popup(),
        'progress': lambda w, i: (w.set_percent(i % 101), w.set_active(i % 2 == 0)),
        'table': table,
        'toast': lambda w, i: w.show_toast(f'message {i}', 'title', display_time=5),
        'transition': lambda w, i: w.transition.animate('fade', 10),
    }


def use(name):
    def prepare(program):
        window, widget = shown(components()[name])
        program.window = window, widget
        act = uses()[name]
        act(widget, 0)                  # a name that this version does not have fails here

        def once(i):
            act(widget, i)
            program.loop(12)
        return once
    return prepare


def bare(make):
    """What PySide itself keeps for calls that both programs make often: no component at all."""
    def prepare(program):
        once = make()

        def turn(i):
            once(i)
            program.loop(1)
        return turn
    return prepare


def single_shot():
    from PySide6.QtCore import QObject, QTimer

    class Owner(QObject):
        def slot(self):
            pass
    owner = Owner()
    return lambda _i: QTimer.singleShot(0, owner.slot)


def single_shot_function():
    from PySide6.QtCore import QTimer
    return lambda _i: QTimer.singleShot(0, lambda: None)


def single_shot_context():
    from PySide6.QtCore import QObject, QTimer
    owner = QObject()
    return lambda _i: QTimer.singleShot(0, owner, lambda: None)


def single_shot_qt_slot():
    from PySide6.QtCore import QEventLoop, QTimer

    def once(_i):
        run = QEventLoop()
        QTimer.singleShot(0, run.quit)
        run.exec()
    return once


def connect_qt_slot():
    from PySide6.QtCore import QObject

    def once(_i):
        one, other = QObject(), QObject()
        one.destroyed.connect(other.deleteLater)
    return once


def connect_function():
    from PySide6.QtCore import QObject

    def once(_i):
        one = QObject()
        one.destroyed.connect(lambda: None)
    return once


def connect_and_disconnect():
    from PySide6.QtCore import QObject, Signal

    class Owner(QObject):
        done = Signal(int)

        def slot(self, _value):
            pass
    owner = Owner()

    def once(i):
        owner.done.connect(owner.slot)
        owner.done.emit(i)
        owner.done.disconnect(owner.slot)
    return once


def animation():
    from PySide6.QtCore import QVariantAnimation

    def once(_i):
        animation = QVariantAnimation()
        animation.valueChanged.connect(lambda _value: None)
        animation.setCurrentTime(1)
    return once


for _name, _make in (('singleShot, a method', single_shot),
                     ('singleShot, a function', single_shot_function),
                     ('singleShot, a context', single_shot_context),
                     ('singleShot, a slot of Qt', single_shot_qt_slot),
                     ('connect to a slot of Qt', connect_qt_slot),
                     ('connect to a function', connect_function),
                     ('connect and disconnect', connect_and_disconnect), ('animation', animation)):
    ACTIONS[f'pyside: {_name}'] = (bare(_make), 25)
for _name in components():
    for _how in WAYS:
        ACTIONS[f'{_name}: {_how}'] = (build(_name, _how), 25)
for _name in uses():
    ACTIONS[f'{_name}: use'] = (use(_name), 25)
