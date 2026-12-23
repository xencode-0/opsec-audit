"""Command line: start the web interface, or score a saved answers file."""

from __future__ import annotations

import argparse
import json
import sys
import threading
import webbrowser
from datetime import date
from pathlib import Path

from .app import create_app
from .catalog import load_catalog
from .reports import FORMATS
from .scoring import AnswerError, assess


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="opsec-audit", description=__doc__)
    commands = parser.add_subparsers(dest="command")

    serve = commands.add_parser("serve", help="start the web interface (default)")
    serve.add_argument("--port", type=int, default=5050)
    serve.add_argument("--no-browser", action="store_true", help="do not open a browser window")

    report = commands.add_parser("report", help="score a saved answers file")
    report.add_argument("answers", type=Path, help="JSON file saved from the web interface")
    report.add_argument("--format", choices=sorted(FORMATS), default="markdown")
    report.add_argument("--output", type=Path, help="write to this file instead of the terminal")
    return parser


def run_server(port: int, open_browser: bool) -> int:
    url = f"http://127.0.0.1:{port}"
    print(f"opsec-audit is running at {url} (press Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.8, webbrowser.open, args=(url,)).start()
    create_app().run(host="127.0.0.1", port=port, debug=False)
    return 0


def write_report(answers_path: Path, format_name: str, output: Path | None) -> int:
    try:
        saved = json.loads(answers_path.read_text("utf-8"))
        if not isinstance(saved, dict):
            raise AnswerError("The answers file must contain a JSON object")
        assessment = assess(load_catalog(), saved.get("answers", {}), saved.get("profile", "everyday"))
        text = FORMATS[format_name].render(assessment, date.today())
        if output:
            output.write_text(text, "utf-8")
            print(f"Report written to {output}")
        else:
            print(text)
    except (OSError, ValueError) as exc:  # AnswerError and JSONDecodeError are ValueErrors
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "report":
        return write_report(args.answers, args.format, args.output)
    return run_server(getattr(args, "port", 5050), not getattr(args, "no_browser", False))


if __name__ == "__main__":
    raise SystemExit(main())
