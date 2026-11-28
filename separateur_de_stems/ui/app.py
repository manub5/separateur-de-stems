"""Application entry point for the PySide6 desktop interface."""

import argparse
import os
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from separateur_de_stems.ui import i18n
from separateur_de_stems.ui.main_window import MainWindow
from separateur_de_stems.ui.settings import Settings
from separateur_de_stems.ui.single_instance import SingleInstance

__all__ = ["build_parser", "main"]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="separateur-de-stems-ui",
        description="Desktop stem separator.",
    )
    parser.add_argument(
        "--file",
        action="append",
        default=[],
        help="Audio file to add to the queue (repeatable).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if sys.platform.startswith("linux"):
        platform = "wayland" if os.environ.get("XDG_SESSION_TYPE") == "wayland" else "xcb"
        os.environ.setdefault("QT_QPA_PLATFORM", platform)

    app = QApplication.instance() or QApplication(sys.argv[:1])
    paths = [str(Path(path).absolute()) for path in args.file]
    try:
        with SingleInstance() as instance:
            reply = instance.route(paths)
            if reply is not None:
                if reply["status"] != "ok":
                    print("The separator window could not accept the request.", file=sys.stderr)
                    return 1
                for path in reply["rejected"]:
                    print(f"File not added: {path}", file=sys.stderr)
                return int(bool(reply["rejected"]))
            settings = Settings()
            i18n.install_translators(app, settings.language)
            app.setStyleSheet(Path(__file__).with_name("theme.qss").read_text(encoding="utf-8"))
            window = MainWindow(settings=settings)
            instance.listen(window.receive_files)
            if paths:
                window.add_files(paths)
            window.show()
            return app.exec()
    except (OSError, RuntimeError, ValueError) as error:
        print(f"separateur-de-stems-ui: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
