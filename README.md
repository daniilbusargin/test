# Voice Motivator — MVP

Телефонный голосовой ассистент-мотиватор в стиле Tony Robbins.  
Стек: **MTS Exolve → FastAPI → Yandex SpeechKit STT/TTS → YandexGPT**.

---

## Архитектура

```
Пользователь звонит
        │
        ▼
 МТС Exolve (Voice API)
        │  webhook POST /webhook/call
        ▼
 FastAPI backend
        ├── TTS (приветствие)  → Yandex SpeechKit
        └── record → callback POST /webhook/recording
                          │
                          ├── STT  → Yandex SpeechKit
                          ├── LLM  → YandexGPT
                          └── TTS  → Yandex SpeechKit
                                       │
                                 play audio URL + record  → Exolve
```

Диалог продолжается пока пользователь не завершит звонок (`/webhook/hangup`).  
Каждый разговор логируется в `logs/<call_id>.jsonl`.

---

## Структура проекта

```
.
├── app/
│   ├── main.py                  # FastAPI app, lifespan, /audio/{file} endpoint
│   ├── config.py                # Pydantic settings (читает .env)
│   ├── routers/
│   │   └── exolve.py            # Вебхуки Exolve: /call, /recording, /hangup
│   └── services/
│       ├── stt.py               # Yandex SpeechKit STT
│       ├── tts.py               # Yandex SpeechKit TTS
│       ├── llm.py               # YandexGPT
│       ├── session.py           # In-memory история диалога + системный промпт
│       ├── dialogue_logger.py   # Лог диалога в JSONL
│       └── audio_store.py       # Хранение TTS-аудио (локально или S3)
├── deploy/
│   ├── yc-serverless.sh         # Деплой в Yandex Serverless Containers
│   └── yc-vm.sh                 # Деплой на Yandex Cloud VM
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

---

## Быстрый старт (локально)

### 1. Получить API-ключи

| Сервис | Где взять |
|--------|-----------|
| Yandex API Key | [IAM → API keys](https://console.cloud.yandex.ru/iam) |
| Yandex Folder ID | URL консоли: `console.cloud.yandex.ru/folders/<FOLDER_ID>` |
| MTS Exolve | [Личный кабинет Exolve](https://lk.exolve.ru) → API |

Убедитесь, что для сервисного аккаунта включены роли:
- `ai.speechkit.user` — SpeechKit STT/TTS
- `ai.languageModels.user` — YandexGPT

### 2. Настроить окружение

```bash
cp .env.example .env
# Открыть .env и заполнить YANDEX_API_KEY, YANDEX_FOLDER_ID, PUBLIC_BASE_URL
```

### 3. Запустить

```bash
# Вариант A — напрямую
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Вариант B — Docker Compose
docker compose up --build
```

Проверить:
```bash
curl http://localhost:8000/health
# → {"status":"ok"}
```

### 4. Открыть публичный доступ (для Exolve)

Exolve должен достучаться до вашего backend. Локально используйте ngrok:

```bash
ngrok http 8000
# Скопируйте Forwarding URL, например: https://abc123.ngrok-free.app
```

В `.env` укажите:
```
PUBLIC_BASE_URL=https://abc123.ngrok-free.app
```

Перезапустите сервер.

### 5. Настроить МТС Exolve

1. Зайдите в [лк.exolve.ru](https://lk.exolve.ru).
2. Выберите купленный номер → **Настройки** → **Voice API / Webhook**.
3. Укажите URL входящего звонка:
   ```
   https://abc123.ngrok-free.app/webhook/call
   ```
4. Укажите URL завершения звонка:
   ```
   https://abc123.ngrok-free.app/webhook/hangup
   ```
5. Опционально: задайте секрет HMAC и укажите его в `EXOLVE_WEBHOOK_SECRET`.

6. Позвоните на тестовый номер — ассистент ответит!

---

## Переменные окружения

| Переменная | Обязательна | Описание |
|------------|-------------|----------|
| `YANDEX_API_KEY` | да* | API-ключ сервисного аккаунта Yandex Cloud |
| `YANDEX_IAM_TOKEN` | да* | IAM-токен (альтернатива API-ключу) |
| `YANDEX_FOLDER_ID` | да | ID каталога Yandex Cloud |
| `PUBLIC_BASE_URL` | да | Публичный URL backend (без `/` в конце) |
| `EXOLVE_API_KEY` | нет | Ключ Exolve (для исходящих звонков) |
| `EXOLVE_WEBHOOK_SECRET` | нет | HMAC-секрет для верификации вебхуков |
| `TTS_VOICE` | нет | Голос TTS: `alena`, `filipp`, `ermil`, `jane` (по умолч. `alena`) |
| `TTS_SPEED` | нет | Скорость речи 0.1–3.0 (по умолч. `1.1`) |
| `STT_LANGUAGE` | нет | Язык STT (по умолч. `ru-RU`) |
| `YANDEXGPT_MODEL_URI` | нет | URI модели GPT (по умолч. `yandexgpt/latest`) |
| `S3_BUCKET` | нет | Бакет YOS для хранения TTS-аудио |
| `AWS_ACCESS_KEY_ID` | нет | Ключ YOS (если S3_BUCKET задан) |
| `AWS_SECRET_ACCESS_KEY` | нет | Секрет YOS |
| `LOG_DIR` | нет | Директория логов (по умолч. `logs`) |
| `SESSION_TTL` | нет | Время жизни сессии в секундах (по умолч. 3600) |

*Нужно одно из двух: `YANDEX_API_KEY` или `YANDEX_IAM_TOKEN`.

---

## Деплой в Yandex Cloud

### Вариант A — Serverless Containers (рекомендуется)

Не нужно управлять VM; масштабируется автоматически.

```bash
export FOLDER_ID=b1g...
export REGISTRY_ID=crp...    # yc container registry list
export CONTAINER_NAME=voice-assistant

# Войти в Container Registry
docker login --username iam \
             --password $(yc iam create-token) \
             cr.yandex

bash deploy/yc-serverless.sh
```

После деплоя скрипт выведет публичный URL контейнера — укажите его в Exolve.

> **Важно:** Serverless Containers используют эфемерное хранилище.  
> Включите `S3_BUCKET` для хранения TTS-аудио в Yandex Object Storage,  
> иначе файлы будут недоступны после масштабирования.

### Вариант B — VM (проще для начала)

```bash
export VM_IP=<публичный IP вашей VM>
export SSH_KEY=~/.ssh/id_rsa

bash deploy/yc-vm.sh
```

Отредактируйте `/opt/voice-assistant/.env` на VM с реальными ключами,  
затем `docker compose restart`.

#### TLS для production

Для HTTPS (обязательно в production) установите nginx + certbot:

```bash
sudo apt install -y nginx certbot python3-certbot-nginx
sudo certbot --nginx -d your-domain.ru
```

nginx конфиг (`/etc/nginx/sites-available/voice-assistant`):
```nginx
server {
    listen 443 ssl;
    server_name your-domain.ru;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

---

## Логи диалогов

Каждый звонок пишется в `logs/<call_id>.jsonl`:

```json
{"ts":"2025-01-15T10:00:00Z","call_id":"abc-123","role":"assistant","text":"Привет! Я твой личный коуч..."}
{"ts":"2025-01-15T10:00:08Z","call_id":"abc-123","role":"user","text":"Не могу заставить себя начать проект"}
{"ts":"2025-01-15T10:00:12Z","call_id":"abc-123","role":"assistant","text":"Отличная тема! А что мешает прямо сейчас сделать самый маленький шаг?"}
```

---

## Формат вебхуков Exolve

### POST `/webhook/call` — входящий звонок

```json
{
  "callId": "call-uuid-123",
  "direction": "incoming",
  "callerNumber": "+79001234567"
}
```

Ответ backend:
```json
{
  "commands": [
    { "type": "play", "url": "https://your.domain/audio/abc.ogg" },
    { "type": "record", "maxDuration": 15, "silenceTimeout": 1.5,
      "callbackUrl": "https://your.domain/webhook/recording" }
  ]
}
```

### POST `/webhook/recording` — запись пользователя

```json
{
  "callId": "call-uuid-123",
  "recording": {
    "url": "https://exolve.ru/recording/abc.ogg",
    "mimeType": "audio/ogg"
  }
}
```

Ответ: аналогичен — play (ответ ассистента) + record (следующий ход).

### POST `/webhook/hangup` — завершение звонка

```json
{ "callId": "call-uuid-123" }
```

---

## Известные ограничения MVP

- Сессии хранятся **в памяти**: перезапуск сервера сбрасывает историю.
- TTS-файлы при локальном хранении **не удаляются** автоматически — добавьте cron.
- Latency одного хода: STT ~1с + LLM ~2–5с + TTS ~1с ≈ **4–7 секунд**.
- IAM-токен действует **12 часов** — используйте API-ключ для production.
