"""SPICE GUI Document Server."""

__version__ = "0.3.0"


def main() -> None:
    from .cli import app

    app()
