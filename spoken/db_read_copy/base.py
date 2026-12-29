"""The MySQL/MariaDB backend of Django for the read-only copy used by the statistics pages.

That copy runs MariaDB 10.2. Django 5.2 refuses to connect to anything older than 10.5, although the
simple SELECTs of the statistics pages work there. Not needed any more once the copy runs 10.5 or newer.
"""
from django.db.backends.mysql import base

from .features import DatabaseFeatures


class DatabaseWrapper(base.DatabaseWrapper):
    features_class = DatabaseFeatures
