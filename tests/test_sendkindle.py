'''End-to-end tests against a real (local) SMTP server over TLS.'''
import base64
import email
import email.policy
import os
import re
import socket
import ssl
import stat
import subprocess
import sys
import threading

import pytest

import sendKindle

posix_only = pytest.mark.skipif(os.name != 'posix',
                                reason='POSIX permissions only')


class FakeSMTP(threading.Thread):
    '''Minimal single-connection SMTP server, with SMTPS or STARTTLS.'''

    def __init__(self, cert, starttls=False, quit_reply='221 bye'):
        super().__init__(daemon=True)
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(cert)
        self.starttls = starttls
        self.quit_reply = quit_reply
        self.credentials = None
        self.recipients = []
        self.message = None
        self.sock = socket.create_server(('127.0.0.1', 0))
        self.sock.settimeout(10)
        self.port = self.sock.getsockname()[1]

    def run(self):
        try:
            conn, _ = self.sock.accept()
            conn.settimeout(10)
            if not self.starttls:
                conn = self.context.wrap_socket(conn, server_side=True)
            self.serve(conn)
        except OSError:
            pass  # client hung up, e.g. because it rejected our certificate
        finally:
            self.sock.close()

    def serve(self, conn):
        secure = not self.starttls
        stream = conn.makefile('rwb')

        def reply(line):
            stream.write(line.encode() + b'\r\n')
            stream.flush()

        reply('220 ready')
        for line in iter(lambda: stream.readline(), b''):  # may change
            command = line.strip().decode()
            verb = command.upper()
            if verb.startswith('EHLO'):
                reply('250-localhost')
                reply('250 AUTH PLAIN' if secure else '250 STARTTLS')
            elif verb == 'STARTTLS':
                reply('220 go')
                conn = self.context.wrap_socket(conn, server_side=True)
                stream = conn.makefile('rwb')
                secure = True
            elif verb.startswith('AUTH PLAIN'):
                raw = base64.b64decode(command.split()[2]).decode()
                self.credentials = tuple(raw.split('\0')[1:])
                reply('235 ok')
            elif verb.startswith('RCPT'):
                self.recipients.append(command.split('<')[1].split('>')[0])
                reply('250 ok')
            elif verb == 'DATA':
                reply('354 go')
                data = b''.join(iter(stream.readline, b'.\r\n'))
                self.message = email.message_from_bytes(
                    data, policy=email.policy.default)
                reply('250 ok')
            elif verb == 'QUIT':
                reply(self.quit_reply)
                return
            else:
                reply('250 ok')


@pytest.fixture(scope='session')
def cert(tmp_path_factory):
    path = tmp_path_factory.mktemp('tls') / 'cert.pem'
    key = path.with_name('key.pem')
    subprocess.run(
        ['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
         '-days', '2', '-subj', '/CN=localhost',
         '-addext', 'subjectAltName=DNS:localhost,IP:127.0.0.1',
         '-addext', 'keyUsage=critical,digitalSignature,keyCertSign',
         '-keyout', str(key), '-out', str(path)],
        check=True, capture_output=True)
    path.write_text(path.read_text() + key.read_text())
    return str(path)


@pytest.fixture
def trusted(cert, monkeypatch):
    monkeypatch.setenv('SSL_CERT_FILE', cert)


@pytest.fixture
def server(cert):
    def start(**kwargs):
        srv = FakeSMTP(cert, **kwargs)
        srv.start()
        return srv
    return start


@pytest.fixture
def conffile(tmp_path, monkeypatch):
    path = tmp_path / 'conf' / 'sendKindle.cfg'
    monkeypatch.setattr(sendKindle.SendKindle, 'conffile', str(path))
    return path


@pytest.fixture
def book(tmp_path):
    path = tmp_path / 'book.epub'
    path.write_bytes(bytes(range(256)) * 50)
    return path


def configure(conffile, port=1, host='127.0.0.1', password='pw', **extra):
    values = dict(smtp_server=host, smtp_port=port, smtp_login='me',
                  user_email='me@example.com',
                  kindle_email='me@kindle.example', **extra)
    if password is not None:
        values['smtp_password'] = password
    conffile.parent.mkdir(exist_ok=True)
    conffile.write_text('[Default]\n' + ''.join(
        '%s = %s\n' % item for item in values.items()))
    conffile.chmod(0o600)


def run(monkeypatch, *args):
    '''Run the CLI, return its exit code'''
    monkeypatch.setattr(sys, 'argv', ['sendKindle', *map(str, args)])
    try:
        sendKindle.main()
    except SystemExit as exc:
        return exc.code
    return 0


# --- sending ---------------------------------------------------------------

@pytest.mark.parametrize('starttls', [False, True])
def test_send(conffile, server, trusted, monkeypatch, tmp_path, book,
              starttls):
    srv = server(starttls=starttls)
    if starttls:
        monkeypatch.setattr(sendKindle.SendKindle, 'starttls_port', srv.port,
                            raising=False)
    configure(conffile, srv.port)
    accented = tmp_path / 'été — livre.pdf'
    accented.write_bytes(b'.\r\n.dots\n')

    assert run(monkeypatch, book, accented) == 0
    srv.join(10)
    assert srv.credentials == ('me', 'pw')
    assert srv.recipients == ['me@kindle.example']
    assert srv.message['Subject'] == 'Sent to Kindle'
    assert srv.message['Date'] and srv.message['Message-ID']
    sent = {part.get_filename(): part.get_content()
            for part in srv.message.iter_attachments()}
    assert sent == {'book.epub': book.read_bytes(),
                    accented.name: accented.read_bytes()}


@pytest.mark.parametrize('name, data, sent', [
    ('三体.txt', '第一章'.encode(), b'\xef\xbb\xbf' + '第一章'.encode()),
    ('a.TXT', 'été'.encode(), b'\xef\xbb\xbf' + 'été'.encode()),
    # nothing to add, or not UTF-8 text
    ('bom.txt', '第一章'.encode('utf-8-sig'), '第一章'.encode('utf-8-sig')),
    ('ascii.txt', b'plain', b'plain'),
    ('gbk.txt', '第一章'.encode('gbk'), '第一章'.encode('gbk')),
    ('utf16.txt', '第一章'.encode('utf-16'), '第一章'.encode('utf-16')),
    ('book.html', '第一章'.encode(), '第一章'.encode()),
])
def test_utf8_text_is_marked(conffile, server, trusted, monkeypatch, tmp_path,
                             name, data, sent):
    srv = server()
    configure(conffile, srv.port)
    path = tmp_path / name
    path.write_bytes(data)
    assert run(monkeypatch, path) == 0
    srv.join(10)
    part, = srv.message.iter_attachments()
    assert part.get_filename() == name
    assert part.get_content() == sent
    assert path.read_bytes() == data


@pytest.mark.parametrize('args, extra', [(['-c'], {}),
                                         ([], {'convert': 'True'})])
def test_convert(conffile, server, trusted, monkeypatch, book, args, extra):
    srv = server()
    configure(conffile, srv.port, **extra)
    assert run(monkeypatch, *args, book) == 0
    srv.join(10)
    assert srv.message['Subject'] == 'Convert'


def test_odd_quit_reply_is_not_a_failure(conffile, server, trusted,
                                         monkeypatch, book):
    srv = server(quit_reply='500 what?')
    configure(conffile, srv.port)
    assert run(monkeypatch, book) == 0


@posix_only
def test_control_characters_in_filename(conffile, server, trusted,
                                        monkeypatch, tmp_path):
    srv = server()
    configure(conffile, srv.port)
    evil = tmp_path / 'a\r\nBcc: evil@example.com'
    evil.write_bytes(b'x')
    assert run(monkeypatch, evil) == 0
    srv.join(10)
    part, = srv.message.iter_attachments()
    assert part['Bcc'] is None
    assert part.get_filename() == 'a__Bcc: evil@example.com'


# --- TLS -------------------------------------------------------------------

@pytest.mark.parametrize('starttls', [False, True])
def test_untrusted_certificate_rejected(conffile, server, monkeypatch, capsys,
                                        book, starttls):
    srv = server(starttls=starttls)
    if starttls:
        monkeypatch.setattr(sendKindle.SendKindle, 'starttls_port', srv.port,
                            raising=False)
    configure(conffile, srv.port)
    assert run(monkeypatch, book) == 7
    srv.join(10)
    assert srv.credentials is None
    assert 'certificate' in capsys.readouterr().err


def test_hostname_mismatch_rejected(conffile, server, trusted, monkeypatch,
                                    book):
    srv = server()
    # same server, but under a name its certificate doesn't cover
    connect = socket.create_connection
    monkeypatch.setattr(socket, 'create_connection', lambda addr, *a, **kw:
                        connect(('127.0.0.1', addr[1]), *a, **kw))
    configure(conffile, srv.port, host='other.example')
    assert run(monkeypatch, book) == 7
    srv.join(10)
    assert srv.credentials is None


# --- errors ----------------------------------------------------------------

def test_connection_refused(conffile, monkeypatch, capsys, book):
    configure(conffile, port=1)
    assert run(monkeypatch, book) == 7
    assert 'Traceback' not in capsys.readouterr().err


def test_unreadable_file_fails_before_password_prompt(conffile, monkeypatch,
                                                      tmp_path):
    configure(conffile, password=None)
    monkeypatch.setattr('getpass.getpass',
                        lambda *_: pytest.fail('asked for a password'))
    assert run(monkeypatch, tmp_path / 'missing.pdf') == 6


def test_non_ascii_password(conffile, server, trusted, monkeypatch, capsys,
                            book):
    configure(conffile, server().port, password=None)
    assert run(monkeypatch, '--password', 'pässword', book) == 7
    err = capsys.readouterr().err
    assert 'ASCII' in err and 'pässword' not in err


def test_invalid_server_name(conffile, monkeypatch, capsys, book):
    configure(conffile, host='a..b')
    assert run(monkeypatch, book) == 7
    err = capsys.readouterr().err
    assert "Invalid smtp_server 'a..b'" in err and 'password' not in err


def test_no_way_to_ask_for_password(conffile, monkeypatch, capsys, book):
    def no_terminal(prompt):
        raise EOFError
    monkeypatch.setattr('getpass.getpass', no_terminal)
    configure(conffile, password=None)
    assert run(monkeypatch, book) == 3
    assert 'smtp_password' in capsys.readouterr().err


def test_version_is_semantic(monkeypatch, capsys):
    assert run(monkeypatch, '--version') == 0
    number = r'(0|[1-9][0-9]*)'
    assert re.fullmatch(rf'{number}\.{number}\.{number}',
                        capsys.readouterr().out.strip())


def test_no_files(conffile, monkeypatch):
    assert run(monkeypatch) == 2


def test_kindle_limits_only_warn(conffile, server, trusted, monkeypatch,
                                 capsys, tmp_path):
    srv = server()
    configure(conffile, srv.port)
    old = tmp_path / 'old.MOBI'
    old.write_bytes(b'x' * 11)
    monkeypatch.setattr(sendKindle, 'MAX_TOTAL_SIZE', 10, raising=False)
    monkeypatch.setattr(sendKindle, 'MAX_ATTACHMENTS', 0, raising=False)
    assert run(monkeypatch, old) == 0
    err = capsys.readouterr().err
    assert err.count('Warning:') == 3


# --- config ----------------------------------------------------------------

@posix_only
def test_new_config_is_private(conffile, monkeypatch, book):
    umask = os.umask(0o022)
    try:
        assert run(monkeypatch, book) == 5
    finally:
        os.umask(umask)
    assert stat.S_IMODE(conffile.stat().st_mode) == 0o600
    assert stat.S_IMODE(conffile.parent.stat().st_mode) == 0o700


@posix_only
@pytest.mark.parametrize('password, mode', [('pw', 0o600), (None, 0o644)])
def test_exposed_password_is_locked_down(conffile, monkeypatch, tmp_path,
                                         password, mode):
    configure(conffile, password=password)
    conffile.chmod(0o644)
    run(monkeypatch, tmp_path / 'missing')
    assert stat.S_IMODE(conffile.stat().st_mode) == mode


@pytest.mark.parametrize('written, used', [
    ('50%off', '50%off'),
    ('50%%off', '50%off'),  # escaping used to be mandatory, keep it working
])
def test_percent_in_password(conffile, server, trusted, monkeypatch, book,
                             written, used):
    srv = server()
    configure(conffile, srv.port, password=written)
    assert run(monkeypatch, book) == 0
    srv.join(10)
    assert srv.credentials == ('me', used)


def test_broken_config_does_not_leak_password(conffile, monkeypatch, capsys,
                                              book):
    configure(conffile)
    conffile.write_text(conffile.read_text() + 'smtp_password s3cret\n')
    assert run(monkeypatch, book) == 3
    err = capsys.readouterr().err
    assert 's3cret' not in err and '[8]' in err


def test_option_before_section_does_not_leak_password(conffile, monkeypatch,
                                                      capsys, book):
    configure(conffile)
    conffile.write_text('smtp_password = s3cret\n' + conffile.read_text())
    assert run(monkeypatch, book) == 3
    err = capsys.readouterr().err
    assert 's3cret' not in err and 'line 1' in err


def test_invalid_address(conffile, monkeypatch, book):
    configure(conffile)
    conffile.write_text(conffile.read_text().replace(
        'me@example.com', 'me@example.com\n  Bcc: x@example.com'))
    assert run(monkeypatch, book) == 3
