import calendar as calendar_module
import io
import uuid
from decimal import Decimal, InvalidOperation
import hmac
import json
import logging
import random
import secrets
from datetime import date, timedelta

from django.shortcuts import get_object_or_404, render, redirect
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.views import LoginView, LogoutView
from django.views.generic import ListView, CreateView
from django.urls import reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils import timezone
from django.utils.translation import gettext as _
from django.conf import settings
from django.db import connection, models, transaction
from django.db.models import Avg, Count, Prefetch
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from . import telegram_bot, user_notifications
from .catalog_filters import GAME_SORTS, PRODUCT_SORTS, filter_section
from .favorites import FAVORITE_KINDS, favorite_ids, toggle_favorite
from .ics import build_calendar
from .stats import player_stats
from .models import (
    News,
    Catalog,
    Gun,
    AirsoftEquipment,
    AirsoftGame,
    GunAccessory,
    GunModule,
    GameRegistration,
    GameTeam,
    GameComment,
    GameRating,
    GamePhoto,
    PlayerGear,
    ChronoMeasurement,
    Profile,
)

from .forms import (
    NewsForm,
    GameRegistrationForm,
    GameRegistrationEditForm,
    CustomUserCreationForm,
    CustomAuthenticationForm,
    NotificationSettingsForm,
    ProfileForm,
    GameCreateForm,
)

logger = logging.getLogger(__name__)


def home(request):
    """Главная страница с новостями."""
    news_list = News.objects.filter(is_published=True)[:10]
    return render(request, "main/index.html", {"news_list": news_list})


class NewsListView(ListView):
    """Список последних 10-и новостей."""

    model = News
    template_name = "main/index.html"
    context_object_name = "news_list"
    paginate_by = 10

    def get_queryset(self):
        return News.objects.filter(is_published=True)


class NewsCreateView(CreateView):
    """Создание новой новости. Доступно только для админов и модераторов."""

    model = News
    form_class = NewsForm
    template_name = "main/news_form.html"
    success_url = reverse_lazy("home")

    def dispatch(self, request, *args, **kwargs):
        """Проверка: только админы и модераторы"""
        if not (
            request.user.is_superuser
            or request.user.is_staff
            or request.user.groups.filter(name="moderators").exists()
        ):
            return render(request, "main/403.html", status=403)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        """Автоматически устанавливаем автора новости."""
        form.instance.author = self.request.user
        return super().form_valid(form)


def post(request):
    return render(request, "main/post.html")


def rules(request):
    return render(request, "main/rules.html")


def about(request):
    return render(request, "main/about.html")


# =============================================
# РЕГИСТРАЦИЯ И АВТОРИЗАЦИЯ
# =============================================


def register(request):
    """Регистрация нового пользователя"""
    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, _("Регистрация успешно завершена!"))
            return redirect("home")
    else:
        form = CustomUserCreationForm()
    return render(request, "registration/register.html", {"form": form})


class CustomLoginView(LoginView):
    """Авторизация пользователя"""

    authentication_form = CustomAuthenticationForm
    template_name = "registration/login.html"

    def get_success_url(self):
        return reverse_lazy("home")


class CustomLogoutView(LogoutView):
    """Выход пользователя"""

    next_page = "home"


# =============================================
# КАТАЛОГ
# =============================================


def catalog(request):
    """Страница каталога с разделами (всегда статичные)"""
    sections = [
        {
            "name": _("Страйкбольные игры"),
            "icon": "🎯",
            "description": _("Расписание, сценарии, регистрация на игры"),
            "count": AirsoftGame.objects.filter(is_active=True).count(),
            "url": "catalog_games",
            "color": "#dc3545",
        },
        {
            "name": _("Аксессуары 3D печать"),
            "icon": "🖨️",
            "description": _("Индивидуальные детали, апгрейды, кастом"),
            "count": GunModule.objects.count(),
            "url": "catalog_modules",
            "color": "#fd7e14",
        },
        {
            "name": _("Страйкбольные привода"),
            "icon": "🔫",
            "description": _("AEG, GBB, HPA, снайперские винтовки"),
            "count": Gun.objects.count(),
            "url": "catalog_guns",
            "color": "#198754",
        },
        {
            "name": _("Аксессуары для приводов"),
            "icon": "🧩",
            "description": _("Прицелы, глушители, тактические ручки"),
            "count": GunAccessory.objects.count(),
            "url": "catalog_accessories",
            "color": "#6f42c1",
        },
        {
            "name": _("Страйкбольное оборудование"),
            "icon": "🛡️",
            "description": _("Хронографы, зарядки, аккумуляторы"),
            "count": AirsoftEquipment.objects.count(),
            "url": "catalog_equipment",
            "color": "#0dcaf0",
        },
    ]

    return render(
        request,
        "catalog/catalog.html",
        {
            "sections": sections,
            "total_items": sum(s["count"] for s in sections),
        },
    )


def catalog_detail(request, pk):
    """Страница конкретного каталога (для обратной совместимости)"""
    catalog = get_object_or_404(Catalog, pk=pk)
    return render(request, "catalog/catalog_detail.html", {"catalog": catalog})


def _section(request, queryset, title, icon, search_fields, kind=None, is_games=False):
    """Общий вид раздела каталога: поиск, фильтры, сортировка, избранное."""
    sorts = GAME_SORTS if is_games else PRODUCT_SORTS
    items, filters = filter_section(
        queryset, request.GET, search_fields, sorts,
        has_stock=not is_games, is_games=is_games,
    )
    context = {
        "items": items,
        "title": title,
        "icon": icon,
        "back_url": "catalog",
        "filters": filters,
        "sort_options": [(key, label) for key, (label, _order) in sorts.items()],
        "favorite_kind": kind,
        "favorite_ids": favorite_ids(request.user, kind) if kind else set(),
    }
    if is_games:
        context["is_games"] = True
    return render(request, "catalog/section_list.html", context)


def catalog_games(request):
    """Список страйкбольных игр"""
    return _section(
        request,
        AirsoftGame.objects.filter(is_active=True),
        _("Страйкбольные игры"),
        "🎯",
        ["name", "location", "description"],
        is_games=True,
    )


def catalog_modules(request):
    """Список 3D-печати и модулей"""
    return _section(
        request, GunModule.objects.all(), _("Аксессуары 3D печать"), "🖨️",
        ["name", "description"], kind="module",
    )


def catalog_guns(request):
    """Список страйкбольных приводов"""
    return _section(
        request, Gun.objects.all(), _("Страйкбольные привода"), "🔫",
        ["name", "brand", "model", "description"], kind="gun",
    )


def catalog_accessories(request):
    """Список аксессуаров"""
    return _section(
        request, GunAccessory.objects.all(), _("Аксессуары для приводов"), "🧩",
        ["name", "type", "description"], kind="accessory",
    )


def catalog_equipment(request):
    """Список оборудования"""
    return _section(
        request, AirsoftEquipment.objects.all(), _("Страйкбольное оборудование"), "🛡️",
        ["name", "description"], kind="equipment",
    )


# =============================================
# ИЗБРАННОЕ
# =============================================

@login_required
def favorites(request):
    """Страница «Избранное»: товары каталога, добавленные пользователем."""
    groups = []
    for kind, (model, title, icon) in FAVORITE_KINDS.items():
        ids = favorite_ids(request.user, kind)
        items = model.objects.filter(pk__in=ids) if ids else model.objects.none()
        if items:
            groups.append({"kind": kind, "title": title, "icon": icon, "items": items})
    return render(
        request,
        "catalog/favorites.html",
        {"groups": groups, "total": sum(len(g["items"]) for g in groups)},
    )


@login_required
@require_POST
def favorite_toggle(request, kind, pk):
    """Добавить товар в избранное или убрать его оттуда."""
    if kind not in FAVORITE_KINDS:
        raise Http404
    get_object_or_404(FAVORITE_KINDS[kind][0], pk=pk)
    toggle_favorite(request.user, kind, pk)
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        target = reverse("favorites")
    return redirect(target)


def _published_teams(game):
    """Команды с участниками для показа игрокам (только если команды опубликованы)."""
    if not game.teams_published:
        return []
    members = GameRegistration.objects.filter(
        participation_status="yes", is_waitlisted=False
    ).order_by("last_name", "first_name")
    teams = game.teams.prefetch_related(Prefetch("members", queryset=members))
    return [team for team in teams if team.members.all()]


def _waitlist_message(registration):
    return _(
        "⏳ Свободных мест нет: вы в листе ожидания, ваша позиция — %(position)s. "
        "Если место освободится, вы получите его автоматически."
    ) % {"position": registration.waitlist_position}


def game_detail(request, game_id):
    """Детальная страница игры с формой регистрации"""
    game = get_object_or_404(AirsoftGame, id=game_id)
    registrations = game.registrations.all()

    # Получаем параметры фильтрации из GET-запроса
    status_filter = request.GET.get("status", "all")
    search_query = request.GET.get("search", "")

    # Фильтруем по статусу
    if status_filter != "all":
        registrations = registrations.filter(participation_status=status_filter)

    # Фильтруем по поиску (имя, фамилия, позывной, телефон)
    if search_query:
        registrations = registrations.filter(
            models.Q(first_name__icontains=search_query)
            | models.Q(last_name__icontains=search_query)
            | models.Q(callsign__icontains=search_query)
            | models.Q(phone_number__icontains=search_query)
        )
    # Статистика
    yes_count = game.registrations.filter(participation_status="yes").count()
    no_count = game.registrations.filter(participation_status="no").count()
    unknown_count = game.registrations.filter(participation_status="unknown").count()
    waitlist_count = game.registrations.filter(is_waitlisted=True).count()

    # Проверяем, зарегистрирован ли уже пользователь на эту игру
    user_registration = None
    if request.user.is_authenticated:
        user_registration = game.registrations.filter(user=request.user).first()

        if not user_registration and hasattr(request.user, "profile"):
            profile = request.user.profile
            if profile.phone_number:
                user_registration = game.registrations.filter(
                    phone_number=profile.phone_number
                ).first()
                if user_registration:
                    user_registration.user = request.user
                    user_registration.save()

    previous_status = user_registration.participation_status if user_registration else None

    if request.method == "POST":
        if user_registration:
            form = GameRegistrationEditForm(request.POST, instance=user_registration)
            if form.is_valid():
                registration = form.save()
                if registration.participation_status != previous_status:
                    transaction.on_commit(
                        lambda: user_notifications.notify_registration(registration)
                    )
                if registration.is_waitlisted:
                    messages.warning(request, _waitlist_message(registration))
                else:
                    messages.success(request, _("✅ Статус успешно обновлен!"))
                return redirect("game_detail", game_id=game.id)
        else:
            form = GameRegistrationForm(request.POST, user=request.user, game=game)
            if form.is_valid():
                registration = form.save(commit=False)
                registration.game = game
                if request.user.is_authenticated:
                    registration.user = request.user
                registration.save()
                transaction.on_commit(
                    lambda: user_notifications.notify_registration(registration)
                )
                if registration.is_waitlisted:
                    messages.warning(request, _waitlist_message(registration))
                else:
                    messages.success(request, _("✅ Вы успешно зарегистрировались на игру!"))
                return redirect("game_detail", game_id=game.id)
            else:
                for field, errors in form.errors.items():
                    for error in errors:
                        messages.error(request, error)
    else:
        if user_registration:
            form = GameRegistrationEditForm(instance=user_registration)
        else:
            form = GameRegistrationForm(user=request.user, game=game)

    return render(
        request,
        "catalog/game_detail.html",
        {
            "game": game,
            "registrations": registrations,
            "form": form,
            "user_registration": user_registration,
            "yes_count": yes_count,
            "no_count": no_count,
            "unknown_count": unknown_count,
            "waitlist_count": waitlist_count,
            "total_count": game.registrations.count(),
            "can_manage_teams": request.user.has_perm("main.can_add_game"),
            "can_edit_report": request.user.has_perm("main.can_add_game"),
            "comments": game.comments.select_related("user", "user__profile"),
            "rating_summary": _rating_summary(game),
            "my_rating": _my_rating(request.user, game),
            "can_rate": _can_rate(request.user, game),
            "photos": game.photos.all(),
            "can_upload_photo": _can_upload_photo(request.user, game),
            "can_moderate": request.user.has_perm("main.can_add_game"),
            "teams": _published_teams(game),
            "can_mark_attendance": (
                request.user.has_perm("main.can_add_game")
                and game.date <= timezone.localdate()
            ),
            "status_filter": status_filter,
            "search_query": search_query,
        },
    )


@login_required
def cancel_registration(request, registration_id):
    """Отмена регистрации на игру"""
    registration = get_object_or_404(
        GameRegistration, id=registration_id, user=request.user
    )
    game_id = registration.game.id
    registration.delete()
    messages.success(request, _("Вы отменили регистрацию на игру"))
    return redirect("game_detail", game_id=game_id)


@login_required
def profile(request):
    """Личный кабинет пользователя"""
    user = request.user

    # Создаем профиль если его нет
    profile, created = Profile.objects.get_or_create(user=user)

    # Получаем регистрации пользователя
    user_registrations = (
        GameRegistration.objects.filter(user=user)
        .select_related("game")
        .order_by("-game__date")
    )

    # Текущие игры (дата >= сегодня)
    upcoming_registrations = user_registrations.filter(
        game__date__gte=timezone.now().date()
    )

    # Прошедшие игры
    past_registrations = user_registrations.filter(game__date__lt=timezone.now().date())

    if request.method == "POST":
        form = ProfileForm(request.POST, request.FILES, instance=profile, user=user)
        if form.is_valid():
            form.save(user=user)
            messages.success(request, _("Профиль успешно обновлен!"))
            return redirect("profile")
    else:
        form = ProfileForm(instance=profile, user=user)

    return render(
        request,
        "profile/profile.html",
        {
            "profile": profile,
            "form": form,
            "user_registrations": user_registrations,
            "upcoming_registrations": upcoming_registrations,
            "past_registrations": past_registrations,
            "stats": player_stats(user),
            "notification_form": NotificationSettingsForm(instance=profile),
            "telegram_bot_username": settings.TELEGRAM_BOT_USERNAME,
        },
    )


# =============================================
# УВЕДОМЛЕНИЯ
# =============================================

@login_required
@require_POST
def notification_settings(request):
    """Сохранить настройки уведомлений (email / Telegram / язык)."""
    profile, _created = Profile.objects.get_or_create(user=request.user)
    form = NotificationSettingsForm(request.POST, instance=profile)
    if form.is_valid():
        form.save()
        messages.success(request, _("Настройки уведомлений сохранены."))
    else:
        messages.error(request, _("Не удалось сохранить настройки уведомлений."))
    return redirect("profile")


@login_required
@require_POST
def telegram_connect(request):
    """Создать одноразовый код привязки Telegram (ссылка на бота покажется в профиле)."""
    profile, _created = Profile.objects.get_or_create(user=request.user)
    if not settings.TELEGRAM_BOT_USERNAME:
        messages.error(request, _("Уведомления в Telegram пока не настроены на сайте."))
    else:
        profile.telegram_link_token = secrets.token_urlsafe(16)
        profile.save(update_fields=["telegram_link_token", "updated_at"])
    return redirect("profile")


@login_required
@require_POST
def telegram_disconnect(request):
    """Отвязать Telegram."""
    profile, _created = Profile.objects.get_or_create(user=request.user)
    profile.telegram_chat_id = None
    profile.telegram_link_token = ""
    profile.save(update_fields=["telegram_chat_id", "telegram_link_token", "updated_at"])
    messages.success(request, _("Telegram отключён."))
    return redirect("profile")


@csrf_exempt
@require_POST
def telegram_webhook(request):
    """Webhook Telegram-бота. Защищён секретным заголовком, который Telegram
    присылает, если секрет передан в setWebhook (команда set_telegram_webhook)."""
    secret = settings.TELEGRAM_WEBHOOK_SECRET
    if not secret:
        raise Http404
    received = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not hmac.compare_digest(received.encode(), secret.encode()):
        return HttpResponse(status=403)
    try:
        update = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return HttpResponse(status=400)
    try:
        telegram_bot.handle_update(update)
    except Exception:
        # always answer 200, otherwise Telegram keeps re-sending the update
        logger.exception("Telegram webhook failed")
    return HttpResponse("ok")


@login_required
@permission_required('main.can_add_game', raise_exception=True)
def game_create(request):
    """Создание новой игры (только для организаторов)"""
    if request.method == 'POST':
        form = GameCreateForm(request.POST, request.FILES)
        if form.is_valid():
            game = form.save(commit=False)
            game.created_by = request.user
            game.save()
            messages.success(
                request,
                _('✅ Игра "%(name)s" успешно создана!') % {"name": game.name},
            )
            return redirect('game_detail', game_id=game.id)
    else:
        form = GameCreateForm()
    
    return render(request, 'catalog/game_create.html', {
        'form': form,
        'title': _('Создание игры'),
        'icon': '➕',
    })


@require_safe
@never_cache
def health(request):
    """Liveness/readiness probe for Docker and monitoring.

    Returns 200 when the app can reach the database, 503 otherwise.
    It exposes no data, so it is public.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        logger.exception("Health check failed: database is not reachable")
        return JsonResponse({"status": "error", "database": "unavailable"}, status=503)
    return JsonResponse({"status": "ok", "database": "ok"})


# =============================================
# КАЛЕНДАРЬ ИГР
# =============================================

CALENDAR_MIN_YEAR = 2000
CALENDAR_MAX_YEAR = 2100


def _month_shift(year, month, delta):
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def games_calendar(request):
    """Месячный календарь активных игр."""
    today = timezone.localdate()
    try:
        year = int(request.GET.get("year", today.year))
        month = int(request.GET.get("month", today.month))
        date(year, month, 1)
        if not CALENDAR_MIN_YEAR <= year <= CALENDAR_MAX_YEAR:
            raise ValueError
    except (TypeError, ValueError):
        year, month = today.year, today.month

    weeks_dates = calendar_module.Calendar(firstweekday=0).monthdatescalendar(year, month)
    first_day, last_day = weeks_dates[0][0], weeks_dates[-1][-1]
    games = AirsoftGame.objects.filter(
        is_active=True, date__gte=first_day, date__lte=last_day
    ).order_by("date", "name")
    by_day = {}
    for game in games:
        by_day.setdefault(game.date, []).append(game)

    weeks = [
        [
            {
                "date": day,
                "in_month": day.month == month,
                "is_today": day == today,
                "games": by_day.get(day, []),
            }
            for day in week
        ]
        for week in weeks_dates
    ]
    prev_year, prev_month = _month_shift(year, month, -1)
    next_year, next_month = _month_shift(year, month, 1)
    month_games = [g for g in games if g.date.month == month and g.date.year == year]
    return render(
        request,
        "catalog/calendar.html",
        {
            "weeks": weeks,
            "month_date": date(year, month, 1),
            # 2024-01-01 is a Monday: used for localized weekday names
            "weekdays": [date(2024, 1, 1) + timedelta(days=i) for i in range(7)],
            "month_games": month_games,
            "prev": {"year": prev_year, "month": prev_month},
            "next": {"year": next_year, "month": next_month},
            "show_prev": (prev_year, prev_month) >= (CALENDAR_MIN_YEAR, 1),
            "show_next": (next_year, next_month) <= (CALENDAR_MAX_YEAR, 12),
        },
    )


def _ics_response(request, games, filename=None):
    content = build_calendar(
        games,
        url_for=lambda game: request.build_absolute_uri(
            reverse("game_detail", args=[game.id])
        ),
        host=request.get_host(),
    )
    response = HttpResponse(content, content_type="text/calendar; charset=utf-8")
    if filename:
        response["Content-Disposition"] = 'attachment; filename="%s"' % filename
    return response


@require_safe
def game_ics(request, game_id):
    """Скачать одну игру как событие календаря (.ics)."""
    game = get_object_or_404(AirsoftGame, id=game_id)
    return _ics_response(request, [game], filename="game-%s.ics" % game.id)


@require_safe
def games_ics_feed(request):
    """Лента предстоящих активных игр для подписки в календаре (.ics)."""
    games = AirsoftGame.objects.filter(
        is_active=True, date__gte=timezone.localdate()
    ).order_by("date", "name")
    return _ics_response(request, games)


# =============================================
# ПРИСУТСТВИЕ НА ИГРЕ
# =============================================

ATTENDANCE_VALUES = {"1": True, "0": False, "": None}


@login_required
@permission_required("main.can_add_game", raise_exception=True)
def game_attendance(request, game_id):
    """Организатор отмечает, кто пришёл на игру (с дня игры и позже)."""
    game = get_object_or_404(AirsoftGame, id=game_id)
    if game.date > timezone.localdate():
        messages.error(request, _("Отметить присутствие можно в день игры или позже."))
        return redirect("game_detail", game_id=game.id)

    registrations = list(
        game.confirmed_registrations().order_by("last_name", "first_name")
    )
    if request.method == "POST":
        for registration in registrations:
            value = request.POST.get("attended_%s" % registration.id)
            if value not in ATTENDANCE_VALUES:
                continue  # missing or invalid: leave the mark as it is
            new_mark = ATTENDANCE_VALUES[value]
            if new_mark != registration.attended:
                # update(): no need to run the registration save() logic
                GameRegistration.objects.filter(pk=registration.pk).update(
                    attended=new_mark
                )
        messages.success(request, _("Присутствие сохранено."))
        return redirect("game_attendance", game_id=game.id)

    return render(
        request,
        "catalog/game_attendance.html",
        {
            "game": game,
            "registrations": registrations,
            "came": sum(1 for r in registrations if r.attended is True),
            "total": len(registrations),
        },
    )


# =============================================
# ОТЧЁТ, КОММЕНТАРИИ И ОЦЕНКА ИГРЫ
# =============================================

MAX_COMMENT_LENGTH = 2000


def _rating_summary(game):
    data = game.ratings.aggregate(avg=Avg("value"), count=Count("id"))
    average = round(data["avg"], 1) if data["avg"] is not None else None
    return {"average": average, "count": data["count"]}


def _my_rating(user, game):
    if not user.is_authenticated:
        return None
    rating = game.ratings.filter(user=user).first()
    return rating.value if rating else None


def _can_rate(user, game):
    """Оценить игру может только тот, кого организатор отметил как пришедшего."""
    if not user.is_authenticated or game.date > timezone.localdate():
        return False
    return game.registrations.filter(user=user, attended=True).exists()


@login_required
@permission_required("main.can_add_game", raise_exception=True)
@require_POST
def game_report(request, game_id):
    """Организатор сохраняет текстовый отчёт об игре (пустой текст — удаляет)."""
    game = get_object_or_404(AirsoftGame, id=game_id)
    text = request.POST.get("report", "").strip()
    AirsoftGame.objects.filter(pk=game.pk).update(
        report=text, report_updated_at=timezone.now() if text else None
    )
    messages.success(request, _("Отчёт сохранён.") if text else _("Отчёт удалён."))
    return redirect("game_detail", game_id=game.id)


@login_required
@require_POST
def game_comment_add(request, game_id):
    game = get_object_or_404(AirsoftGame, id=game_id)
    text = request.POST.get("text", "").strip()
    if not text:
        messages.error(request, _("Комментарий не может быть пустым."))
    elif len(text) > MAX_COMMENT_LENGTH:
        messages.error(request, _("Комментарий слишком длинный."))
    else:
        GameComment.objects.create(game=game, user=request.user, text=text)
        messages.success(request, _("Комментарий добавлен."))
    return redirect("game_detail", game_id=game.id)


@login_required
@require_POST
def game_comment_delete(request, comment_id):
    """Удалить комментарий может автор или организатор."""
    comment = get_object_or_404(GameComment, id=comment_id)
    game_id = comment.game_id
    if comment.user_id != request.user.id and not request.user.has_perm("main.can_add_game"):
        raise PermissionDenied
    comment.delete()
    messages.success(request, _("Комментарий удалён."))
    return redirect("game_detail", game_id=game_id)


@login_required
@require_POST
def game_rate(request, game_id):
    game = get_object_or_404(AirsoftGame, id=game_id)
    if not _can_rate(request.user, game):
        messages.error(request, _("Оценить игру могут игроки, которые на ней были."))
        return redirect("game_detail", game_id=game.id)
    value = _to_int(request.POST.get("value"))
    if value is None or not 1 <= value <= 5:
        messages.error(request, _("Оценка должна быть от 1 до 5."))
    else:
        GameRating.objects.update_or_create(
            game=game, user=request.user, defaults={"value": value}
        )
        messages.success(request, _("Спасибо за оценку!"))
    return redirect("game_detail", game_id=game.id)


# =============================================
# ФОТО С ИГРЫ
# =============================================

PHOTO_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
PHOTO_MAX_SIZE = 1600
PHOTO_MAX_BYTES = 10 * 1024 * 1024
PHOTOS_PER_USER = 20


def _can_upload_photo(user, game):
    """Загружать фото могут организаторы и отмеченные как пришедшие игроки."""
    if not user.is_authenticated:
        return False
    if user.has_perm("main.can_add_game"):
        return True
    return _can_rate(user, game)


def _prepare_photo(uploaded):
    """Проверяет картинку, уменьшает её и убирает метаданные (EXIF, геоданные).

    Возвращает ContentFile или None, если файл не подходит.
    """
    from django.core.files.base import ContentFile
    from PIL import Image, ImageOps

    if uploaded.size > PHOTO_MAX_BYTES:
        return None
    try:
        with Image.open(uploaded) as probe:
            probe.verify()
        uploaded.seek(0)
        image = Image.open(uploaded)
        file_format = image.format
        if file_format not in PHOTO_FORMATS:
            return None
        image = ImageOps.exif_transpose(image)
        image.thumbnail((PHOTO_MAX_SIZE, PHOTO_MAX_SIZE))
        if file_format == "JPEG" and image.mode != "RGB":
            image = image.convert("RGB")
        buffer = io.BytesIO()
        options = {"quality": 85} if file_format in ("JPEG", "WEBP") else {}
        image.save(buffer, format=file_format, **options)
    except Exception:  # broken or unsupported file
        return None
    name = "%s.%s" % (uuid.uuid4().hex, PHOTO_FORMATS[file_format])
    return ContentFile(buffer.getvalue(), name=name)


@login_required
@require_POST
def game_photo_add(request, game_id):
    game = get_object_or_404(AirsoftGame, id=game_id)
    if not _can_upload_photo(request.user, game):
        raise PermissionDenied
    if game.photos.filter(uploaded_by=request.user).count() >= PHOTOS_PER_USER:
        messages.error(request, _("Достигнут лимит фотографий для этой игры."))
        return redirect("game_detail", game_id=game.id)
    uploaded = request.FILES.get("image")
    content = _prepare_photo(uploaded) if uploaded else None
    if content is None:
        messages.error(request, _("Загрузите картинку JPEG, PNG или WebP размером до 10 МБ."))
    else:
        GamePhoto.objects.create(
            game=game,
            uploaded_by=request.user,
            image=content,
            caption=request.POST.get("caption", "").strip()[:140],
        )
        messages.success(request, _("Фото добавлено."))
    return redirect("game_detail", game_id=game.id)


@login_required
@require_POST
def game_photo_delete(request, photo_id):
    photo = get_object_or_404(GamePhoto, id=photo_id)
    game_id = photo.game_id
    if photo.uploaded_by_id != request.user.id and not request.user.has_perm("main.can_add_game"):
        raise PermissionDenied
    photo.delete()
    messages.success(request, _("Фото удалено."))
    return redirect("game_detail", game_id=game_id)


# =============================================
# СНАРЯЖЕНИЕ ИГРОКА И ЗАМЕРЫ ХРОНОГРАФА
# =============================================

GEAR_PER_USER = 30
FPS_TO_MS = Decimal("0.3048")


def _to_decimal(value):
    try:
        number = Decimal(str(value).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() else None


def _handle_gear_action(request):
    action = request.POST.get("action")
    mine = PlayerGear.objects.filter(owner=request.user)

    if action == "add_gear":
        name = request.POST.get("name", "").strip()[:100]
        kind = request.POST.get("kind", "")
        if not name:
            messages.error(request, _("Укажите название."))
        elif kind not in dict(PlayerGear.KIND_CHOICES):
            messages.error(request, _("Выберите тип оружия."))
        elif mine.count() >= GEAR_PER_USER:
            messages.error(request, _("Достигнут лимит снаряжения."))
        else:
            PlayerGear.objects.create(
                owner=request.user, name=name, kind=kind,
                notes=request.POST.get("notes", "").strip()[:200],
            )
            messages.success(request, _("Оружие добавлено."))

    elif action == "delete_gear":
        item = mine.filter(pk=_to_int(request.POST.get("gear_id"))).first()
        if item:
            item.delete()
            messages.success(request, _("Оружие удалено."))

    elif action == "add_measurement":
        item = mine.filter(pk=_to_int(request.POST.get("gear_id"))).first()
        velocity = _to_decimal(request.POST.get("velocity"))
        weight = _to_decimal(request.POST.get("weight"))
        if item is None:
            return
        if request.POST.get("unit") == "fps" and velocity is not None:
            velocity = velocity * FPS_TO_MS
        if velocity is None or not Decimal("1") <= velocity <= Decimal("400"):
            messages.error(request, _("Скорость должна быть от 1 до 400 м/с."))
        elif weight is None or not Decimal("0.05") <= weight <= Decimal("2"):
            messages.error(request, _("Вес шара должен быть от 0,05 до 2 г."))
        else:
            measured_at = timezone.localdate()
            raw_date = request.POST.get("measured_at", "")
            if raw_date:
                try:
                    measured_at = date.fromisoformat(raw_date)
                except ValueError:
                    messages.error(request, _("Некорректная дата."))
                    return
                if measured_at > timezone.localdate():
                    messages.error(request, _("Дата замера не может быть в будущем."))
                    return
            ChronoMeasurement.objects.create(
                gear=item,
                velocity_ms=velocity.quantize(Decimal("0.1")),
                bb_weight_g=weight.quantize(Decimal("0.01")),
                measured_at=measured_at,
                note=request.POST.get("note", "").strip()[:100],
            )
            messages.success(request, _("Замер добавлен."))

    elif action == "delete_measurement":
        ChronoMeasurement.objects.filter(
            pk=_to_int(request.POST.get("measurement_id")), gear__owner=request.user
        ).delete()
        messages.success(request, _("Замер удалён."))


@login_required
def gear(request):
    """Страница «Моё снаряжение»: оружие и замеры хронографа."""
    if request.method == "POST":
        _handle_gear_action(request)
        return redirect("gear")
    items = PlayerGear.objects.filter(owner=request.user).prefetch_related("measurements")
    return render(
        request,
        "catalog/gear.html",
        {
            "items": items,
            "kinds": PlayerGear.KIND_CHOICES,
            "today": timezone.localdate(),
        },
    )


# =============================================
# PWA: МАНИФЕСТ, SERVICE WORKER, ОФЛАЙН-СТРАНИЦА
# =============================================

@require_safe
def pwa_manifest(request):
    """Web app manifest: lets the site be installed on a phone or desktop."""
    from django.templatetags.static import static

    def icon(name, size, purpose="any"):
        return {
            "src": static("main/pwa/" + name),
            "sizes": "%dx%d" % (size, size),
            "type": "image/png",
            "purpose": purpose,
        }

    data = {
        "name": "Strike Zone",
        "short_name": "Strike Zone",
        "description": _("Страйкбольные игры: расписание, регистрация, команды"),
        "id": "/",
        "start_url": reverse("home"),
        "scope": "/",
        "display": "standalone",
        "background_color": "#212529",
        "theme_color": "#212529",
        "lang": request.LANGUAGE_CODE,
        "icons": [
            icon("icon-192.png", 192),
            icon("icon-512.png", 512),
            icon("icon-maskable-512.png", 512, "maskable"),
        ],
    }
    response = JsonResponse(data, json_dumps_params={"ensure_ascii": False})
    response["Content-Type"] = "application/manifest+json"
    return response


@require_safe
def service_worker(request):
    """Service worker is served from the site root so that its scope is the whole site."""
    from django.contrib.staticfiles import finders

    path = finders.find("main/pwa/sw.js")
    if not path:
        raise Http404
    with open(path, encoding="utf-8") as handle:
        content = handle.read()
    response = HttpResponse(content, content_type="application/javascript; charset=utf-8")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache"
    return response


@require_safe
def offline(request):
    """Page that the service worker shows when there is no connection."""
    return render(request, "offline.html")


# =============================================
# КОМАНДЫ НА ИГРЕ
# =============================================

def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _handle_team_action(request, game):
    """Одно действие организатора на странице команд (POST)."""
    action = request.POST.get("action", "")
    teams = list(game.teams.all())
    confirmed = list(game.confirmed_registrations())

    def assign(registration, team_id):
        if registration.team_id != team_id:
            GameRegistration.objects.filter(pk=registration.pk).update(team_id=team_id)

    if action == "create_defaults":
        for name, color in ((_("Красные"), "red"), (_("Синие"), "blue")):
            GameTeam.objects.get_or_create(game=game, name=name, defaults={"color": color})
        messages.success(request, _("Команды созданы."))

    elif action == "add_team":
        name = request.POST.get("name", "").strip()[:50]
        color = request.POST.get("color", "")
        if not name:
            messages.error(request, _("Введите название команды."))
        elif color not in dict(GameTeam.COLOR_CHOICES):
            messages.error(request, _("Выберите цвет команды."))
        elif game.teams.filter(name__iexact=name).exists():
            messages.error(request, _("Команда с таким названием уже есть."))
        else:
            GameTeam.objects.create(game=game, name=name, color=color)
            messages.success(request, _("Команда добавлена."))

    elif action == "delete_team":
        team = game.teams.filter(pk=_to_int(request.POST.get("team_id"))).first()
        if team:
            team.delete()  # участники остаются без команды
            messages.success(request, _("Команда удалена."))

    elif action == "assign":
        valid = {str(team.id): team.id for team in teams}
        for registration in confirmed:
            value = request.POST.get("team_%s" % registration.id)
            if value == "":
                assign(registration, None)
            elif value in valid:
                assign(registration, valid[value])
        messages.success(request, _("Распределение сохранено."))

    elif action == "shuffle":
        if not teams:
            messages.error(request, _("Сначала создайте команды."))
        else:
            sizes = {team.id: 0 for team in teams}
            random.shuffle(confirmed)
            for registration in confirmed:
                team_id = min(sizes, key=lambda key: sizes[key])
                sizes[team_id] += 1
                assign(registration, team_id)
            messages.success(request, _("Участники распределены случайным образом."))

    elif action == "clear":
        GameRegistration.objects.filter(game=game).update(team=None)
        messages.success(request, _("Распределение очищено."))

    elif action == "publish":
        if not game.teams_published:
            AirsoftGame.objects.filter(pk=game.pk).update(teams_published=True)
            transaction.on_commit(lambda: user_notifications.notify_teams_published(game))
        messages.success(request, _("Команды опубликованы: игроки их видят."))

    elif action == "unpublish":
        AirsoftGame.objects.filter(pk=game.pk).update(teams_published=False)
        messages.success(request, _("Команды скрыты от игроков."))


@login_required
@permission_required("main.can_add_game", raise_exception=True)
def game_teams(request, game_id):
    """Организатор делит подтверждённых участников на команды."""
    game = get_object_or_404(AirsoftGame, id=game_id)
    if request.method == "POST":
        _handle_team_action(request, game)
        return redirect("game_teams", game_id=game.id)

    participants = list(
        game.confirmed_registrations().select_related("team").order_by("last_name", "first_name")
    )
    teams = list(game.teams.all())
    counts = {team.id: 0 for team in teams}
    for participant in participants:
        if participant.team_id in counts:
            counts[participant.team_id] += 1
    return render(
        request,
        "catalog/game_teams.html",
        {
            "game": game,
            "teams": [{"team": team, "count": counts[team.id]} for team in teams],
            "participants": participants,
            "unassigned": sum(1 for p in participants if p.team_id is None),
            "colors": GameTeam.COLOR_CHOICES,
        },
    )
