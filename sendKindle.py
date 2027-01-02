#!/usr/bin/env python3
'''
CLI tool for sending files via email to your Kindle device.
You need to have a working SMTP account.

This script is originally based on:
http://rakesh.fedorapeople.org/misc/pykindle.py (Public Domain)

Author: Kamil Páral <https://github.com/kparal/sendKindle>
License: GNU AGPLv3+, see LICENSE file
'''
import argparse
import codecs
import configparser
import enum
import getpass
import os
import smtplib
import ssl
import stat
import sys
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import formatdate, make_msgid

_version = '4.0.1'  # https://semver.org/

# --- Configuration ---------------------------------------------------------

CONFIG_FILE = os.path.expanduser('~/.config/sendKindle/sendKindle.cfg')
CONFIG_SECTION = 'Default'
CONFIG_TEMPLATE = f'''[{CONFIG_SECTION}]
smtp_server = smtp.gmail.com
smtp_port = 465
smtp_login = username
user_email = username@gmail.com
kindle_email = username@kindle.com
# optional, you'll be asked interactively if not provided
#smtp_password = password
#convert = False
'''
PRIVATE_DIR_MODE = 0o700
PRIVATE_FILE_MODE = 0o600

STARTTLS_PORT = 587  # any other port uses implicit TLS
NETWORK_TIMEOUT = 60  # seconds, for each network operation

SUBJECT = 'Sent to Kindle'
SUBJECT_CONVERT = 'Convert'  # asks Kindle service to convert the documents
BODY = 'This email has been automatically sent by SendKindle tool.'
# don't disclose the local hostname, which is used by default
MESSAGE_ID_DOMAIN = 'sendkindle.invalid'

# Limits of the Send to Kindle email service. They are Amazon's to change, so
# exceeding them only prints a warning.
MEGABYTE = 10**6
MAX_ATTACHMENTS = 25
MAX_TOTAL_SIZE = 50 * MEGABYTE
UNSUPPORTED_EXTENSIONS = ('.mobi', '.azw')


class ExitCode(enum.IntEnum):
    '''Public interface, documented in README.md'''
    CONFIG_INVALID = 3
    CONFIG_NOT_CREATED = 4
    CONFIG_CREATED = 5
    FILE_UNREADABLE = 6
    SMTP_FAILED = 7
    INTERRUPTED = 10


# --- Helpers ---------------------------------------------------------------

def warn(message):
    print(f'Warning: {message}', file=sys.stderr)


def leave(code, message):
    '''Print the message as is and exit'''
    print(message, file=sys.stderr)
    sys.exit(code)


def die(code, message):
    leave(code, f'Error: {message}')


def printable(name):
    '''Replace control characters (e.g. newlines), which are not allowed in
    email headers'''
    return ''.join(c if c.isprintable() else '_' for c in name)


def mark_utf8(data):
    '''Add a byte order mark to UTF-8 text. Plain text files don't declare
    their encoding, and Kindle service may guess it wrong.'''
    if data.isascii() or data.startswith(codecs.BOM_UTF8):
        return data
    try:
        data.decode('utf-8')
    except UnicodeDecodeError:  # another encoding, leave it alone
        return data
    return codecs.BOM_UTF8 + data


# --- Application -----------------------------------------------------------

class SendKindle:
    # can be overridden by subclasses
    conffile = CONFIG_FILE
    sample_conf = CONFIG_TEMPLATE
    starttls_port = STARTTLS_PORT
    timeout = NETWORK_TIMEOUT

    def __init__(self):
        self.parse_args()
        self.read_config()

    def parse_args(self):
        parser = argparse.ArgumentParser(
            description='SendKindle will send any number of files via email '
                        'to your Kindle device.')
        parser.add_argument('--version', action='version', version=_version)
        parser.add_argument(
            '--password',
            help='Use provided password instead of smtp_password value from '
                 'your config file. If you provide neither of these, you\'ll '
                 'be asked interactively. Avoid this option on shared '
                 'computers: other users can see it in the process list, and '
                 'your shell may save it in its history.')
        parser.add_argument(
            '-c', '--convert', action='store_true',
            help='Ask Kindle service to convert the documents to Kindle '
                 'format (mainly for PDFs)')
        parser.add_argument('files', nargs='+', metavar='FILE',
                            help='a file to be sent as an email attachment')
        args = parser.parse_args()

        self.convert = args.convert
        self.smtp_password = args.password
        self.files = args.files

    # config file

    def read_config(self):
        '''Load the config file. If there is none, create it and exit.'''

        self.create_config()
        try:
            self.load_config()
        # don't print parsing exceptions, they quote lines (and passwords)
        except configparser.MissingSectionHeaderError as exc:
            die(ExitCode.CONFIG_INVALID,
                f'Your config file has to start with [{CONFIG_SECTION}], but '
                f'line {exc.lineno} comes before it: {self.conffile}')
        except configparser.ParsingError as exc:
            lines = [lineno for lineno, _ in exc.errors]
            die(ExitCode.CONFIG_INVALID,
                f'Your config file contains invalid lines {lines}: '
                f'{self.conffile}')
        except UnicodeDecodeError:
            die(ExitCode.CONFIG_INVALID,
                f'Your config file is not encoded in UTF-8: {self.conffile}')
        except (OSError, configparser.Error, ValueError) as exc:
            die(ExitCode.CONFIG_INVALID,
                'Your config file could not be read or contains invalid '
                f'values: {self.conffile}\n{exc}')

    def create_config(self):
        '''Create a config file from the template and exit. Do nothing if it
        already exists.'''

        if os.path.exists(self.conffile):
            return
        try:
            os.makedirs(os.path.dirname(self.conffile), mode=PRIVATE_DIR_MODE,
                        exist_ok=True)
            # the file is going to contain a password, keep it private
            fd = os.open(self.conffile, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                         PRIVATE_FILE_MODE)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(self.sample_conf)
        except OSError as exc:
            die(ExitCode.CONFIG_NOT_CREATED,
                f'Could not create a new config file: {exc}')
        leave(ExitCode.CONFIG_CREATED,
              f'A new config file created in: {self.conffile}\n'
              'Please edit it, provide correct values and run the program '
              'again.')

    def load_config(self):
        '''Read values from the config file. Command line options take
        precedence.'''

        config = configparser.ConfigParser()
        with open(self.conffile, encoding='utf-8') as f:
            config.read_file(f)

        def get(option, **kwargs):
            try:
                return config.get(CONFIG_SECTION, option, **kwargs)
            except configparser.InterpolationError:
                # a literal '%', common in passwords
                return config.get(CONFIG_SECTION, option, raw=True, **kwargs)

        self.smtp_server = get('smtp_server')
        self.smtp_port = config.getint(CONFIG_SECTION, 'smtp_port')
        self.smtp_login = get('smtp_login')
        self.user_email = get('user_email')
        self.kindle_email = get('kindle_email')
        password = get('smtp_password', fallback=None)
        self.smtp_password = self.smtp_password or password
        self.convert = self.convert or config.getboolean(
            CONFIG_SECTION, 'convert', fallback=False)

        if password:
            self.protect_config()

    def protect_config(self):
        '''Make sure other users can't read the password in the config
        file'''

        if os.name != 'posix':
            return
        mode = stat.S_IMODE(os.stat(self.conffile).st_mode)
        if not mode & (stat.S_IRWXG | stat.S_IRWXO):
            return
        try:
            os.chmod(self.conffile, mode & stat.S_IRWXU)
        except OSError as exc:
            warn('Your config file contains a password and is accessible to '
                 f'other users, and this could not be fixed: {exc}')
        else:
            warn('Your config file contains a password and was accessible to '
                 'other users. Its permissions have been restricted: '
                 f'{self.conffile}')

    # email message

    def create_message(self):
        '''Create the email with all attachments'''

        msg = EmailMessage(policy=SMTP)
        try:
            msg['From'] = self.user_email
            msg['To'] = self.kindle_email
        except ValueError as exc:
            die(ExitCode.CONFIG_INVALID,
                'Invalid email address in your config file: '
                f'{self.conffile}\n{exc}')
        msg['Subject'] = SUBJECT_CONVERT if self.convert else SUBJECT
        msg['Date'] = formatdate(localtime=True)
        msg['Message-ID'] = make_msgid(domain=MESSAGE_ID_DOMAIN)
        msg.set_content(BODY)

        total_size = sum(self.attach(msg, path) for path in self.files)
        self.check_limits(total_size)
        return msg

    def attach(self, msg, file_path):
        '''Attach a file to the message and return its size'''

        try:
            with open(file_path, 'rb') as f:
                data = f.read()
        except OSError as exc:
            die(ExitCode.FILE_UNREADABLE,
                f'The requested file could not be read: {exc}')

        name = os.path.basename(file_path)
        if name.lower().endswith(UNSUPPORTED_EXTENSIONS):
            warn(f'Kindle service no longer accepts this format: {name!r}')
        if name.lower().endswith('.txt'):
            data = mark_utf8(data)
        msg.add_attachment(data, maintype='application',
                           subtype='octet-stream', filename=printable(name))
        return len(data)

    def check_limits(self, total_size):
        '''Warn if Kindle service is likely to reject the email'''

        if len(self.files) > MAX_ATTACHMENTS:
            warn(f'Kindle service accepts at most {MAX_ATTACHMENTS} files per '
                 f'email, you are sending {len(self.files)}.')
        if total_size > MAX_TOTAL_SIZE:
            warn('Kindle service accepts at most '
                 f'{MAX_TOTAL_SIZE // MEGABYTE} MB per email, you are sending '
                 f'{total_size / MEGABYTE:.1f} MB.')

    # delivery

    def send_mail(self):
        '''Send email with attachments'''

        # read the files first, so that problems are reported immediately
        msg = self.create_message()
        if not self.smtp_password:
            self.smtp_password = self.ask_password()

        try:
            refused = self.deliver(msg)
        except ssl.SSLCertVerificationError as exc:
            die(ExitCode.SMTP_FAILED,
                f'The certificate of {self.smtp_server} could not be '
                'verified, your password has not been sent: '
                f'{exc.verify_message}\n'
                'If this server uses a private certificate authority, set '
                'the SSL_CERT_FILE environment variable to its certificate.')
        except UnicodeEncodeError:
            die(ExitCode.SMTP_FAILED,
                'Your SMTP login and password may only contain ASCII '
                'characters.')
        except OSError as exc:  # includes smtplib.SMTPException
            die(ExitCode.SMTP_FAILED,
                'Communication with your SMTP server failed: '
                f'{type(exc).__name__}: {exc}\n'
                'Maybe wrong connection details? Check your config file: '
                f'{self.conffile}')
        if refused:
            die(ExitCode.SMTP_FAILED,
                f'Some recipients were refused: {", ".join(refused)}')

        print(f'Sent email to {self.kindle_email}')

    def ask_password(self):
        try:
            return getpass.getpass(f'Password for {self.user_email}: ')
        except EOFError:  # no terminal, e.g. in a cron job
            die(ExitCode.CONFIG_INVALID,
                'No password provided. To run without a terminal, set '
                f'smtp_password in your config file: {self.conffile}')

    def deliver(self, msg):
        '''Send the message and return the refused recipients'''

        try:
            server = self.connect()
        except UnicodeError:  # the name can't be converted for DNS
            die(ExitCode.SMTP_FAILED,
                f'Invalid smtp_server {self.smtp_server!r} in your config '
                f'file: {self.conffile}')
        try:
            server.login(self.smtp_login, self.smtp_password)
            refused = server.send_message(msg)
            try:
                server.quit()
            except OSError:
                pass  # the email has already been accepted
            return refused
        finally:
            server.close()

    def connect(self):
        '''Open an encrypted connection to the SMTP server'''

        # smtplib doesn't verify certificates unless it's given a context
        context = ssl.create_default_context()
        if self.smtp_port != self.starttls_port:
            return smtplib.SMTP_SSL(self.smtp_server, self.smtp_port,
                                    timeout=self.timeout, context=context)
        server = smtplib.SMTP(self.smtp_server, self.smtp_port,
                              timeout=self.timeout)
        try:
            server.starttls(context=context)
        except BaseException:
            server.close()
            raise
        return server


def main():
    '''Run the main program'''
    try:
        SendKindle().send_mail()
    except KeyboardInterrupt:
        leave(ExitCode.INTERRUPTED, 'Program interrupted, exiting...')


if __name__ == '__main__':
    main()
