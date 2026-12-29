"""Keeps old accounts working. Django 5.1 removed its unsalted MD5 checker, but about half of all accounts have such a password."""
import hashlib

from django.contrib.auth.hashers import BasePasswordHasher, mask_hash
from django.utils.crypto import constant_time_compare


class UnsaltedMD5PasswordHasher(BasePasswordHasher):
    """Checks passwords stored as a plain MD5 hash. When the person logs in, Django replaces it using the first hasher in the list."""
    algorithm = 'unsalted_md5'      # The name Django still gives to this format.

    def salt(self):
        return ''

    def encode(self, password, salt=''):
        return hashlib.md5(password.encode()).hexdigest()

    def decode(self, encoded):
        return {'algorithm': self.algorithm, 'hash': encoded[5:] if encoded.startswith('md5$$') else encoded, 'salt': None}

    def verify(self, password, encoded):
        return constant_time_compare(self.decode(encoded)['hash'], self.encode(password))

    def safe_summary(self, encoded):
        return {'algorithm': self.algorithm, 'hash': mask_hash(self.decode(encoded)['hash'], show=3)}

    def harden_runtime(self, password, encoded):
        pass
