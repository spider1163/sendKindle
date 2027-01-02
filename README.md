<p align="center">
  <img src="https://raw.githubusercontent.com/spider1163/sendKindle/master/docs/banner.svg" alt="sendKindle: your books, emailed to your Kindle" width="100%">
</p>

<p align="center">
  <a href="https://github.com/spider1163/sendKindle/actions/workflows/python-package.yml"><img src="https://github.com/spider1163/sendKindle/actions/workflows/python-package.yml/badge.svg?branch=master" alt="Build status"></a>
  <a href="https://github.com/spider1163/sendKindle/blob/master/pyproject.toml"><img src="https://img.shields.io/badge/python-3.11%2B-3776ab?logo=python&logoColor=white" alt="Python 3.11 or newer"></a>
  <a href="https://github.com/spider1163/sendKindle/blob/master/requirements-dev.txt"><img src="https://img.shields.io/badge/runtime_dependencies-none-2e7d5b" alt="No runtime dependencies"></a>
  <a href="https://github.com/spider1163/sendKindle/blob/master/LICENSE"><img src="https://img.shields.io/badge/license-AGPL--3.0--or--later-b5651d" alt="License: AGPL-3.0-or-later"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="#security">Security</a> ·
  <a href="#troubleshooting">Troubleshooting</a> ·
  <a href="#development">Development</a>
</p>

sendKindle is a command-line tool that emails files to your Kindle, through
your own email account.

```console
$ sendKindle book.epub
Password for jane@example.com:
Sent email to jane_123@kindle.com
```

- **Small.** One Python script, standard library only.
- **Encrypted.** The server's certificate is checked before your password is
  sent.
- **Several files at once.** They go out in a single email.
- **Made for scripts too.** Each kind of failure has its own
  [exit code](#exit-codes).

This is a fork of [kparal/sendKindle](https://github.com/kparal/sendKindle),
which its author stopped maintaining in 2021. It adds certificate verification,
a private config file, clearer errors and tests.

## Quick start

You need Python 3.11 or newer, and an email account that accepts a password
over SMTP (see [Email providers](#email-providers)).

**1. Install it** with [pipx](https://pipx.pypa.io/) or
[uv](https://docs.astral.sh/uv/):

```bash
pipx install sendKindle
```

```bash
uv tool install sendKindle
```

**2. Create the config file.** The first run writes it and sends nothing:

```bash
sendKindle book.epub
```

**3. Fill it in.** Open `~/.config/sendKindle/sendKindle.cfg` and enter your
details, see [Configuration](#configuration).

**4. Approve your address at Amazon.** Kindle only accepts documents from
senders you have approved:

1. Open *Manage Your Content and Devices* in your Amazon account.
2. Under *Preferences*, scroll down to *Personal Document Settings*.
3. Add your own address to the *Approved Personal Document Email List*. Your
   Kindle's address is in the same settings.

**5. Send your book:**

```bash
sendKindle book.epub
```

<details>
<summary><b>Run without installing, upgrade, uninstall</b></summary>

Run the script from a copy of this repository:

```bash
python3 sendKindle.py book.epub
```

| | pipx | uv |
| --- | --- | --- |
| Upgrade | `pipx upgrade sendkindle` | `uv tool upgrade sendkindle` |
| Uninstall | `pipx uninstall sendkindle` | `uv tool uninstall sendkindle` |

Uninstalling leaves the config file in place. If it holds your password, delete
`~/.config/sendKindle` as well.

</details>

## Usage

```text
sendKindle [-h] [--version] [--password PASSWORD] [-c] FILE [FILE ...]
```

| Option | Effect |
| --- | --- |
| `-c`, `--convert` | Ask Kindle service to convert the documents to Kindle format (mainly for PDFs), by setting the email subject to "Convert" |
| `--password PASSWORD` | Use this password instead of the one in the config file |
| `--version` | Print the version |
| `-h`, `--help` | Print the help |

> [!CAUTION]
> Avoid `--password` on shared computers. Other users can see it in the process
> list, and your shell may save it in its history.

Send several files in one email:

```bash
sendKindle first.epub second.pdf
```

Ask for a PDF to be converted:

```bash
sendKindle --convert paper.pdf
```

### Files Amazon accepts

| | |
| --- | --- |
| Formats listed by Amazon | EPUB, PDF, TXT, RTF, HTML, JPEG, PNG, GIF, BMP |
| No longer accepted | MOBI, AZW |
| Files per email | 25 |
| Total size per email | 50 MB |

These limits are Amazon's and may change; its [help
page](https://www.amazon.com/gp/help/customer/display.html?nodeId=G5WYD9SAF7PGXRNA)
has the current list. Other formats, such as Word documents, may work too.
sendKindle prints a warning for MOBI and AZW files, and
above 25 files or 50 MB, but still sends the email.

Your email provider has its own limit, which is often lower. Attachments also
grow by about a third when they are encoded for email.

## Configuration

The config file is `~/.config/sendKindle/sendKindle.cfg`:

```ini
[Default]
smtp_server = smtp.gmail.com
smtp_port = 465
smtp_login = username
user_email = username@gmail.com
kindle_email = username@kindle.com
# optional
smtp_password = password
convert = False
```

| Key | Required | Meaning |
| --- | :---: | --- |
| `smtp_server` | yes | Your email provider's SMTP server |
| `smtp_port` | yes | 587 uses STARTTLS, any other port uses implicit TLS (usually 465) |
| `smtp_login` | yes | Your login on this server |
| `user_email` | yes | Your address, which has to be an approved sender in your Amazon account |
| `kindle_email` | yes | The address of your Kindle |
| `smtp_password` | no | You'll be asked for it each time if it's missing |
| `convert` | no | `True` has the same effect as `--convert` |

### Email providers

Most providers refuse your usual password here. Create an *app password* in
your account's security settings and use that.

| Provider | `smtp_server` | `smtp_port` | `smtp_login` | Help |
| --- | --- | :---: | --- | --- |
| Gmail | `smtp.gmail.com` | 465 | your address | [App passwords](https://support.google.com/accounts/answer/185833) |
| iCloud Mail | `smtp.mail.me.com` | 587 | your address | [Server settings](https://support.apple.com/en-us/102525) |
| Yahoo Mail | `smtp.mail.yahoo.com` | 465 | your address | [Server settings](https://help.yahoo.com/kb/SLN4724.html) |
| Fastmail | `smtp.fastmail.com` | 465 | your address | [Server settings](https://www.fastmail.help/hc/en-us/articles/1500000278342) |

> [!NOTE]
> Personal Outlook.com and Hotmail accounts are unlikely to work: Microsoft [is
> replacing password
> sign-in](https://support.microsoft.com/en-us/office/f4202ebf-89c6-4a8a-bec3-3d60cf7deaef)
> with OAuth, which sendKindle doesn't support.

## Security

```mermaid
sequenceDiagram
    participant S as sendKindle
    participant M as Your SMTP server
    participant K as Amazon
    S->>M: Connect and start TLS
    M-->>S: Certificate
    Note over S: Invalid certificate? Stop here.
    S->>M: Login and password
    S->>M: Email with your files
    M->>K: Delivery to your Kindle's address
```

- **Connection.** Your password and files are only sent over an encrypted
  connection, once the server's certificate has been verified. There is no
  option to turn this off. On port 587, the first exchange with the server is in
  clear text, as STARTTLS requires, and contains neither.
- **Password.** `smtp_password` is stored in plain text. Prefer an app password,
  which you can revoke, or leave the key out and type the password each time.
- **Config file.** It is created readable only by you. If it contains a password
  and other users can access it, sendKindle restricts its permissions. This
  applies to Linux, macOS and other POSIX systems, not to Windows.
- **Your files.** Your email provider and Amazon both receive them, as with any
  email attachment.

## Troubleshooting

<details>
<summary><b>The email is sent, but nothing arrives on the Kindle</b></summary>

Check that `user_email` is in Amazon's approved list and that `kindle_email` is
correct. Then check the [format and size](#files-amazon-accepts) of the files,
and that the Kindle is connected to the internet.

</details>

<details>
<summary><b>A text file shows garbled characters, e.g. in Chinese</b></summary>

Save the file as UTF-8. A `.txt` file doesn't say which encoding it uses, so
sendKindle adds the standard UTF-8 mark (BOM) to the copy it sends; your own
file is not changed. Text in other encodings, such as GBK, is sent as is.

</details>

<details>
<summary><b><code>SMTPAuthenticationError</code></b></summary>

Check `smtp_login` and the password. Your provider may require an app password,
see [Email providers](#email-providers).

</details>

<details>
<summary><b>The connection fails or times out</b></summary>

Check that the port matches the encryption used by your server: 587 for
STARTTLS, usually 465 for implicit TLS.

</details>

<details>
<summary><b>The certificate could not be verified</b></summary>

If your server uses a private certificate authority or a self-signed
certificate, set the `SSL_CERT_FILE` environment variable to the certificate:

```bash
SSL_CERT_FILE=~/my-ca.pem sendKindle book.epub
```

</details>

<details>
<summary><b>"No password provided" in a cron job</b></summary>

Without a terminal, sendKindle can't ask for the password. Set `smtp_password`
in the config file.

</details>

## Exit codes

| Code | Meaning |
| :---: | --- |
| 0 | Email sent |
| 2 | Invalid command line |
| 3 | Config file unreadable or invalid, or no password |
| 4 | Config file could not be created |
| 5 | Config file created, please edit it |
| 6 | A file to be sent could not be read |
| 7 | Communication with the SMTP server failed |
| 10 | Interrupted |

Errors and warnings go to the standard error output. Code 0 means that your
SMTP server accepted the email, not that Amazon delivered it.

## Development

```bash
git clone https://github.com/spider1163/sendKindle
cd sendKindle
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
flake8 . && pytest
```

The tests need the `openssl` command. They use a local SMTP server and never
send a real email. CI runs them on Python 3.11 to 3.15.

Versions follow [Semantic Versioning](https://semver.org/). The public interface
is the command line, the config file and the exit codes:

| Change | Example | Next version |
| --- | --- | :---: |
| Incompatible change | An option is removed | 5.0.0 |
| Compatible new feature | A new option | 4.1.0 |
| Compatible bug fix | A crash is fixed | 4.0.1 |

The first release on PyPI is numbered 4, which is the same as 4.0.0.

To release, update `_version` in `sendKindle.py`, then publish a GitHub release
whose tag is `v` followed by that version, such as `v4.0.1`. A workflow uploads
it to [PyPI](https://pypi.org/project/sendKindle/).

Bug reports and pull requests are welcome in this repository. Please don't send
them to the original project, which is no longer maintained.

## License and credits

Free software, licensed under the [GNU AGPL 3.0 or later](https://github.com/spider1163/sendKindle/blob/master/LICENSE).

Written by Kamil Páral, and originally based on
[pykindle](http://rakesh.fedorapeople.org/misc/pykindle.py) (public domain).

sendKindle is not affiliated with Amazon. Kindle is a trademark of Amazon.com,
Inc. or its affiliates.
