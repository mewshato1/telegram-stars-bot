# ⭐ Telegram Stars & Premium Bot

Бот для продажи Telegram Stars и Premium подписок по выгодным ценам через Fragment API.

## Архитектура

```
Пользователь → Telegram Bot → Оплата (СБП/Крипто)
                                    ↓
                            Админ подтверждает
                                    ↓
                            Fragment API → Stars/Premium → Получатель
```

## Структура проекта

```
stars-bot/
├── bot.py                  # Точка входа
├── .env.example            # Шаблон конфигурации
├── requirements.txt        # Зависимости
├── config/
│   ├── __init__.py
│   └── settings.py         # Конфигурация из .env
├── database/
│   ├── __init__.py
│   └── db.py               # SQLite: пользователи и заказы
├── handlers/
│   ├── __init__.py
│   ├── keyboards.py        # Inline-клавиатуры
│   ├── user.py             # Пользовательские хэндлеры
│   └── admin.py            # Админские хэндлеры
├── services/
│   ├── __init__.py
│   ├── fragment.py         # Fragment API клиент
│   └── orders.py           # Обработка заказов
└── middlewares/
    └── __init__.py
```

## Быстрый старт

### 1. Подготовка

```bash
# Клонируйте / скопируйте проект
cd stars-bot

# Создайте виртуальное окружение
python -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate   # Windows

# Установите зависимости
pip install -r requirements.txt
```

### 2. Конфигурация

```bash
cp .env.example .env
```

Заполните `.env`:

- **BOT_TOKEN** — получите у @BotFather
- **FRAGMENT_COOKIES** — cookies вашей сессии Fragment.com (через Cookie Editor)
- **FRAGMENT_SEED** — seed-фраза TON-кошелька (24 слова)
- **FRAGMENT_HASH** — hash аккаунта Fragment (извлекается автоматически или вручную)
- **ADMIN_IDS** — Telegram ID администраторов через запятую

### 3. Настройка Fragment

1. Зайдите на [fragment.com](https://fragment.com)
2. Авторизуйтесь через Telegram
3. Подключите TON-кошелёк (v4r2)
4. Пройдите KYC-верификацию
5. Установите расширение [Cookie Editor](https://chromewebstore.google.com/detail/cookie-editor/hlkenndednhfkekhgcdicdfddnkalmdm)
6. Откройте fragment.com → Cookie Editor → Export (Header String)
7. Вставьте полученную строку в `FRAGMENT_COOKIES`

### 4. Запуск

```bash
python bot.py
```

## Команды бота

### Для пользователей
- `/start` — Главное меню

### Для администраторов
- `/stats` — Статистика бота
- `/pending` — Список ожидающих заказов

## Поток заказа

1. Пользователь выбирает Stars или Premium
2. Указывает количество / срок
3. Вводит username получателя
4. Выбирает способ оплаты (СБП или крипто)
5. Переводит средства и нажимает «Я оплатил»
6. Админ получает уведомление и проверяет поступление
7. Админ подтверждает → бот покупает через Fragment → доставляет получателю
8. Пользователь получает уведомление о выполнении

## Что нужно доработать под себя

- [ ] Указать свои реквизиты СБП в `handlers/user.py` (функция `pay_sbp`)
- [ ] Указать адрес TON-кошелька в `handlers/user.py` (функция `pay_crypto`)
- [ ] Настроить цены в `.env`
- [ ] Опционально: интегрировать CryptoBot API для автоматических крипто-платежей
- [ ] Опционально: добавить автоматическую проверку оплаты по СБП (через банковский API)

## Безопасность

⚠️ **Seed-фраза** — это доступ к вашему кошельку. Храните `.env` в безопасности.

⚠️ **Fragment cookies** имеют срок жизни. При ошибках авторизации обновите их.
