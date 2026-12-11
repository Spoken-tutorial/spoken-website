# -*- coding: utf-8 -*-
from __future__ import unicode_literals

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('events', '0061_auto_20261207_1401'),
    ]

    operations = [
        migrations.AddField(
            model_name='testattendance',
            name='alt_password',
            field=models.CharField(
                max_length=100,
                null=True,
            ),
        ),
    ]
