import argparse
import asyncio
import pathlib
import sys

from .client import GitStore, PendingUpload
from .config import GitStoreConfig
from .errors import GitStoreError


def _human(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


async def _put(store: GitStore, args: argparse.Namespace) -> int:
    paths = [pathlib.Path(p) for p in args.paths]
    missing = [str(p) for p in paths if not p.is_file()]
    if missing:
        print(f"not a file: {', '.join(missing)}", file=sys.stderr)
        return 1

    uploads = [
        PendingUpload(
            data=path.read_bytes(),
            folder=args.folder,
            filename=path.name,
            kind=args.kind,
        )
        for path in paths
    ]

    stored = (
        await store.put_many(uploads, message=args.message)
        if len(uploads) > 1
        else [
            await store.put(
                uploads[0].data,
                args.folder,
                filename=uploads[0].filename,
                kind=args.kind,
                message=args.message,
            )
        ]
    )

    for item in stored:
        print(f"{item.key}  {_human(item.size)}  {item.media_type}")
    return 0


async def _get(store: GitStore, args: argparse.Namespace) -> int:
    data = await store.get(args.key)
    if args.output:
        pathlib.Path(args.output).write_bytes(data)
        print(f"wrote {_human(len(data))} to {args.output}")
    else:
        sys.stdout.buffer.write(data)
    return 0


async def _ls(store: GitStore, args: argparse.Namespace) -> int:
    if args.recursive:
        entries = [item async for item in store.walk(args.prefix)]
    else:
        entries = await store.list(args.prefix)
    total = 0
    for entry in entries:
        total += entry.size
        print(f"{_human(entry.size):>10}  {entry.key}")
    print(f"{len(entries)} objects, {_human(total)}")
    return 0


async def _rm(store: GitStore, args: argparse.Namespace) -> int:
    removed = await store.delete(args.key, message=args.message)
    print(f"{'deleted' if removed else 'not found'}: {args.key}")
    return 0 if removed else 1


async def _url(store: GitStore, args: argparse.Namespace) -> int:
    from .keys import parse_key
    from .signing import signed_path

    key = parse_key(store.config.normalized_root, args.key)
    print(f"raw : {store.raw_url(key)}")
    cdn = store.cdn_url(key)
    if cdn:
        print(f"cdn : {cdn}")
    if store.config.signing_secret:
        print(f"signed : {signed_path('/media', key, store.config.signing_secret, args.ttl)}")
    return 0


async def _doctor(store: GitStore, _args: argparse.Namespace) -> int:
    usage = await store.usage()
    print(f"repository     : {usage.repo}")
    print(f"default branch : {usage.default_branch}")
    print(f"configured     : {store.config.branch}")
    print(f"private        : {usage.private}")
    print(f"stored         : {_human(usage.size_bytes)}")
    print(f"root folder    : {store.config.normalized_root}")
    print(f"max upload     : {_human(store.config.max_bytes)}")
    print(f"signing secret : {'set' if store.config.signing_secret else 'not set'}")

    if not usage.private and not store.config.public_repo:
        print()
        print("WARNING: this repository is public. Every file you upload is world readable.")
        print("Make it private in Settings, or set GITSTORE_PUBLIC_REPO=true if that is intended.")
        return 1

    if usage.size_bytes > 900 * 1024 * 1024:
        print()
        print("NOTE: the repository is close to the 1 GB soft limit GitHub recommends.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gitstore",
        description="Store and serve files from a private GitHub repository",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    put = sub.add_parser("put", help="upload one or more files")
    put.add_argument("paths", nargs="+")
    put.add_argument("--folder", default="uploads")
    put.add_argument(
        "--kind",
        default="auto",
        choices=["auto", "image", "document", "audio", "video", "archive", "binary"],
    )
    put.add_argument("--message", default=None)
    put.set_defaults(handler=_put)

    get = sub.add_parser("get", help="download one object")
    get.add_argument("key")
    get.add_argument("--output", "-o", default=None)
    get.set_defaults(handler=_get)

    ls = sub.add_parser("ls", help="list stored objects")
    ls.add_argument("prefix", nargs="?", default="")
    ls.add_argument("--recursive", "-r", action="store_true")
    ls.set_defaults(handler=_ls)

    rm = sub.add_parser("rm", help="delete one object")
    rm.add_argument("key")
    rm.add_argument("--message", default=None)
    rm.set_defaults(handler=_rm)

    url = sub.add_parser("url", help="print the URLs for an object")
    url.add_argument("key")
    url.add_argument("--ttl", type=int, default=900)
    url.set_defaults(handler=_url)

    doctor = sub.add_parser("doctor", help="check the repository setup")
    doctor.set_defaults(handler=_doctor)

    return parser


async def _run(args: argparse.Namespace) -> int:
    config = GitStoreConfig.from_env()
    async with GitStore(config) as store:
        return await args.handler(store, args)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except GitStoreError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
