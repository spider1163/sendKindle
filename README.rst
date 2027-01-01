CLI tool for sending files via email to your Kindle device.

Running
=======

You can run the tool directly simply by::

  $ ./sendKindle.py FILE...

or by::

  $ python3 sendKindle.py FILE...

(use ``--help`` option of course if you don't know this tool yet)

Installation
============

Python 3.9 or newer is required, there are no other dependencies. The
recommended way is to use `pipx <https://pipx.pypa.io/>`_::

  $ pipx install git+https://github.com/spider1163/sendKindle

Do not use ``pip install sendKindle``: this project is not published on PyPI,
so a package found there under this name would come from somebody else.

Configuration
=============

The first run creates ``~/.config/sendKindle/sendKindle.cfg``. Fill in your
SMTP server and your email addresses, then run the tool again.

* Port 587 uses STARTTLS, any other port uses implicit TLS (usually 465). The
  connection is always encrypted and the server certificate is verified. If
  your server uses a private certificate authority, set the ``SSL_CERT_FILE``
  environment variable to its certificate.
* If you don't set ``smtp_password``, you'll be asked for it each time. If you
  do, it is stored in plain text, in a file only you can read. Use a dedicated
  "app password" if your email provider supports it (Gmail requires it).
* Your ``user_email`` must be on the list of approved senders in your Amazon
  account.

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

  $ python3 -m pip install flake8 pytest
  $ flake8 . && pytest

The tests need the ``openssl`` command.

License
=======

This program is a free software, licensed under `GNU AGPL 3+ <http://www.gnu.org/licenses/agpl-3.0.html>`_.
