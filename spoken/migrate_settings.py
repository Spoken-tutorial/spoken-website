"""Settings for "manage.py migrate" while the site is online (DJANGO_SETTINGS_MODULE=spoken.migrate_settings).

A change of a table waits at most 5 seconds until the table is free. With the normal value (one day) all other requests would have to wait behind it."""
from spoken.settings import *

_options = DATABASES['default'].setdefault('OPTIONS', {})
_options['init_command'] = '; '.join(x for x in (_options.get('init_command', '').rstrip('; '), 'SET SESSION lock_wait_timeout=5') if x)
