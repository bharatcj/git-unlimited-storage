# Contributing

Thanks for considering it. This project is small on purpose, and the bar for
adding surface area is high, but fixes, ports and documentation improvements are
always welcome.

## Getting set up

Neither test suite touches the network. You do not need a GitHub token to work on
this project.

```bash
cd python
python -m venv .venv
.venv/bin/pip install httpx pytest pytest-asyncio ruff
.venv/bin/python -m pytest
```

```bash
cd node
npm test
```

The Node package has no dependencies at all. If a change would add one, open an
issue first and make the case.

## House style

- **No comments in the source.** The code is written to be readable without them,
  and everything that needs explaining lives in `docs/`. If a function needs a
  comment to be understood, it needs a better name or a smaller body.
- Small functions, explicit names, early returns.
- Errors carry a status code and a machine readable code, so callers can map them
  onto HTTP without string matching.
- Python and Node implementations stay behaviourally identical. A change to one
  needs the matching change in the other, including tests.

## Adding a file format

1. Add the magic byte check to `sniff` in both `validation.py` and `validation.js`.
2. Add the extension to `EXTENSION_MEDIA_TYPES` and to the right entry in
   `KIND_EXTENSIONS`.
3. Add a detection test and a rejection test to both suites.
4. Mention it in the FAQ's accepted formats list.

Formats that can execute script do not get added. SVG is refused deliberately and
that is not a bug.

## Porting to another language

Ports are the most useful contribution right now. Go, PHP, Ruby and Rust are all
open. A port is complete when it has:

- The same public interface: `put`, `put_many`, `get`, `stream`, `head`, `delete`,
  `list`, `walk`, `usage`, `assert_private`.
- Magic byte validation with the same accepted formats and the same refusals.
- Key generation with slugifying, random suffixes, date sharding and traversal
  rejection.
- Serialized writes and backoff that honours `Retry-After`.
- A test suite that runs offline against a stubbed transport.
- A README in the same shape as `python/README.md`.

Put it in a top level folder named after the language.

## Pull requests

- One concern per pull request.
- Tests for anything that changes behaviour.
- Update the docs in the same pull request, not a follow up.
- Say what you tested and how.

## Reporting bugs

Open an issue with the language, the version, what you expected, what happened,
and the smallest reproduction you can manage. Never paste a token, a repository
name you would rather keep private, or a real object key.

## Security issues

Do not open a public issue. See [SECURITY.md](SECURITY.md).
