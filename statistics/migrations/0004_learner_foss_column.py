from django.db import migrations


def add_missing_column(apps, schema_editor):
    """The live database never got the foss column of 0001. Newer Django reads it whenever a FOSS is deleted in the admin."""
    Learner = apps.get_model('statistics', 'Learner')
    connection = schema_editor.connection
    with connection.cursor() as cursor:
        columns = [c.name for c in connection.introspection.get_table_description(cursor, Learner._meta.db_table)]
    if 'foss_id' not in columns:
        schema_editor.add_field(Learner, Learner._meta.get_field('foss'))


class Migration(migrations.Migration):

    dependencies = [
        ('statistics', '0003_whitelistedip'),
        ('creation', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(add_missing_column, migrations.RunPython.noop, atomic=False),
    ]
