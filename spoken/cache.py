import threading

from django.core.cache.backends.base import DEFAULT_TIMEOUT
from django.core.cache.backends.memcached import PyMemcacheCache
from pymemcache.exceptions import MemcacheError

PROBLEMS = (MemcacheError, OSError)


class Memcached(PyMemcacheCache):
    """Memcached is a help for the site, not a need.

    When it does not run, hangs, or refuses a value (memcached takes at most 1 MB by itself), pages are put together
    without it. The library alone would answer with an error page. Up to Django 1.11 the site behaved as written here, too.

    One object can be used by several threads at the same time: django-compressor and cms/views.py keep one for good.
    Each thread therefore has its own client with its own connection. With a common one (also with a pool) the end of
    a request in one thread closes the connection that another thread is reading from: errors and mixed up answers.
    """

    def __init__(self, server, params):
        super().__init__(server, {**params, 'OPTIONS': {'connect_timeout': 3, 'timeout': 3, **params.get('OPTIONS', {})}})
        self._own = threading.local()

    @property
    def _cache(self):
        if not hasattr(self._own, 'client'):
            self._own.client = self._class(self.client_servers, **self._options)
        return self._own.client

    def add(self, key, value, timeout=DEFAULT_TIMEOUT, version=None):
        try:
            return super().add(key, value, timeout, version)
        except PROBLEMS:
            return False

    def get(self, key, default=None, version=None):
        try:
            return super().get(key, default, version)
        except PROBLEMS:
            return default

    def set(self, key, value, timeout=DEFAULT_TIMEOUT, version=None):
        try:
            super().set(key, value, timeout, version)
        except PROBLEMS:
            self.delete(key, version)       # an older value must not stay

    def touch(self, key, timeout=DEFAULT_TIMEOUT, version=None):
        try:
            return super().touch(key, timeout, version)
        except PROBLEMS:
            return False

    def delete(self, key, version=None):
        try:
            return super().delete(key, version)
        except PROBLEMS:
            return False

    def get_many(self, keys, version=None):
        try:
            return super().get_many(keys, version)
        except PROBLEMS:
            return {}

    def set_many(self, data, timeout=DEFAULT_TIMEOUT, version=None):
        try:
            return super().set_many(data, timeout, version)
        except PROBLEMS:
            return list(data)

    def delete_many(self, keys, version=None):
        try:
            super().delete_many(keys, version)
        except PROBLEMS:
            pass
