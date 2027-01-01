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
import configparser
import getpass
import os
import smtplib
import ssl
import stat
import sys
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import formatdate, make_msgid

_version = '4'

# Limits of the Send to Kindle email service. They are Amazon's to change, so
# exceeding them only prints a warning.
MAX_ATTACHMENTS = 25
MAX_TOTAL_SIZE = 50 * 1000 * 1000
UNSUPPORTED_EXTENSIONS = ('.mobi', '.azw')


def warn(message):
    print('Warning: %s' % message, file=sys.stderr)


def die(code, message):
    print('Error: %s' % message, file=sys.stderr)
    sys.exit(code)


class SendKindle:
    smtp_server = None
    smtp_port = 0
    smtp_login = None
    user_email = None
    kindle_email = None
    smtp_password = None
    convert = False
    files = ()

    # this port uses STARTTLS, any other one uses implicit TLS
    starttls_port = 587
    timeout = 60  # seconds, for each network operation

    conffile = os.path.expanduser('~/.config/sendKindle/sendKindle.cfg')
    sample_conf = '''[Default]
smtp_server = smtp.gmail.com
smtp_port = 465
smtp_login = username
user_email = username@gmail.com
kindle_email = username@kindle.com
# optional, you'll be asked interactively if not provided
#smtp_password = password
#convert = False
'''

    def __init__(self):
        self.parse_args()
        self.read_config()

    def create_config(self):
        '''Creates an empty config file from the template if no config file
        exists. Halts program execution in that case. Otherwise nothing
        happens.'''

        if os.path.exists(self.conffile):
            return
        try:
            os.makedirs(os.path.dirname(self.conffile), mode=0o700,
                        exist_ok=True)
            # the file is going to contain a password, keep it private
            fd = os.open(self.conffile, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                         0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(self.sample_conf)
        except OSError as exc:
            die(4, 'Could not create a new config file: %s' % exc)
        print('A new config file created in: %s\n'
              'Please edit it, provide correct values and run the program '
              'again.' % self.conffile, file=sys.stderr)
        sys.exit(5)

    def protect_config(self):
        '''Make sure other users can't read the password in the config
        file'''

        if os.name != 'posix':
            return
        mode = stat.S_IMODE(os.stat(self.conffile).st_mode)
        if not mode & 0o077:
            return
        try:
            os.chmod(self.conffile, mode & 0o700)
        except OSError as exc:
            warn('Your config file contains a password and is accessible to '
                 'other users, and this could not be fixed: %s' % exc)
        else:
            warn('Your config file contains a password and was accessible to '
                 'other users. Its permissions have been restricted: %s'
                 % self.conffile)

    def read_config(self):
        '''Parse the config file. Create a new one if needed.'''

        self.create_config()
        config = configparser.ConfigParser()

        def get(option, **kwargs):
            try:
                return config.get('Default', option, **kwargs)
            except configparser.InterpolationError:
                # a literal '%', common in passwords
                return config.get('Default', option, raw=True, **kwargs)

        try:
            with open(self.conffile, encoding='utf-8') as f:
                config.read_file(f)
            self.smtp_server = get('smtp_server')
            self.smtp_port = config.getint('Default', 'smtp_port')
            self.smtp_login = get('smtp_login')
            self.user_email = get('user_email')
            self.kindle_email = get('kindle_email')
            # prefer values from cmdline options
            password = get('smtp_password', fallback=None)
            self.smtp_password = self.smtp_password or password
            self.convert = self.convert or config.getboolean(
                'Default', 'convert', fallback=False)
            if password:
                self.protect_config()
        except configparser.ParsingError as exc:
            # don't print the exception, it quotes lines (and passwords)
            die(3, 'Your config file contains invalid lines %s: %s'
                % ([lineno for lineno, _ in exc.errors], self.conffile))
        except UnicodeDecodeError:
            die(3, 'Your config file is not encoded in UTF-8: %s'
                % self.conffile)
        except (OSError, configparser.Error, ValueError) as exc:
            die(3, 'Your config file could not be read or contains invalid '
                'values: %s\n%s' % (self.conffile, exc))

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

    def create_message(self):
        '''Create the email with all attachments'''

        msg = EmailMessage(policy=SMTP)
        try:
            msg['From'] = self.user_email
            msg['To'] = self.kindle_email
        except ValueError as exc:
            die(3, 'Invalid email address in your config file: %s\n%s'
                % (self.conffile, exc))
        msg['Subject'] = 'Convert' if self.convert else 'Sent to Kindle'
        msg['Date'] = formatdate(localtime=True)
        # don't disclose the local hostname, which is used by default
        msg['Message-ID'] = make_msgid(domain='sendkindle.invalid')
        msg.set_content(
            'This email has been automatically sent by SendKindle tool.')

        total_size = sum(self.attach(msg, path) for path in self.files)

        if len(self.files) > MAX_ATTACHMENTS:
            warn('Kindle service accepts at most %d files per email, you are '
                 'sending %d.' % (MAX_ATTACHMENTS, len(self.files)))
        if total_size > MAX_TOTAL_SIZE:
            warn('Kindle service accepts at most %d MB per email, you are '
                 'sending %.1f MB.' % (MAX_TOTAL_SIZE // 10**6,
                                       total_size / 10**6))
        return msg

    def attach(self, msg, file_path):
        '''Attach a file to the message and return its size'''

        try:
            with open(file_path, 'rb') as f:
                data = f.read()
        except OSError as exc:
            die(6, 'The requested file could not be read: %s' % exc)

        name = os.path.basename(file_path)
        if name.lower().endswith(UNSUPPORTED_EXTENSIONS):
            warn('Kindle service no longer accepts this format: %r' % name)
        # control characters (e.g. newlines) are not allowed in headers
        name = ''.join(c if c.isprintable() else '_' for c in name)
        msg.add_attachment(data, maintype='application',
                           subtype='octet-stream', filename=name)
        return len(data)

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

    def send_mail(self):
        '''Send email with attachments'''

        # read the files first, so that problems are reported immediately
        msg = self.create_message()
        if not self.smtp_password:
            self.smtp_password = getpass.getpass('Password for %s: '
                                                 % self.user_email)

        try:
            server = self.connect()
            try:
                server.login(self.smtp_login, self.smtp_password)
                refused = server.send_message(msg)
                try:
                    server.quit()
                except OSError:
                    pass  # the email has already been accepted
            finally:
                server.close()
        except ssl.SSLCertVerificationError as exc:
            die(7, 'The certificate of %s could not be verified, your '
                'password has not been sent: %s\n'
                'If this server uses a private certificate authority, set '
                'the SSL_CERT_FILE environment variable to its certificate.'
                % (self.smtp_server, exc.verify_message))
        except UnicodeEncodeError:
            die(7, 'Your SMTP login and password may only contain ASCII '
                'characters.')
        except OSError as exc:  # includes smtplib.SMTPException
            die(7, 'Communication with your SMTP server failed: %s: %s\n'
                'Maybe wrong connection details? Check your config file: %s'
                % (type(exc).__name__, exc, self.conffile))
        if refused:
            die(7, 'Some recipients were refused: %s' % ', '.join(refused))

        print('Sent email to %s' % self.kindle_email)


def main():
    '''Run the main program'''
    try:
        kindle = SendKindle()
        kindle.send_mail()
    except KeyboardInterrupt:
        print('Program interrupted, exiting...', file=sys.stderr)
        sys.exit(10)


if __name__ == '__main__':
    main()
