"""Command-line interface.

docsorter serve              start the dashboard (http://127.0.0.1:8000)
docsorter watch              process files dropped into the inbox folder
docsorter process FILE|DIR   process files once
docsorter samples [DIR]      create synthetic demo documents
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from docsorter.config import get_settings


def _pipeline():  # type: ignore[no-untyped-def]
    from docsorter.pipeline import Pipeline

    return Pipeline(get_settings())


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from docsorter.web.app import create_app

    settings = get_settings()
    uvicorn.run(
        create_app(settings),
        host=args.host or settings.host,
        port=args.port or settings.port,
        log_level="info",
        server_header=False,
    )
    return 0


def cmd_watch(_: argparse.Namespace) -> int:
    from docsorter.watcher import InboxWatcher

    settings = get_settings()
    pipeline = _pipeline()
    try:
        InboxWatcher(pipeline, settings.inbox, settings.watch_interval_s).run_forever()
    except KeyboardInterrupt:
        pass
    return 0


def cmd_process(args: argparse.Namespace) -> int:
    from docsorter.extract import UnsupportedFileError
    from docsorter.pipeline import FileTooLargeError

    pipeline = _pipeline()
    target = Path(args.path)
    files = sorted(p for p in target.iterdir() if p.is_file()) if target.is_dir() else [target]
    failures = 0
    for path in files:
        try:
            result = pipeline.process(path)
        except (UnsupportedFileError, FileTooLargeError) as exc:
            print(f"✗ {path.name}: {exc}")
            failures += 1
            continue
        doc = result.document
        if result.duplicate:
            print(f"• {path.name}: already processed (#{doc['id']})")
        else:
            confidence = doc.get("confidence") or 0
            print(f"✓ {path.name} → {doc['stored_path']}  [{doc['doc_type']}, {confidence:.0%}]")
            if args.verbose:
                print(json.dumps(doc["fields"], indent=2))
    return 1 if failures else 0


def cmd_samples(args: argparse.Namespace) -> int:
    from docsorter.samples import write_samples

    directory = Path(args.directory or get_settings().inbox)
    for path in write_samples(directory):
        print(f"created {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="docsorter", description=__doc__.split("\n")[0])
    parser.add_argument("--debug", action="store_true", help="verbose logging")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="start the web dashboard")
    serve.add_argument("--host")
    serve.add_argument("--port", type=int)
    serve.set_defaults(func=cmd_serve)

    sub.add_parser("watch", help="watch the inbox folder").set_defaults(func=cmd_watch)

    process = sub.add_parser("process", help="process a file or a folder once")
    process.add_argument("path")
    process.add_argument("-v", "--verbose", action="store_true", help="print extracted fields")
    process.set_defaults(func=cmd_process)

    samples = sub.add_parser("samples", help="create synthetic demo documents")
    samples.add_argument("directory", nargs="?")
    samples.set_defaults(func=cmd_samples)

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
