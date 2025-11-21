"""PySide6 GUI editor for ``dc_options.Options`` instances."""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from functools import partial
from typing import Any, Optional, Union, get_args, get_origin, Annotated

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMenu,
    QScrollArea,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from dc_options import Options

_NO_VALUE = object()


class CollapsibleSection(QWidget):
    """A simple collapsible container for nested dataclasses."""

    def __init__(self, title: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._button = QToolButton(self)
        self._button.setText(title)
        self._button.setCheckable(True)
        self._button.setChecked(True)
        self._button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self._button.setArrowType(Qt.DownArrow)

        self._content = QFrame(self)
        self._content.setFrameShape(QFrame.StyledPanel)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._button)
        layout.addWidget(self._content)

        self._button.toggled.connect(self._toggle)

    def set_content_layout(self, layout: QFormLayout) -> None:
        self._content.setLayout(layout)

    def set_description(self, text: Optional[str]) -> None:
        if text:
            self._button.setToolTip(text)
            self._content.setToolTip(text)

    def header_button(self) -> QToolButton:
        return self._button

    def _toggle(self, checked: bool) -> None:
        self._button.setArrowType(Qt.DownArrow if checked else Qt.RightArrow)
        self._content.setVisible(checked)


class ValueEditor(QWidget):
    """Base class for concrete value editors."""

    valueChanged = Signal(object)

    def get_value(self) -> Any:  # pragma: no cover - interface
        raise NotImplementedError

    def set_value(self, value: Any) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class BoolEditor(ValueEditor):
    def __init__(self, value: bool, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._box = QCheckBox(self)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._box)
        self._box.toggled.connect(lambda _: self.valueChanged.emit(self.get_value()))
        self.set_value(value)

    def get_value(self) -> bool:
        return bool(self._box.isChecked())

    def set_value(self, value: bool) -> None:
        self._box.setChecked(bool(value))


class IntEditor(ValueEditor):
    def __init__(self, value: int, meta: dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._spin = QSpinBox(self)
        self._spin.setRange(int(meta.get("min", -1_000_000)), int(meta.get("max", 1_000_000)))
        if meta.get("step") is not None:
            self._spin.setSingleStep(int(meta["step"]))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._spin)
        self._spin.valueChanged.connect(lambda _: self.valueChanged.emit(self.get_value()))
        self.set_value(value)

    def get_value(self) -> int:
        return int(self._spin.value())

    def set_value(self, value: int) -> None:
        self._spin.setValue(int(value))


class FloatEditor(ValueEditor):
    def __init__(self, value: float, meta: dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._spin = QDoubleSpinBox(self)
        self._spin.setRange(float(meta.get("min", -1_000_000.0)), float(meta.get("max", 1_000_000.0)))
        if meta.get("step") is not None:
            self._spin.setSingleStep(float(meta["step"]))
        self._spin.setDecimals(6)
        self._spin.setKeyboardTracking(False)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._spin)
        self._spin.valueChanged.connect(lambda _: self.valueChanged.emit(self.get_value()))
        self.set_value(value)

    def get_value(self) -> float:
        return float(self._spin.value())

    def set_value(self, value: float) -> None:
        self._spin.setValue(float(value))


class StringEditor(ValueEditor):
    def __init__(self, value: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._line = QLineEdit(self)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._line)
        self._line.textChanged.connect(lambda _: self.valueChanged.emit(self.get_value()))
        self.set_value(value)

    def get_value(self) -> str:
        return self._line.text()

    def set_value(self, value: str) -> None:
        self._line.setText(str(value))


class ChoiceEditor(ValueEditor):
    def __init__(self, value: Any, choices: list[Any], labels: Optional[list[str]] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._combo = QComboBox(self)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._combo)
        labels = labels or []
        for idx, choice in enumerate(choices):
            text = labels[idx] if idx < len(labels) else str(choice)
            self._combo.addItem(text, choice)
        if value in choices:
            self._combo.setCurrentIndex(choices.index(value))
        self._combo.currentIndexChanged.connect(lambda _: self.valueChanged.emit(self.get_value()))

    def get_value(self) -> Any:
        data = self._combo.currentData()
        return data if data is not None else self._combo.currentText()

    def set_value(self, value: Any) -> None:
        for idx in range(self._combo.count()):
            if self._combo.itemData(idx) == value:
                self._combo.setCurrentIndex(idx)
                return


class OptionsEditor(QDialog):
    """Form-based editor driven by dc_options metadata."""

    def __init__(self, options: Options, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._options = options
        self.setWindowTitle(f"{options.__class__.__name__} Editor")
        self.resize(720, 640)

        root_layout = QVBoxLayout(self)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        container = QWidget(scroll)
        form = QFormLayout(container)
        form.setLabelAlignment(Qt.AlignLeft)
        form.setFormAlignment(Qt.AlignTop)
        self._form = form
        self._build_fields(self._form, options.__class__, options, prefix="")
        scroll.setWidget(container)
        root_layout.addWidget(scroll)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        root_layout.addWidget(buttons)

    @classmethod
    def edit(cls, options: Options) -> Options:
        app = QApplication.instance() or QApplication([])
        editor = cls(options)
        editor.exec()
        return options

    def _build_fields(self, layout: QFormLayout, datacls, instance, prefix: str) -> None:
        for field in fields(datacls):
            path = prefix + field.name
            value = getattr(instance, field.name)
            meta = field.metadata.get("option", {})
            label_text = meta.get("label") or field.name

            if is_dataclass(value):
                section = CollapsibleSection(label_text)
                inner = QFormLayout()
                inner.setLabelAlignment(Qt.AlignLeft)
                inner.setFormAlignment(Qt.AlignTop)
                section.set_content_layout(inner)
                section.set_description(meta.get("description"))
                self._attach_section_reset(section, meta, path)
                self._build_fields(inner, value.__class__, value, prefix=path + ".")
                layout.addRow(section)
                continue

            editor = self._create_editor(field.type, value, meta)
            if editor is None:
                continue

            editor.valueChanged.connect(partial(self._options.set, path))
            editor.setEnabled(meta.get("editable", True))
            description = meta.get("description")
            if description:
                editor.setToolTip(description)

            label = QLabel(label_text)
            if description:
                label.setToolTip(description)
            self._attach_field_reset_menu(label, editor, meta, path)
            layout.addRow(label, editor)

    def _create_editor(self, annotation: Any, value: Any, meta: dict[str, Any]) -> Optional[ValueEditor]:
        declared_type = self._strip_optional(annotation)
        sentinel = _NO_VALUE if value is None else value
        initial = self._initial_value(sentinel, meta)

        if meta.get("choices"):
            return ChoiceEditor(initial, meta["choices"], meta.get("labels"))

        if self._is_bool_type(declared_type):
            return BoolEditor(bool(initial))

        if declared_type is int:
            return IntEditor(int(initial or 0), meta)

        if declared_type is float:
            return FloatEditor(float(initial or 0.0), meta)

        return StringEditor(str(initial) if initial is not None else "")

    def _attach_field_reset_menu(self, label: QLabel, editor: ValueEditor, meta: dict[str, Any], path: str) -> None:
        if not self._has_default(meta):
            return

        def make_handler(widget):
            def handler(pos):
                menu = QMenu(widget)
                action = menu.addAction("Reset to default")
                action.triggered.connect(lambda: self._reset_value(editor, meta, path))
                menu.exec(widget.mapToGlobal(pos))

            return handler

        for widget in (label, editor):
            widget.setContextMenuPolicy(Qt.CustomContextMenu)
            widget.customContextMenuRequested.connect(make_handler(widget))

    def _attach_section_reset(self, section: CollapsibleSection, meta: dict[str, Any], path: str) -> None:
        if not self._has_default(meta):
            return

        def make_handler(widget):
            def handler(pos):
                menu = QMenu(widget)
                action = menu.addAction("Reset section to default")
                action.triggered.connect(lambda: self._reset_section(meta, path))
                menu.exec(widget.mapToGlobal(pos))

            return handler

        for widget in (section, section.header_button()):
            widget.setContextMenuPolicy(Qt.CustomContextMenu)
            widget.customContextMenuRequested.connect(make_handler(widget))

    def _reset_value(self, editor: ValueEditor, meta: dict[str, Any], path: str) -> None:
        value = self._coerce_default_for_editor(editor, meta)
        editor.set_value(value)
        self._options.set(path, value)

    def _reset_section(self, meta: dict[str, Any], path: str) -> None:
        value = self._compute_default(meta)
        if value is None:
            return
        self._options.set(path, value)
        self._refresh_form()

    def _refresh_form(self) -> None:
        self._clear_layout(self._form)
        self._build_fields(self._form, self._options.__class__, self._options, prefix="")

    def _clear_layout(self, layout: QLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            child_layout = item.layout()
            if widget is not None:
                widget.deleteLater()
            if child_layout is not None:
                self._clear_layout(child_layout)

    @staticmethod
    def _initial_value(value: Any, meta: dict[str, Any]) -> Any:
        if value is not _NO_VALUE and value is not None:
            return value
        if "default" in meta:
            return meta["default"]
        factory = meta.get("default_factory")
        if callable(factory):
            return factory()
        return None

    @staticmethod
    def _has_default(meta: dict[str, Any]) -> bool:
        if "default" in meta:
            return True
        return callable(meta.get("default_factory"))

    @staticmethod
    def _compute_default(meta: dict[str, Any]) -> Any:
        return OptionsEditor._initial_value(_NO_VALUE, meta)

    @staticmethod
    def _coerce_default_for_editor(editor: ValueEditor, meta: dict[str, Any]) -> Any:
        value = OptionsEditor._compute_default(meta)
        if isinstance(editor, BoolEditor):
            return bool(value)
        if isinstance(editor, IntEditor):
            return 0 if value is None else int(value)
        if isinstance(editor, FloatEditor):
            return 0.0 if value is None else float(value)
        if isinstance(editor, ChoiceEditor):
            return value
        if isinstance(editor, StringEditor):
            return "" if value is None else str(value)
        return value

    @staticmethod
    def _strip_optional(annotation: Any) -> Any:
        annotation = OptionsEditor._strip_annotated(annotation)
        origin = get_origin(annotation)
        union_type = getattr(__import__("types"), "UnionType", None)
        if origin in (Union, union_type):
            args = [a for a in get_args(annotation) if a is not type(None)]
            if len(args) == 1:
                return args[0]
        return annotation

    @staticmethod
    def _strip_annotated(annotation: Any) -> Any:
        while get_origin(annotation) is Annotated:
            annotation = get_args(annotation)[0]
        return annotation

    @staticmethod
    def _is_bool_type(annotation: Any) -> bool:
        annotation = OptionsEditor._strip_annotated(annotation)
        if annotation is bool:
            return True
        if isinstance(annotation, type) and annotation.__name__ == "bool":
            return True
        if isinstance(annotation, str) and annotation.lower() == "bool":
            return True
        return False
