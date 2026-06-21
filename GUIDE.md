# Stars Bot — Полный гайд

## 1. Структура проекта

```
stars-bot/
├── bot.py                  ← Точка входа. Запускает бота, стартует все фоновые задачи
├── .env                    ← Секреты и настройки (создаёте из .env.example)
├── config/settings.py      ← Читает .env → создаёт объект Config
├── database/db.py          ← Все таблицы, все SQL-запросы
├── i18n/__init__.py        ← Переводы ru/en
├── middlewares/__init__.py  ← Автоопределение языка + защита от ошибок Telegram
│
├── handlers/               ← Обработчики кнопок и сообщений
│   ├── user.py             ← Всё что видит пользователь (покупка, профиль, пополнение)
│   ├── admin.py            ← Админ-панель (/admin)
│   ├── referral.py         ← Реферальная система
│   ├── keyboards.py        ← Все кнопки (inline keyboards)
│   └── menu_helper.py      ← Отправка сообщений с фото
│
└── services/               ← Бизнес-логика и интеграции
    ├── fragment.py          ← Покупка Stars/Premium через Fragment (TON)
    ├── orders.py            ← Обработка заказов + начисление рефералам
    ├── rates.py             ← Курсы USD/RUB, TON/USD (обновляются каждые 5 мин)
    ├── gifts.py             ← Каталог подарков из Telegram API
    ├── cryptopay.py         ← Создание инвойсов CryptoBot
    ├── webhook.py           ← Приём уведомлений от CryptoBot (webhook)
    ├── yoomoney.py          ← Приём уведомлений от ЮMoney (webhook)
    ├── tonconnect.py        ← Подключение TON-кошелька + верификация платежей
    ├── cookies.py           ← Автообновление cookies Fragment (Playwright)
    ├── stars_monitor.py     ← Мониторинг баланса Stars бота
    ├── ton_monitor.py       ← Мониторинг баланса TON кошелька
    ├── antifraud.py         ← Антифрод (лимиты, ограничения)
    ├── broadcast.py         ← Рассылка сообщений всем пользователям
    ├── backup.py            ← Автобэкап БД в Telegram
    └── dashboard.py         ← Веб-дашборд + REST API
```

---

## 2. База данных (SQLite)

БД создаётся автоматически при первом запуске. Файл: `database/bot.db`

### Таблица `users` — пользователи

| Поле | Тип | Описание |
|------|-----|----------|
| user_id | INTEGER PK | Telegram user ID |
| username | TEXT | @username (может быть NULL) |
| first_name | TEXT | Имя в Telegram |
| referred_by | INTEGER | ID пригласившего (NULL если пришёл сам) |
| balance | REAL | Баланс в USD |
| referral_balance | REAL | Реферальный баланс в USD |
| total_referral_earned | REAL | Всего заработано с рефералов |
| total_stars_bought | INTEGER | Сколько Stars купил |
| total_stars_usd | REAL | На сколько USD купил Stars |
| total_stars_rub | REAL | На сколько RUB купил Stars |
| total_premium_months | INTEGER | Сколько месяцев Premium купил |
| total_premium_usd | REAL | На сколько USD купил Premium |
| total_premium_rub | REAL | На сколько RUB |
| total_topup_usd | REAL | Всего пополнил на $ |
| total_orders | INTEGER | Кол-во заказов |
| total_spent | REAL | Общая сумма в RUB |
| lang | TEXT | Язык: "ru" или "en" |
| wallet | TEXT | TON-кошелёк (NULL если не привязан) |
| registered_at | TEXT | Дата регистрации |

**Что вставлять:** Ничего вручную — пользователи создаются автоматически при /start.

### Таблица `orders` — заказы

| Поле | Тип | Описание |
|------|-----|----------|
| id | INTEGER PK | Номер заказа |
| user_id | INTEGER | Кто заказал |
| order_type | TEXT | "stars" или "premium" |
| target_username | TEXT | Кому отправлять (@username) |
| amount | INTEGER | Кол-во Stars (для type=stars) |
| duration_months | INTEGER | Месяцев (для type=premium: 3/6/12) |
| price_rub | REAL | Цена в рублях |
| price_usd | REAL | Цена в долларах |
| status | TEXT | pending → paid → processing → completed/failed |
| payment_method | TEXT | Способ оплаты |
| payment_id | TEXT | ID платежа (invoice CryptoBot и т.д.) |
| fragment_tx_id | TEXT | ID транзакции Fragment |
| gift_id | TEXT | ID подарка (для gift заказов) |
| error_message | TEXT | Текст ошибки (если failed) |
| created_at | TEXT | Дата создания |
| updated_at | TEXT | Дата обновления |

**Жизненный цикл заказа:**
1. `pending` — создан, ждёт подтверждения
2. `paid` — деньги списаны с баланса
3. `processing` — отправлено в Fragment
4. `completed` — Stars/Premium доставлены
5. `failed` — ошибка, деньги возвращены

### Таблица `deposits` — пополнения баланса

| Поле | Тип | Описание |
|------|-----|----------|
| id | INTEGER PK | Номер пополнения |
| user_id | INTEGER | Кто пополняет |
| amount_usd | REAL | Сумма в USD |
| method | TEXT | "yoomoney", "crypto", "ton" |
| payment_id | TEXT | ID инвойса CryptoBot / label ЮMoney |
| status | TEXT | pending / completed / cancelled / expired |
| created_at | TEXT | Дата |

### Таблица `referral_earnings` — реферальные начисления

| Поле | Тип | Описание |
|------|-----|----------|
| id | INTEGER PK | |
| user_id | INTEGER | Кому начислено (реферер) |
| from_order_id | INTEGER | За какой заказ |
| amount | REAL | Сумма в USD |
| created_at | TEXT | |

**Как работают рефералы:**
- Пользователь A приглашает B по ссылке `t.me/bot?start=ref_<A_ID>`
- B покупает Stars на $10
- A получает 50% от прибыли (не от суммы!)
- Если A был приглашён C → C получает 2%
- Если C был приглашён D → D получает 1%

### Таблица `favorites` — избранные получатели

| Поле | Тип | Описание |
|------|-----|----------|
| id | INTEGER PK | |
| user_id | INTEGER | Чей список |
| username | TEXT | @username получателя |
| label | TEXT | Метка (необязательно) |

### Таблица `bot_settings` — настройки бота

| Поле | Тип | Описание |
|------|-----|----------|
| key | TEXT PK | Ключ настройки |
| value | TEXT | Значение |

**Используемые ключи:**
- `photo_main_menu` — file_id фото для главного меню
- `photo_buy_stars` — file_id фото для экрана покупки Stars
- `photo_<screen>` — file_id для любого экрана
- `bot_stars_balance` — текущий баланс Stars бота
- `ton_balance` — последний баланс TON кошелька
- `fragment_cookies` — cookies для Fragment API

### Таблица `antifraud_log` — лог антифрода

| Поле | Тип | Описание |
|------|-----|----------|
| id | INTEGER PK | |
| user_id | INTEGER | |
| action | TEXT | "order" / "deposit" / "withdraw" |
| blocked | INTEGER | 1 = заблокировано |
| reason | TEXT | Причина блокировки |
| created_at | TEXT | |

---

## 3. Настройка .env

### Обязательные

```env
BOT_TOKEN=123456:ABC...         # Токен от @BotFather
ADMIN_IDS=123456789              # Ваш Telegram ID (через запятую если несколько)
```

### Fragment API (для покупки Stars/Premium)

```env
FRAGMENT_COOKIES=stel_token=xxx; stel_ssid=yyy
FRAGMENT_SEED=word1 word2 word3 ... word24
FRAGMENT_HASH=abc123def456
```

**Как получить:**
1. Откройте fragment.com в Chrome
2. Залогиньтесь через Telegram
3. Установите расширение "Cookie Editor"
4. Экспортируйте cookies как "Header String" → `FRAGMENT_COOKIES`
5. `FRAGMENT_SEED` — 24 слова от TON-кошелька, привязанного к Fragment
6. `FRAGMENT_HASH` — хэш аккаунта из URL Fragment

**Или используйте автологин через Playwright:**
- Запустите бота → /admin → 🍪 Cookies → 🔐 Первый вход
- Бот откроет браузер, вы залогинитесь через QR → cookies сохранятся автоматически

### Ценообразование

```env
STAR_PRICE_USD=0.016          # Цена 1 Star для клиента в USD
PREMIUM_3M_USD=7.0            # Цена Premium 3 месяца
PREMIUM_6M_USD=12.0           # 6 месяцев
PREMIUM_12M_USD=20.0          # 12 месяцев
```

**Как рассчитать цену:**
- На Fragment 1 Star стоит ~0.013$ (в TON)
- Ваша наценка: 0.016 - 0.013 = 0.003$ за Star (23% маржа)
- При продаже 1000 Stars: прибыль ~3$

### Реферальная система

```env
REFERRAL_LVL1_PERCENT=50      # 50% прибыли → пригласившему
REFERRAL_LVL2_PERCENT=2       # 2% → тому кто пригласил пригласившего
REFERRAL_LVL3_PERCENT=1       # 1% → третий уровень
```

---

## 4. Оплата — 3 способа

### 4.1 ЮMoney (СБП / карта)

```env
YOOMONEY_WALLET=4100000000000000   # Номер кошелька ЮMoney
YOOMONEY_SECRET=xxx                 # Секрет уведомлений
YOOMONEY_WEBHOOK_PORT=8081          # Порт для webhook
```

**Настройка:**
1. Зарегистрируйтесь на yoomoney.ru
2. Получите номер кошелька
3. Перейдите: https://yoomoney.ru/transfer/myservices/http-notification
4. Укажите URL: `http://your-server:8081/yoomoney`
5. Скопируйте `notification_secret` → `YOOMONEY_SECRET`

**Как работает:**
- Пользователь вводит сумму → бот генерирует ссылку quickpay
- Пользователь оплачивает по СБП или картой
- ЮMoney отправляет POST на webhook → бот проверяет SHA-1 подпись
- Баланс зачисляется автоматически

### 4.2 CryptoBot (крипта)

```env
CRYPTOPAY_TOKEN=xxx                 # Токен из @CryptoBot → Crypto Pay → Create App
CRYPTOPAY_TESTNET=false             # true для тестов
CRYPTOBOT_WEBHOOK_PORT=8082         # 0 = поллинг вместо webhook
```

**Настройка:**
1. Откройте @CryptoBot в Telegram
2. Crypto Pay → Create App → скопируйте токен
3. Crypto Pay → My Apps → Webhooks → Enable
4. Укажите URL: `https://your-server:8082/webhook/cryptobot`

**Как работает:**
- Бот создаёт инвойс в USD через CryptoBot API
- Пользователь оплачивает в любой крипте (TON, USDT, BTC...)
- CryptoBot шлёт webhook → HMAC-SHA-256 верификация → баланс зачислен
- Если webhook не настроен (порт=0) — работает поллинг каждые 15 сек

### 4.3 TON Direct (прямой перевод)

```env
TON_MONITOR_WALLET=UQxxx...        # Ваш TON-кошелёк
TONCENTER_API_KEY=xxx               # Опционально (увеличивает лимит запросов)
```

**Как работает:**
- Пользователь вводит сумму → бот показывает адрес + memo `dep_N`
- Кнопка "Tonkeeper" открывает кошелёк с предзаполненной суммой
- Кнопка "Проверить" → бот ищет транзакцию через toncenter API
- Совпадение memo + сумма → баланс зачислен

---

## 5. Порты

| Порт | Сервис | Настройка |
|------|--------|-----------|
| 8080 | Веб-дашборд + REST API | DASHBOARD_PORT |
| 8081 | ЮMoney webhook | YOOMONEY_WEBHOOK_PORT |
| 8082 | CryptoBot webhook | CRYPTOBOT_WEBHOOK_PORT |

**Для production:** все 3 порта за nginx reverse proxy с HTTPS.

---

## 6. Потоки покупки

### Stars
```
Пользователь → ⭐ Звезды → вводит @username → вводит количество
→ подтверждение (2FA если >$50) → списание баланса
→ Fragment API buy_stars() → Stars отправлены получателю
```

### Premium
```
Пользователь → 👑 Премиум → вводит @username → выбирает срок (3/6/12 мес)
→ подтверждение → списание → Fragment API buy_premium()
```

### Подарки
```
Пользователь → 🎁 Подарки → каталог из getAvailableGifts()
→ выбирает подарок → @username → подтверждение
→ Bot API sendGift(gift_id, user_id) → подарок отправлен
```

### Telegram Ads
```
Пользователь → 📣 Ads → вводит @channel → количество Stars
→ подтверждение → Fragment отправляет Stars на канал
→ Пользователь заходит в настройки канала → Buy Ads
```

---

## 7. Быстрый старт

```bash
# 1. Клонируйте проект
cd stars-bot

# 2. Установите зависимости
pip install -r requirements.txt

# 3. Для автообновления cookies (опционально)
pip install playwright && playwright install chromium

# 4. Создайте .env
cp .env.example .env
# Отредактируйте .env — минимум: BOT_TOKEN + ADMIN_IDS

# 5. Запустите
python bot.py
```

**Минимальный .env для теста:**
```env
BOT_TOKEN=123:ABC
ADMIN_IDS=123456789
```

Бот запустится без Fragment, без оплаты — просто UI. Добавляйте интеграции по мере готовности.

---

## 8. Команды админа

`/admin` в боте открывает панель:

| Кнопка | Что делает |
|--------|-----------|
| 📊 Статистика | Пользователи, заказы, выручка |
| 🕐 Ожидающие заказы | Заказы в статусе pending |
| 💰 Баланс кошелька | TON баланс + Stars баланс |
| 💱 Курсы валют | USD/RUB, TON/USD |
| 📤 Заявки на вывод | Реферальные выводы |
| 🖼 Фото меню | Установка фото для экранов |
| 📢 Рассылка | Отправка сообщения всем |
| 🛡 Антифрод лог | Заблокированные действия |
| 💾 Бэкап БД | Скачать базу данных |
| 🍪 Cookies | Управление Fragment cookies |
| 🌐 Веб-дашборд | Ссылка на дашборд |
| 📡 REST API | Документация API |

---

## 9. REST API

Авторизация: `?token=DASHBOARD_SECRET` или `X-API-Key: DASHBOARD_SECRET`

| Метод | URL | Описание |
|-------|-----|----------|
| GET | /api/stats | Общая статистика |
| GET | /api/orders?limit=50 | Список заказов |
| GET | /api/users?limit=50 | Список пользователей |
| GET | /api/revenue?days=30 | Выручка по дням |
| GET | /api/cohorts | Когортный анализ |
| GET | /api/funnel | Воронка конверсии |
| POST | /api/orders/create | Создание заказа (для реселлеров) |

---

## 10. White-label

Чтобы запустить бота под своим брендом, измените в `.env`:

```env
BRAND_NAME=MyStarsShop
BRAND_CHANNEL=https://t.me/my_channel
BRAND_WELCOME=Добро пожаловать в MyStarsShop! Лучшие цены на Stars.
```

Всё остальное — тот же код, своя БД, свой бот.
