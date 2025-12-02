"""Run a demo editor session for a nested Options configuration."""

from __future__ import annotations

from dataclasses import dataclass

from dc_options import Options, option, render
from dc_options_editor import OptionsEditor


@dataclass
class Optimizer(Options):
    name: str = option(default="adam", choices=["adam", "sgd", "adamw"], label="Optimizer")
    lr: float = option(default=0.001, bounds=(1e-5, 1.0), step=1e-4, description="Learning rate")
    weight_decay: float = option(default=0.0, bounds=(0.0, 0.1), step=1e-4)
    momentum: float = option(default=0.9, bounds=(0.0, 0.999), step=0.01)


@dataclass
class Augmentation(Options):
    random_flip: bool = option(default=True)
    random_crop: bool = option(default=False)
    color_jitter: float = option(default=0.0, bounds=(0.0, 1.0), step=0.1)


@dataclass
class Train(Options):
    epochs: int = option(default=50, bounds=(1, 500))
    batch_size: int = option(default=64, bounds=(8, 512), step=8)
    optimizer: Optimizer = option(default_factory=Optimizer)
    augmentation: Augmentation = option(default_factory=Augmentation)


@dataclass
class Logging(Options):
    level: str = option(default="info", choices=["debug", "info", "warning"], label="Log level")
    directory: str = option(default="runs/exp1", description="Where checkpoints and metrics are stored")
    flush_interval: int = option(default=10, bounds=(1, 100))


@dataclass
class Experiment(Options):
    name: str = option(default="baseline", label="Experiment name")
    seed: int = option(default=42, bounds=(0, None))
    train: Train = option(default_factory=Train)
    logging: Logging = option(default_factory=Logging)


if __name__ == "__main__":
    cfg = Experiment()
    OptionsEditor.edit(cfg)
    print(render(cfg, template="docs.md.jinja"))
