#!/usr/bin/env python3
"""
    Configuration for Gunicorn
"""

import multiprocessing


# systemd tracks the foreground process. A PID file in the install directory
# can point to an unrelated process when a backup is restored.
bind = '127.0.0.1:__PORT__'
# YunoHost sets this header on the loopback proxy. Other scheme headers
# use different conventions and may conflict with Gunicorn's defaults.
secure_scheme_headers = {'X-FORWARDED-PROTO': 'https'}

# https://docs.gunicorn.org/en/latest/settings.html#workers
workers = multiprocessing.cpu_count() * 2 + 1

# https://docs.gunicorn.org/en/latest/settings.html#logging
loglevel = 'info'

# https://docs.gunicorn.org/en/latest/settings.html#logging
accesslog = '/var/log/__APP__/__APP__.log'
errorlog = '/var/log/__APP__/__APP__.log'
