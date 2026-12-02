from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('main', '0016_gear'),
    ]

    operations = [
        migrations.AddField(
            model_name='news',
            name='notified_at',
            field=models.DateTimeField(blank=True, editable=False, null=True, verbose_name='Подписчики уведомлены'),
        ),
        migrations.AddField(
            model_name='profile',
            name='notify_news',
            field=models.BooleanField(default=False, verbose_name='Новости сайта'),
        ),
    ]
