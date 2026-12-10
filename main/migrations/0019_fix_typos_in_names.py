import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Only verbose names change (typos «Страйбольн…», «привода»); no schema change."""

    dependencies = [
        ('main', '0018_game_coordinates'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='airsoftequipment',
            options={'verbose_name': 'Страйкбольное оборудование', 'verbose_name_plural': 'Страйкбольное оборудование'},
        ),
        migrations.AlterModelOptions(
            name='gun',
            options={'ordering': ['name'], 'verbose_name': 'Страйкбольный привод', 'verbose_name_plural': 'Страйкбольные приводы'},
        ),
        migrations.AlterField(
            model_name='gun',
            name='name',
            field=models.CharField(help_text='Страйкбольное оружие', max_length=150, unique=True, verbose_name='Страйкбольное оружие'),
        ),
        migrations.AlterField(
            model_name='catalog',
            name='airsoft_equipment',
            field=models.ManyToManyField(blank=True, to='main.airsoftequipment', verbose_name='Страйкбольное оборудование'),
        ),
        migrations.AlterField(
            model_name='catalog',
            name='airsoft_games',
            field=models.ManyToManyField(blank=True, to='main.airsoftgame', verbose_name='Страйкбольные игры'),
        ),
        migrations.AlterField(
            model_name='catalog',
            name='guns',
            field=models.ManyToManyField(blank=True, to='main.gun', verbose_name='Страйкбольные приводы'),
        ),
        migrations.AlterField(
            model_name='catalog',
            name='guns_accessories',
            field=models.ManyToManyField(blank=True, to='main.gunaccessory', verbose_name='Страйкбольные аксессуары'),
        ),
        migrations.AlterField(
            model_name='catalog',
            name='guns_modules',
            field=models.ManyToManyField(blank=True, to='main.gunmodule', verbose_name='Страйкбольные модули'),
        ),
        migrations.AlterField(
            model_name='favorite',
            name='airsoft_gun',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='main.gun', verbose_name='Страйкбольное оружие'),
        ),
    ]
