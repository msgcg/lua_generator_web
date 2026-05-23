# Настройка логирования

## Уровни логирования

Проект поддерживает гибкую настройку уровня логирования через переменную окружения `LOG_LEVEL`.

### Доступные уровни

| Уровень | Описание | Когда использовать |
|---------|----------|-------------------|
| `DEBUG` | Полные логи с деталями | Локальная разработка |
| `INFO` | Основная информация | Тестирование, staging |
| `WARNING` | Только предупреждения и ошибки | Production |
| `ERROR` | Только ошибки | Production (минимальные логи) |
| `CRITICAL` | Только критические ошибки | Production (только важное) |

## Настройка для разных окружений

### Локальная разработка (.env)

```env
DEBUG=True
LOG_LEVEL=DEBUG
```

**Результат:**
- Подробные логи с временем, модулем и сообщением
- Логи Django ORM, запросов, generator
- Формат: `[DEBUG] 2026-03-30 14:30:15 views_ide some_function message`

### Production (.env)

```env
DEBUG=False
LOG_LEVEL=WARNING
ALLOWED_HOSTS=yourdomain.com
```

**Результат:**
- Только предупреждения и ошибки
- Краткий формат логов
- Формат: `[WARNING] message`
- Логи Django ORM отключены (только WARNING+)

## Примеры конфигурации

### Development (максимум информации)

```env
DEBUG=True
LOG_LEVEL=DEBUG
```

### Staging (баланс)

```env
DEBUG=False
LOG_LEVEL=INFO
```

### Production (минимум логов)

```env
DEBUG=False
LOG_LEVEL=ERROR
```

### Production с ошибками

```env
DEBUG=False
LOG_LEVEL=WARNING
```

## Автоматические настройки

При `DEBUG=True` по умолчанию устанавливается `LOG_LEVEL=DEBUG`.

При `DEBUG=False` по умолчанию устанавливается `LOG_LEVEL=WARNING`.

Вы можете переопределить это в `.env`:

```env
DEBUG=False
LOG_LEVEL=INFO  # Явно указываем уровень
```

## Логгеры проекта

| Логгер | Описание | Уровень по умолчанию |
|--------|----------|---------------------|
| `root` | Корневой логгер | `LOG_LEVEL` |
| `generator` | Логгер приложения | `LOG_LEVEL` |
| `django` | Логгер Django | `INFO` (dev) / `WARNING` (prod) |
| `django.request` | HTTP запросы | `ERROR` |
| `django.server` | Django server | `ERROR` (prod) |
| `django.db.backends` | SQL запросы | `DEBUG` (dev) / `WARNING` (prod) |

## Примеры логов

### DEBUG уровень
```
[DEBUG] 2026-03-30 14:30:15,123 views_ide create_file Создаем файл: test.lua
[DEBUG] 2026-03-30 14:30:15,125 models Chat created with id: abc123
[INFO] 2026-03-30 14:30:15,130 views_ide create_file Файл создан: test.lua
```

### WARNING уровень
```
[WARNING] Файл не найден: missing.lua
[ERROR] Ошибка удаления: Permission denied
```

### ERROR уровень
```
[ERROR] Ошибка удаления: Permission denied
[CRITICAL] Database connection failed
```

## Рекомендации

1. **Разработка**: Используйте `DEBUG` для отладки
2. **Тестирование**: Используйте `INFO` для проверки функциональности
3. **Production**: Используйте `WARNING` или `ERROR` для экономии ресурсов
4. **High-load Production**: Используйте `ERROR` для минимизации накладных расходов

## Изменение уровня без перезапуска

Для изменения уровня логирования без перезапуска сервера:

1. Измените `LOG_LEVEL` в `.env`
2. Перезапустите Django сервер:
   ```bash
   python manage.py runserver
   ```

Для production с gunicorn/uwsgi потребуется перезапуск сервиса.
