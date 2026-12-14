"""Command-line interface.

docuflow serve              start the web app (http://127.0.0.1:8000)
docuflow watch              queue files dropped into the inbox folder
docuflow process FILE|DIR   process files once and print the results
docuflow samples [DIR]      create synthetic demo documents
docuflow import-v1          import the DocSorter v1 history (also runs on start-up)
docuflow health [--watcher] exit 0 if the web app (or the watcher) is healthy
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

from docuflow.config import get_settings


def _pipeline():  # type: ignore[no-untyped-def]
    from docuflow.pipeline import Pipeline

    return Pipeline(get_settings())


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from docuflow.web.app import create_app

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
    from docuflow.watcher import InboxWatcher

    settings = get_settings()
    watcher = InboxWatcher(
        _pipeline(), settings.inbox, settings.watch_interval_s, settings.heartbeat_file
    )
    try:
        watcher.run_forever()
    except KeyboardInterrupt:
        pass
    return 0


def cmd_process(args: argparse.Namespace) -> int:
    from docuflow.db import Document
    from docuflow.errors import DocuFlowError

    pipeline = _pipeline()
    target = Path(args.path)
    files = sorted(p for p in target.iterdir() if p.is_file()) if target.is_dir() else [target]
    failures = 0
    for path in files:
        try:
            result = pipeline.ingest(path, source="cli")
            pipeline.process(result.document_id)
        except DocuFlowError as exc:
            print(f"✗ {path.name}: {exc}")
            failures += 1
            continue
        with pipeline.db.session() as session:
            doc = session.get(Document, result.document_id)
            assert doc is not None
            if doc.status == "failed":
                print(f"✗ {path.name}: {doc.error}")
                failures += 1
                continue
            flag = "  [check]" if doc.low_confidence else ""
            print(
                f"✓ {path.name} → {doc.proposed_folder}/{doc.proposed_filename}"
                f"  ({doc.category}, {doc.confidence or 0:.0%}){flag}"
            )
            if args.verbose:
                fields = {f.key: f.value for f in doc.fields}
                print(json.dumps(fields, indent=2, ensure_ascii=False))
        if args.approve:
            pipeline.approve(result.document_id)
    return 1 if failures else 0


def cmd_samples(args: argparse.Namespace) -> int:
    from docuflow.samples import write_samples

    directory = Path(args.directory or get_settings().inbox)
    for path in write_samples(directory):
        print(f"created {path}")
    return 0


def cmd_import_v1(_: argparse.Namespace) -> int:
    from docuflow.db.legacy import import_v1

    settings = get_settings()
    count = import_v1(_pipeline(), settings.legacy_db_path)
    print(f"Imported {count} documents from DocSorter v1")
    return 0


def cmd_health(args: argparse.Namespace) -> int:
    settings = get_settings()
    if args.watcher:
        # The watcher touches its heartbeat file after every scan.
        try:
            age = time.time() - settings.heartbeat_file.stat().st_mtime
        except FileNotFoundError:
            return 1
        return 0 if age < settings.watch_interval_s * 3 + 60 else 1
    import urllib.request

    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{settings.port}/api/health", timeout=5):  # noqa: S310
            return 0
    except OSError:
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="docuflow", description=__doc__.split("\n")[0])
    parser.add_argument("--debug", action="store_true", help="verbose logging")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="start the web app")
    serve.add_argument("--host")
    serve.add_argument("--port", type=int)
    serve.set_defaults(func=cmd_serve)

    sub.add_parser("watch", help="watch the inbox folder").set_defaults(func=cmd_watch)

    process = sub.add_parser("process", help="process a file or a folder once")
    process.add_argument("path")
    process.add_argument("-v", "--verbose", action="store_true", help="print extracted fields")
    process.add_argument("--approve", action="store_true", help="file the documents without review")
    process.set_defaults(func=cmd_process)

    samples = sub.add_parser("samples", help="create synthetic demo documents")
    samples.add_argument("directory", nargs="?")
    samples.set_defaults(func=cmd_samples)

    sub.add_parser("import-v1", help="import DocSorter v1 history").set_defaults(func=cmd_import_v1)

    health = sub.add_parser("health", help="health check for Docker")
    health.add_argument("--watcher", action="store_true")
    health.set_defaults(func=cmd_health)

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
