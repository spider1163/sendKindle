==========
sendKindle
==========

.. image:: https://github.com/spider1163/sendKindle/actions/workflows/python-package.yml/badge.svg?branch=master
   :target: https://github.com/spider1163/sendKindle/actions/workflows/python-package.yml
   :alt: Build status

CLI tool for sending files via email to your Kindle device. It is a single
Python script without any dependencies.

This is a fork of `kparal/sendKindle <https://github.com/kparal/sendKindle>`_,
which its author stopped maintaining in 2021. It adds TLS certificate verification, a private
config file, clearer errors and tests.

.. contents::
   :local:

Quick start
===========

1. Install the tool (Python 3.9 or newer is required), for example with
   `pipx <https://pipx.pypa.io/>`_::

     $ pipx install git+https://github.com/spider1163/sendKindle

2. Run it once, to create the config file::

     $ sendKindle book.epub

3. Edit ``~/.config/sendKindle/sendKindle.cfg``, see Configuration_.

4. In your Amazon account, find your Kindle's email address and add your own
   address to the approved senders (*Manage Your Content and Devices* >
   *Preferences* > *Personal Document Settings*).

5. Send your book::

     $ sendKindle book.epub

**Do not use** ``pip install sendKindle``: this project is not published on
PyPI, so a package found there under this name would come from somebody else.

You can also run the script without installing it::

  $ python3 sendKindle.py book.epub

To upgrade, use ``pipx upgrade sendKindle``.

Usage
=====

::

  sendKindle [-h] [--version] [--password PASSWORD] [-c] FILE [FILE ...]

``-c``, ``--convert``
  Ask Kindle service to convert the documents to Kindle format (mainly for
  PDFs). This sets the email subject to "Convert".

``--password PASSWORD``
  Use this password instead of the one in the config file. Avoid it on shared
  computers: other users can see it in the process list, and your shell may
  save it in its history.

Several files are sent as a single email::

  $ sendKindle first.epub second.pdf

Configuration
=============

The config file is ``~/.config/sendKindle/sendKindle.cfg``::

  [Default]
  smtp_server = smtp.gmail.com
  smtp_port = 465
  smtp_login = username
  user_email = username@gmail.com
  kindle_email = username@kindle.com
  # optional
  smtp_password = password
  convert = False

=================  ==========================================================
``smtp_server``    your email provider's SMTP server
``smtp_port``      587 uses STARTTLS, any other port uses implicit TLS
                   (usually 465)
``smtp_login``     your login on this server
``user_email``     your address, it has to be an approved sender in your
                   Amazon account
``kindle_email``   the address of your Kindle
``smtp_password``  optional, you'll be asked for it each time if it's missing
``convert``        optional, ``True`` has the same effect as ``--convert``
=================  ==========================================================

Gmail doesn't accept your usual password here, you need to create an `app
password <https://support.google.com/accounts/answer/185833>`_.

Security
========

* The connection is always encrypted, and the password is only sent once the
  server's certificate has been verified.
* ``smtp_password`` is stored in plain text. The config file is created
  readable only by you, and its permissions are restricted if it contains a
  password and other users can access it. Prefer an app password, which you
  can revoke, or leave the option out.

Troubleshooting
===============

The certificate could not be verified
  If your server uses a private certificate authority or a self-signed
  certificate, set the ``SSL_CERT_FILE`` environment variable to the
  certificate::

    $ SSL_CERT_FILE=~/my-ca.pem sendKindle book.epub

``SMTPAuthenticationError``
  Check ``smtp_login`` and the password. Your provider may require an app
  password.

The connection fails or times out
  Check that the port matches the encryption used by your server, see
  Configuration_.

The email is sent, but nothing arrives on the Kindle
  Check the approved senders and ``kindle_email``. Amazon also limits the
  size, number and format of files, see `its help page
  <https://www.amazon.com/gp/help/customer/display.html?nodeId=G5WYD9SAF7PGXRNA>`_.
  sendKindle prints a warning above 50 MB or 25 files, and for MOBI and AZW
  files, but still sends the email.

Exit codes
==========

===  ==============================================
0    email sent
2    invalid command line
3    config file unreadable or invalid
4    config file could not be created
5    config file created, please edit it
6    a file to be sent could not be read
7    communication with the SMTP server failed
10   interrupted
===  ==============================================

Development
===========

::

  $ python3 -m venv .venv
  $ . .venv/bin/activate
  $ pip install -r requirements-dev.txt
  $ flake8 . && pytest

The linter needs Python 3.11 or newer, and the tests need the ``openssl``
command. They use a local SMTP server and never send a real email.

License
=======

This program is a free software, licensed under `GNU AGPL 3+ <https://www.gnu.org/licenses/agpl-3.0.html>`_.
