import asyncio
import pathlib
import sys

from gitstore import GitStore, GitStoreConfig, PendingUpload


async def main(paths: list[str]) -> None:
    config = GitStoreConfig.from_env()

    async with GitStore(config) as store:
        await store.assert_private()

        usage = await store.usage()
        print(f"repository : {usage.repo}")
        print(f"private    : {usage.private}")
        print(f"size       : {usage.size_bytes / 1024 / 1024:.2f} MB")
        print()

        if not paths:
            print("Pass one or more file paths to upload them.")
            return

        uploads = [
            PendingUpload(
                data=pathlib.Path(path).read_bytes(),
                folder="gallery",
                filename=pathlib.Path(path).name,
                kind="auto",
            )
            for path in paths
        ]

        stored = await store.put_many(uploads, message=f"add {len(uploads)} files")

        for item in stored:
            print(f"key      : {item.key}")
            print(f"size     : {item.size} bytes")
            print(f"type     : {item.media_type}")
            print(f"checksum : {item.checksum[:16]}")
            print(f"serve at : {item.public_path}")
            print()

        listing = await store.list("gallery")
        print(f"gallery now holds {len(listing)} objects")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
