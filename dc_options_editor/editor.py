"""PySide6 GUI editor for ``dc_options.Options`` instances."""

from __future__ import annotations

from dataclasses import MISSING, fields, is_dataclass
from functools import partial
from types import FrameType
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
from dc_options.metadata import OptionMeta

_NO_VALUE = object()


class CollapsibleSection(QWidget):
    """A simple collapsible container for nested dataclasses."""

    def __init__(self, title: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._button = QToolButton(self)
        self._button.setText(title)
        self._button.setCheckable(True)
        self._button.setChecked(False)
        self._button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self._button.setArrowType(Qt.DownArrow)

        self._content = QFrame(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._button)
        layout.addWidget(self._content)

        self._button.toggled.connect(self._toggle)
        # Sync initial visibility with default checked state.
        self._toggle(self._button.isChecked())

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
    def __init__(self, value: int, meta: OptionMeta, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._spin = QSpinBox(self)
        lower, upper = meta.bounds or (None, None)
        self._spin.setRange(
            int(lower) if lower is not None else -1_000_000,
            int(upper) if upper is not None else 1_000_000,
        )
        if meta.step is not None:
            self._spin.setSingleStep(int(meta.step))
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
    def __init__(self, value: float, meta: OptionMeta, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._spin = QDoubleSpinBox(self)
        lower, upper = meta.bounds or (None, None)
        self._spin.setRange(
            float(lower) if lower is not None else -1_000_000.0,
            float(upper) if upper is not None else 1_000_000.0,
        )
        if meta.step is not None:
            self._spin.setSingleStep(float(meta.step))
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
        self._sections: list[CollapsibleSection] = []
        self.setWindowTitle(f"{options.__class__.__name__} Editor")
        self.resize(720, 640)

        root_layout = QVBoxLayout(self)

        controls = QHBoxLayout()
        expand_all_btn = QToolButton(self)
        expand_all_btn.setText("Expand all")
        collapse_all_btn = QToolButton(self)
        collapse_all_btn.setText("Collapse all")
        controls.addWidget(expand_all_btn)
        controls.addWidget(collapse_all_btn)
        controls.addStretch()
        root_layout.addLayout(controls)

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

        expand_all_btn.clicked.connect(self._expand_all_sections)
        collapse_all_btn.clicked.connect(self._collapse_all_sections)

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
            meta = self._meta(field)
            label_text = meta.label or field.name

            if is_dataclass(value):
                section = CollapsibleSection(label_text)
                inner = QFormLayout()
                inner.setLabelAlignment(Qt.AlignLeft)
                inner.setFormAlignment(Qt.AlignTop)
                section.set_content_layout(inner)
                section.set_description(meta.description)
                self._attach_section_reset(section, field, meta, path)
                self._sections.append(section)
                self._build_fields(inner, value.__class__, value, prefix=path + ".")
                layout.addRow(section)
                continue

            editor = self._create_editor(field, value, meta)
            if editor is None:
                continue

            editor.valueChanged.connect(partial(self._options.set, path))
            editor.setEnabled(meta.editable)
            description = meta.description
            if description:
                editor.setToolTip(description)

            label = QLabel(label_text)
            if description:
                label.setToolTip(description)
            self._attach_field_reset_menu(label, editor, field, meta, path)
            layout.addRow(label, editor)

    def _create_editor(self, field, value: Any, meta: OptionMeta) -> Optional[ValueEditor]:
        declared_type = self._strip_optional(field.type)
        sentinel = _NO_VALUE if value is None else value
        initial = self._initial_value(sentinel, field, meta)

        if meta.choices:
            return ChoiceEditor(initial, meta.choices, meta.labels)

        if self._is_bool_type(declared_type):
            return BoolEditor(bool(initial))

        if declared_type is int:
            return IntEditor(int(initial or 0), meta)

        if declared_type is float:
            return FloatEditor(float(initial or 0.0), meta)

        return StringEditor(str(initial) if initial is not None else "")

    def _attach_field_reset_menu(self, label: QLabel, editor: ValueEditor, field, meta: OptionMeta, path: str) -> None:
        if not self._has_default(field, meta):
            return

        def make_handler(widget):
            def handler(pos):
                menu = QMenu(widget)
                action = menu.addAction("Reset to default")
                action.triggered.connect(lambda: self._reset_value(editor, field, meta, path))
                menu.exec(widget.mapToGlobal(pos))

            return handler

        for widget in (label, editor):
            widget.setContextMenuPolicy(Qt.CustomContextMenu)
            widget.customContextMenuRequested.connect(make_handler(widget))

    def _attach_section_reset(self, section: CollapsibleSection, field, meta: OptionMeta, path: str) -> None:
        if not self._has_default(field, meta):
            return

        def make_handler(widget):
            def handler(pos):
                menu = QMenu(widget)
                action = menu.addAction("Reset section to default")
                action.triggered.connect(lambda: self._reset_section(field, meta, path))
                menu.exec(widget.mapToGlobal(pos))

            return handler

        for widget in (section, section.header_button()):
            widget.setContextMenuPolicy(Qt.CustomContextMenu)
            widget.customContextMenuRequested.connect(make_handler(widget))

    def _reset_value(self, editor: ValueEditor, field, meta: OptionMeta, path: str) -> None:
        value = self._coerce_default_for_editor(editor, field, meta)
        editor.set_value(value)
        self._options.set(path, value)

    def _reset_section(self, field, meta: OptionMeta, path: str) -> None:
        value = self._compute_default(field, meta)
        if value is None:
            return
        self._options.set(path, value)
        self._refresh_form()

    def _refresh_form(self) -> None:
        self._clear_layout(self._form)
        self._sections.clear()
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
    def _initial_value(value: Any, field, meta: OptionMeta) -> Any:
        if value is not _NO_VALUE and value is not None:
            return value
        default = OptionsEditor._default_value(field, meta)
        if default is not MISSING:
            return default
        return None

    @staticmethod
    def _has_default(field, meta: OptionMeta) -> bool:
        return OptionsEditor._default_value(field, meta) is not MISSING

    @staticmethod
    def _compute_default(field, meta: OptionMeta) -> Any:
        default = OptionsEditor._default_value(field, meta)
        return None if default is MISSING else default

    @staticmethod
    def _coerce_default_for_editor(editor: ValueEditor, field, meta: OptionMeta) -> Any:
        value = OptionsEditor._compute_default(field, meta)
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
    def _default_value(field, meta: OptionMeta) -> Any:
        if field.default is not MISSING:
            return field.default
        if field.default_factory is not MISSING:
            return field.default_factory()
        if callable(meta.default_factory):
            return meta.default_factory()
        if meta.default is not None or meta.default is False:
            return meta.default
        return MISSING

    @staticmethod
    def _meta(field) -> OptionMeta:
        raw = field.metadata.get("option")
        if isinstance(raw, OptionMeta):
            return raw
        if raw is None:
            return OptionMeta()
        if isinstance(raw, dict):
            bounds = raw.get("bounds")
            if bounds is None and ("min" in raw or "max" in raw):
                bounds = (raw.get("min"), raw.get("max"))
            if bounds is None and "range" in raw:
                bounds = raw.get("range")
            return OptionMeta(
                label=raw.get("label"),
                description=raw.get("description"),
                editable=raw.get("editable", True),
                required=raw.get("required", False),
                step=raw.get("step"),
                choices=raw.get("choices"),
                choice_strict=raw.get("choice_strict", True),
                labels=raw.get("labels"),
                serialize=raw.get("serialize"),
                deserialize=raw.get("deserialize"),
                bounds=bounds,
                default=raw.get("default"),
                default_factory=raw.get("default_factory"),
                doc=raw.get("doc"),
            )
        return OptionMeta()

    def _expand_all_sections(self) -> None:
        for section in self._sections:
            section.header_button().setChecked(True)
            section._toggle(True)

    def _collapse_all_sections(self) -> None:
        for section in self._sections:
            section.header_button().setChecked(False)
            section._toggle(False)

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
