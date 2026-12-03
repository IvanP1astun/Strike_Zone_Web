# Используем официальный образ Python
FROM python:3.11-slim

# Устанавливаем рабочую директорию
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Устанавливаем системные зависимости
# (apt-get upgrade подтягивает исправления безопасности системных библиотек базового образа)
RUN apt-get update && apt-get upgrade -y && apt-get install -y \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Копируем файлы зависимостей
COPY requirements.txt .

# Устанавливаем Python-зависимости
RUN pip install --no-cache-dir -r requirements.txt \
    # setuptools и wheel нужны только для сборки пакетов, а не для работы приложения;
    # без них в образе нет их уязвимых вложенных библиотек
    && pip uninstall -y setuptools wheel

# Непривилегированный пользователь, от имени которого работает приложение
RUN useradd --system --uid 10001 --user-group --no-create-home app

# Копируем весь проект
COPY . .

# Создаем папки для статики, медиа и логов
RUN mkdir -p /app/staticfiles /app/media /app/logs

# Собираем статику (SECRET_KEY нужен только для запуска Django на этапе сборки,
# в образ он не попадает; реальный ключ передаётся при запуске контейнера)
RUN SECRET_KEY=build-time-placeholder python manage.py collectstatic --noinput

# Точка входа исправляет владельца примонтированных папок и снижает привилегии до app
RUN chmod +x /app/docker-entrypoint.sh \
    && chown -R app:app /app/staticfiles /app/media /app/logs

# Открываем порт
EXPOSE 8000

ENTRYPOINT ["/app/docker-entrypoint.sh"]

# Запускаем приложение с Gunicorn
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "strikezoneweb.wsgi:application"]