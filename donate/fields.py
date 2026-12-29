from django.db import models


class Char32UUIDField(models.UUIDField):
    """
    UUID kept in a char(32) column.

    From Django 5.0 a plain UUIDField uses the native uuid type on
    MariaDB 10.7+, which does not match the existing char(32) column:
    lookups find nothing and inserts fail with "Data too long".
    """

    def db_type(self, connection):
        return 'char(32)'

    def get_db_prep_value(self, value, connection, prepared=False):
        value = super().get_db_prep_value(value, connection, prepared)
        if value is None:
            return None
        return getattr(value, 'hex', value)
