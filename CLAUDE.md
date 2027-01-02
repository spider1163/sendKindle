# sendKindle

Single-file Python CLI that emails files to a Kindle. Fork of the unmaintained
`kparal/sendKindle`; AGPL-3.0-or-later.

## Commands

```bash
pip install -r requirements-dev.txt   # in a venv
flake8 .                              # 79 columns, must be clean
pytest                                # needs the `openssl` command
pytest -k percent                     # a subset
python3 sendKindle.py --help
```

Don't run the tool to try a change: without a config it writes
`~/.config/sendKindle/sendKindle.cfg`, with one it sends a real email. Use the
tests, or set `HOME` to a temporary directory.

## Layout

- `sendKindle.py`: everything, constants first. `main()` → `SendKindle()` (arguments, config) →
  `send_mail()` (build message, ask password, connect, send).
- `tests/test_sendkindle.py`: end-to-end tests through `main()` against
  `FakeSMTP`, a local server with real TLS. Prefer this to mocking `smtplib`.
- `pyproject.toml`: packaging. The version is `_version` in `sendKindle.py`.
  PyPI shows `README.md` too: use absolute URLs for images and files.

## Rules

- Standard library only at runtime.
- Supports Python 3.11+, the oldest version still maintained upstream. CI tests
  every version up to the latest stable and lints on the latest. When changing
  them, update `pyproject.toml`, the CI matrix and `README.md`.
- Exit codes are a public interface, documented in `README.md`. Exit through
  `die(code, message)`, without a traceback.
- Versions follow https://semver.org/ (`X.Y.Z`, tag `vX.Y.Z`). The public
  interface is the command line, the config file and the exit codes: breaking
  it is major, a compatible feature is minor, a compatible fix is patch.
- Keep existing config files working. `%` and the escaped `%%` are both
  accepted in values.
- When an option, config key, exit code or limit changes, update `README.md`
  (and `CONFIG_TEMPLATE` for config keys).

## Security invariants

- Always pass `ssl.create_default_context()` to `smtplib`: without a context
  it does **not** verify certificates. Don't add an option to disable
  verification, `SSL_CERT_FILE` covers private CAs.
- Never print the password. `configparser.ParsingError` quotes the faulty
  line, so don't print that exception.
- The config file is created `0600`, and tightened if it holds a password.
- Filenames are untrusted: control characters are replaced before they reach a
  header.
- PyPI releases go through `.github/workflows/release.yml` (Trusted Publishing).
  Don't add an API token, and don't rename that file or its `pypi` environment.
- GitHub Actions are pinned by commit SHA; Dependabot updates them.
