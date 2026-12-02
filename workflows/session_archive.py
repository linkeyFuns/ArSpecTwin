"""Build/reopen reference archives or serve the versioned history platform."""

import argparse
import json
from pathlib import Path

from arspectwin.platform.m1_archive_runtime import ArchivePlatformRuntime
from arspectwin.platform.m1_session_archive import ArchiveBrowser, build_archive


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="Register saved files without copying or computing")
    build.add_argument("config", type=Path)
    build.add_argument("output", type=Path)
    show = commands.add_parser("catalog", help="Reopen an existing read-only archive")
    show.add_argument("archive_directory", type=Path)
    serve = commands.add_parser(
        "serve", help="Serve fresh session or an existing archive; never resume old jobs"
    )
    serve.add_argument("config", type=Path)
    serve.add_argument("output", type=Path)
    serve.add_argument("--archive-directory", type=Path, default=None)
    args = parser.parse_args()
    if args.command == "build":
        result = build_archive(args.config, args.output)
        print(
            json.dumps(
                dict(
                    archive_id=result["archive_id"],
                    entry_count=len(result["entries"]),
                    automatic_resume=False,
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
    elif args.command == "catalog":
        print(
            json.dumps(
                ArchiveBrowser(args.archive_directory).catalog(), ensure_ascii=False, indent=2
            )
        )
    else:
        ArchivePlatformRuntime(
            args.config, args.output, archive_directory=args.archive_directory
        ).serve()


if __name__ == "__main__":
    main()
