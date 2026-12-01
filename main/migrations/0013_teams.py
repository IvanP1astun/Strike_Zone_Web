import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('main', '0012_favoriteitem'),
    ]

    operations = [
        migrations.AddField(
            model_name='airsoftgame',
            name='teams_published',
            field=models.BooleanField(default=False, verbose_name='Команды опубликованы'),
        ),
        migrations.CreateModel(
            name='GameTeam',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=50, verbose_name='Название')),
                ('color', models.CharField(choices=[('red', 'Красный'), ('blue', 'Синий'), ('green', 'Зелёный'), ('yellow', 'Жёлтый'), ('orange', 'Оранжевый'), ('black', 'Чёрный'), ('white', 'Белый')], default='red', max_length=10, verbose_name='Цвет')),
                ('game', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='teams', to='main.airsoftgame', verbose_name='Игра')),
            ],
            options={
                'verbose_name': 'Команда',
                'verbose_name_plural': 'Команды',
                'ordering': ['id'],
            },
        ),
        migrations.AddConstraint(
            model_name='gameteam',
            constraint=models.UniqueConstraint(fields=('game', 'name'), name='unique_team_name_per_game'),
        ),
        migrations.AddField(
            model_name='gameregistration',
            name='team',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='members', to='main.gameteam', verbose_name='Команда'),
        ),
    ]
