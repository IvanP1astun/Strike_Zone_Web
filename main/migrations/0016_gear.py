import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('main', '0015_gamephoto'),
    ]

    operations = [
        migrations.CreateModel(
            name='PlayerGear',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=100, verbose_name='Название')),
                ('kind', models.CharField(choices=[('aeg', 'Электропривод (AEG)'), ('gbb', 'Газовый (GBB)'), ('spring', 'Пружинный'), ('sniper', 'Снайперская винтовка'), ('pistol', 'Пистолет'), ('other', 'Другое')], default='aeg', max_length=10, verbose_name='Тип')),
                ('notes', models.CharField(blank=True, max_length=200, verbose_name='Заметки')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Добавлено')),
                ('owner', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='gear', to=settings.AUTH_USER_MODEL, verbose_name='Владелец')),
            ],
            options={
                'verbose_name': 'Снаряжение игрока',
                'verbose_name_plural': 'Снаряжение игроков',
                'ordering': ['name', 'id'],
            },
        ),
        migrations.CreateModel(
            name='ChronoMeasurement',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('velocity_ms', models.DecimalField(decimal_places=1, max_digits=5, validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(400)], verbose_name='Скорость, м/с')),
                ('bb_weight_g', models.DecimalField(decimal_places=2, max_digits=4, validators=[django.core.validators.MinValueValidator(Decimal('0.05')), django.core.validators.MaxValueValidator(Decimal('2'))], verbose_name='Вес шара, г')),
                ('measured_at', models.DateField(default=django.utils.timezone.localdate, verbose_name='Дата замера')),
                ('note', models.CharField(blank=True, max_length=100, verbose_name='Примечание')),
                ('gear', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='measurements', to='main.playergear', verbose_name='Оружие')),
            ],
            options={
                'verbose_name': 'Замер хронографа',
                'verbose_name_plural': 'Замеры хронографа',
                'ordering': ['-measured_at', '-id'],
            },
        ),
    ]
