"""Tiny bootstrap entrypoint for the log analysis CLI.

This file intentionally stays minimal:

- keep `python main.py ...` usable from the project root
- avoid duplicating argument parsing logic
- forward everything to `logpdf.cli.main()`
"""

from logpdf.cli import main


if __name__ == "__main__":
    # All command parsing and orchestration live in `logpdf.cli`.
    raise SystemExit(main())
