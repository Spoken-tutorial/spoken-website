# -*- coding: utf-8 -*-


from django.db import models, migrations


class Migration(migrations.Migration):

    dependencies = [
        ('events', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='test',
            name='training',
            field=models.ForeignKey(on_delete=models.CASCADE, to='events.TrainingRequest', null=True),
        ),
    ]
