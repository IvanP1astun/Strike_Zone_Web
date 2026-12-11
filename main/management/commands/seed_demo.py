from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from main.models import (
    AirsoftEquipment, AirsoftGame, Gun, GunAccessory, GunModule, News,
)

User = get_user_model()

# (name, days from today, location, latitude, longitude, price, max players, description)
GAMES = [
    ('Операция «Рассвет»', 9, 'Подмосковье, полигон «Сосны»', '55.912300', '37.512400', '1500', 40,
     'Утренняя сценарная игра на открытой местности: две команды, захват точек и эвакуация. '
     'Сбор в 8:00, начало в 9:30, хронографирование у входа.'),
    ('Ночной штурм', 16, 'Подмосковье, заброшенная ферма', '55.801500', '37.201800', '2000', 30,
     'Ночная игра в постройках. Нужны фонарь с красным светом и защита лица. '
     'Лимит мощности 1.5 Дж в помещении.'),
    ('Кубок StrikeZone', 30, 'Московская область, поле «Север»', '56.020100', '37.650500', '2500', 60,
     'Командный турнир: четыре команды по 15 человек, три раунда и финал. '
     'Призы лучшим командам, лист ожидания открыт.'),
]
PAST_GAME = (
    'Открытие сезона', -10, 'Подмосковье, полигон «Сосны»', '55.912300', '37.512400', '1200', 35,
    'Первая игра сезона. Спасибо всем, кто пришёл!',
    'Отыграли четыре сценария при хорошей погоде. Победила команда «Север» (3:1). '
    'Хронографирование прошли все участники, нарушений безопасности не было. Фото из игры в галерее.',
)
NEWS = [
    ('Открыта запись на «Кубок StrikeZone»',
     'Регистрация на командный турнир открыта. Мест ограниченное количество: если места закончатся, '
     'вы попадёте в лист ожидания и получите уведомление, когда место освободится.'),
    ('Новые правила хронографирования',
     'С этого сезона мощность каждого привода проверяется на хронографе перед игрой, а результаты '
     'записываются в профиль игрока. Подробности на странице «Правила».'),
    ('Календарь игр в вашем телефоне',
     'Подпишитесь на календарь игр (ссылка .ics в разделе «Календарь»), и все ближайшие игры '
     'появятся в календаре на телефоне и обновятся автоматически.'),
]
GUNS = [
    ('Demo AEG M4A1', 'M4A1', 'Classic Army', 'Электропневматический привод с металлическим ресивером.', '21500'),
    ('Demo AK-74M', 'AK-74M', 'Tokyo Marui', 'Классика для открытых полигонов, хорошая кучность.', '28900'),
    ('Demo SVD DMR', 'SVD', 'Cyma', 'Снайперская платформа для дальних дистанций.', '17800'),
    ('Demo Glock 17', 'G17', 'WE', 'Газовый пистолет, отличный вторичный ствол.', '9800'),
]
EQUIPMENT = [
    ('Demo Хронограф', 'chrono', 'Портативный хронограф для проверки скорости и энергии шара.', '3900'),
    ('Demo Зарядное устройство', 'charger', 'Умная зарядка для LiPo/NiMH аккумуляторов.', '2100'),
    ('Demo Аккумулятор LiPo 11.1V', 'battery', 'Ёмкость 1200 мАч, разъём Tamiya.', '1500'),
]
ACCESSORIES = [
    ('Demo Коллиматорный прицел', 'Прицел', 'Красная точка с креплением на планку Пикатинни.', '2400'),
    ('Demo Тактический фонарь', 'Фонарь', 'Фонарь с красным светом для ночных игр.', '1700'),
    ('Demo Глушитель-имитация', 'Имитация', 'Лёгкая имитация глушителя, не влияет на мощность.', '900'),
]
MODULES = [
    ('Demo Рукоять для M4', 'petg', 'Эргономичная рукоять, напечатана на 3D-принтере.', '600'),
    ('Demo Крепление на планку', 'pla', 'Универсальное крепление для фонаря.', '350'),
    ('Demo Ручка перезарядки', 'nylon', 'Усиленная ручка из нейлона.', '450'),
]


class Command(BaseCommand):
    help = (
        'Fills an empty site with demo games, news and catalog items (for screenshots and '
        'a portfolio). Safe to repeat: existing items are skipped. --clear removes only the '
        'demo items. Needs --yes so that it is never run by accident.'
    )

    def add_arguments(self, parser):
        parser.add_argument('--yes', action='store_true', help='Confirm that demo data may be added or removed')
        parser.add_argument('--clear', action='store_true', help='Remove the demo data created by this command')

    def handle(self, *args, **options):
        if not options['yes']:
            raise CommandError('Add --yes to confirm (this changes the database).')
        with transaction.atomic():
            if options['clear']:
                self.clear()
            else:
                self.seed()

    def seed(self):
        author = User.objects.filter(is_superuser=True).first() or User.objects.first()
        if author is None:
            raise CommandError('Create a user first (manage.py createsuperuser): news need an author.')
        today = timezone.localdate()
        created = 0

        rows = [(*row, None) for row in GAMES] + [PAST_GAME]
        for name, days, location, lat, lon, price, max_players, description, report in rows:
            game, was_created = AirsoftGame.objects.get_or_create(
                name=name,
                defaults={
                    'date': today + timedelta(days=days), 'location': location,
                    'latitude': Decimal(lat), 'longitude': Decimal(lon), 'price': Decimal(price),
                    'max_players': max_players, 'description': description, 'created_by': author,
                },
            )
            if was_created:
                created += 1
                if report:
                    game.report = report
                    game.report_updated_at = timezone.now()
                game.update_status()
                game.save()

        now = timezone.now()
        for index, (title, content) in enumerate(NEWS):
            _news, was_created = News.objects.get_or_create(
                title=title,
                defaults={
                    'content': content, 'author': author,
                    'created_at': now - timedelta(days=index * 3),
                    # Already "announced": demo news must not email or message subscribers.
                    'notified_at': now,
                },
            )
            created += was_created

        for name, model, brand, description, price in GUNS:
            _obj, was_created = Gun.objects.get_or_create(
                name=name,
                defaults={'model': model, 'brand': brand, 'description': description, 'price': Decimal(price)},
            )
            created += was_created
        for name, category, description, price in EQUIPMENT:
            created += AirsoftEquipment.objects.get_or_create(
                name=name, defaults={'category': category, 'description': description, 'price': Decimal(price)},
            )[1]
        for name, kind, description, price in ACCESSORIES:
            created += GunAccessory.objects.get_or_create(
                name=name, defaults={'type': kind, 'description': description, 'price': Decimal(price)},
            )[1]
        for name, material, description, price in MODULES:
            created += GunModule.objects.get_or_create(
                name=name, defaults={'material': material, 'description': description, 'price': Decimal(price)},
            )[1]
        self.stdout.write(self.style.SUCCESS(f'Demo data added: {created} new items.'))

    def clear(self):
        names_games = [row[0] for row in GAMES] + [PAST_GAME[0]]
        removed = 0
        removed += AirsoftGame.objects.filter(name__in=names_games).delete()[0]
        removed += News.objects.filter(title__in=[row[0] for row in NEWS]).delete()[0]
        removed += Gun.objects.filter(name__in=[row[0] for row in GUNS]).delete()[0]
        removed += AirsoftEquipment.objects.filter(name__in=[row[0] for row in EQUIPMENT]).delete()[0]
        removed += GunAccessory.objects.filter(name__in=[row[0] for row in ACCESSORIES]).delete()[0]
        removed += GunModule.objects.filter(name__in=[row[0] for row in MODULES]).delete()[0]
        self.stdout.write(self.style.SUCCESS(f'Demo data removed: {removed} rows.'))
