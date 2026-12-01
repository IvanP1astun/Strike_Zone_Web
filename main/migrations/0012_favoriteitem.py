import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def copy_old_favorites(apps, schema_editor):
    """Old Favorite rows (guns only) become FavoriteItem rows."""
    Favorite = apps.get_model('main', 'Favorite')
    FavoriteItem = apps.get_model('main', 'FavoriteItem')
    ContentType = apps.get_model('contenttypes', 'ContentType')
    if not Favorite.objects.exists():
        return
    gun_type, _created = ContentType.objects.get_or_create(app_label='main', model='gun')
    for favorite in Favorite.objects.all():
        FavoriteItem.objects.get_or_create(
            user_id=favorite.user_id, content_type=gun_type, object_id=favorite.airsoft_gun_id
        )


class Migration(migrations.Migration):

    dependencies = [
        ('contenttypes', '0002_remove_content_type_name'),
        ('main', '0011_gameregistration_attended'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='FavoriteItem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('object_id', models.PositiveIntegerField()),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Добавлено')),
                ('content_type', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='contenttypes.contenttype')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='favorite_items', to=settings.AUTH_USER_MODEL, verbose_name='Пользователь')),
            ],
            options={
                'verbose_name': 'Избранный товар',
                'verbose_name_plural': 'Избранные товары',
                'ordering': ['-created_at'],
            },
        ),
        migrations.AddConstraint(
            model_name='favoriteitem',
            constraint=models.UniqueConstraint(fields=('user', 'content_type', 'object_id'), name='unique_favorite_item'),
        ),
        migrations.RunPython(copy_old_favorites, migrations.RunPython.noop),
    ]
