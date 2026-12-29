from django.db.backends.mysql import features


class DatabaseFeatures(features.DatabaseFeatures):
    minimum_database_version = (10, 2)
