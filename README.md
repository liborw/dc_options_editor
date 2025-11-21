# dc-options-editor

PySide6-based editor for [`dc-options`](https://github.com/liborw/dc-options). It introspects
`Options` dataclasses, reads field metadata defined via `option()`, and renders
an editable form so you can tweak configuration trees quickly.

## Installation
```bash
pip install dc-options-editor
```
This pulls in both `dc-options` and `PySide6`.

## Usage
```python
from dc_options import option, Options
from dc_options_editor import OptionsEditor

class Train(Options):
    epochs: int = option(default=10, min=1, max=1000)
    lr: float = option(default=0.01, min=0.0)

cfg = Train()
OptionsEditor.edit(cfg)   # opens a modal dialog
cfg.validate()            # run your usual logic afterwards
```
The editor updates the provided instance in place whenever a widget changes.

See `examples/complex.py` for a more elaborate experiment configuration that shows
nested option groups, boolean flags, numeric ranges, and choice fields. Run it via:
```bash
python -m examples.complex
```
```
