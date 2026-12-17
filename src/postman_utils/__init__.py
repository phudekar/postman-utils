from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("postman-utils")
except PackageNotFoundError:  # running from a source checkout without installing
    __version__ = "0.0.0"


def main(argv: list[str] | None = None) -> int:
    from .cli import main as _main

    return _main(argv)


__all__ = ["__version__", "main"]
