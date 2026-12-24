# Сервис оценки стоимости квартир

[Портфолио автора](https://github.com/matevosovp) · [Другие ML-проекты](https://github.com/matevosovp/matevosovp/blob/main/projects/README.md)

[![Service checks](https://github.com/matevosovp/real-estate-price-api/actions/workflows/service-checks.yml/badge.svg)](https://github.com/matevosovp/real-estate-price-api/actions/workflows/service-checks.yml)

[1. Данные и базовая модель](https://github.com/matevosovp/Airflow-project) · [2. Эксперименты в MLflow](https://github.com/matevosovp/Mlflow-project) · [3. API](https://github.com/matevosovp/real-estate-price-api) · [Дашборд Grafana](https://github.com/matevosovp/real-estate-price-api/blob/main/dashboard.jpg)

Сервис принимает 29 признаков квартиры и возвращает прогноз стоимости. FastAPI проверяет входные данные. Prometheus собирает метрики запросов, а Grafana показывает задержки и ошибки.

В локальном замере сервис успешно обработал **100 из 100 запросов**. Медианное время ответа составило 2,38 мс, p95 составил 3,35 мс. [Условия замера](#проверка-времени-ответа).

## Архитектура

```text
Client
  │ POST /predict
  ▼
FastAPI + Pydantic validation
  │
  ▼
Serialized regression model
  │
  ├── prediction response
  └── Prometheus metrics ──► Prometheus ──► Grafana dashboard
```

## API

| Метод | Endpoint | Назначение |
|---|---|---|
| `GET` | `/` | навигационный ответ |
| `GET` | `/service-status` | readiness и информация о model artifact |
| `POST` | `/predict` | предсказание стоимости объекта |
| `GET` | `/metrics` | Prometheus-compatible метрики |
| `GET` | `/docs` | Swagger UI |

В `POST /predict` передаются `user_id` и словарь числовых признаков. Если пропущен обязательный признак, передан лишний ключ или значение нельзя привести к конечному числу, сервис возвращает HTTP 422.

### Пример запроса

После запуска через Docker Compose выполните из корня репозитория

```bash
curl --fail -H "Content-Type: application/json" --data-binary @examples/request.json http://127.0.0.1:8002/predict
```

Для [этого запроса](examples/request.json) модель `Sprint2_cb.pkl` вернула [ответ](examples/response.json)

```json
{"user_id": 1, "prediction": 18429776.981288545}
```

## Проверка времени ответа

[Локальный замер](examples/benchmark.json) проводился в Windows 11 на Intel Core i7-13700K с 32 ГБ памяти. Uvicorn работал в одном процессе без Docker. Клиент отправил 10 запросов для прогрева и ещё 100 последовательно без пауз через одно HTTP-соединение. Измерялось время на стороне клиента. Под параллельной нагрузкой задержки могут отличаться.

| Успешные запросы | Среднее | p50 | p95 |
|---:|---:|---:|---:|
| 100 из 100 | 2,52 мс | 2,38 мс | 3,35 мс |

Для повторения запустите [локальный сервис](Instructions.md#1-локальный-fastapi) на порту 8000 и выполните из корня в том же окружении

```bash
python services/load_test.py --url http://127.0.0.1:8000/predict --requests 100 --warmup 10 --delay 0
```

## Быстрый старт

Требуются Docker и Docker Compose.

```bash
git clone https://github.com/matevosovp/real-estate-price-api.git
cd real-estate-price-api/services

cp .env.example .env
# обязательно замените GRAFANA_PASS

docker compose up --build -d
docker compose ps
```

После запуска:

- API: `http://127.0.0.1:8002`
- Swagger: `http://127.0.0.1:8002/docs`
- Prometheus: `http://127.0.0.1:9090`
- Grafana: `http://127.0.0.1:3000`

Проверка:

```bash
curl --fail http://127.0.0.1:8002/service-status
python load_test.py --requests 10 --delay 0.25
```

Подробные варианты локального, Docker- и Compose-запуска описаны в [Instructions.md](Instructions.md).

## Наблюдаемость

Сервис разделяет метрики по слоям:

- `http_requests_total` и `http_request_duration_seconds` - HTTP-контур;
- `predict_latency_seconds` - чистое время model inference;
- `model_predictions_total` - успешные предсказания;
- `process_cpu_seconds_total` и `process_resident_memory_bytes` - runtime process.

Dashboard показывает CPU rate, p95 latency, error rate, RPS и суммарное число запросов. PromQL-запросы, интерпретация и рекомендуемые алерты описаны в [Monitoring.md](Monitoring.md).

![Grafana dashboard](dashboard.jpg)

## Безопасность и конфигурация

- `services/.env` больше не хранится в Git;
- безопасный шаблон находится в [`services/.env.example`](services/.env.example);
- Grafana не запускается с публичным паролем по умолчанию;
- сервис и observability ports привязаны к `127.0.0.1`;
- приложение запускается внутри контейнера от непривилегированного пользователя;
- подробности внутренних исключений пишутся в server log, но не возвращаются клиенту;
- Docker build context исключает секреты и runtime-файлы через `.dockerignore`.

Для внешнего deployment дополнительно необходимы reverse proxy, TLS, аутентификация, secret manager и сетевые политики.

## Структура репозитория

```text
.
├── services/
│   ├── ml_service/
│   │   ├── main.py                 # FastAPI и inference
│   │   ├── config.py               # feature contract и environment config
│   │   └── requirements.txt        # минимальные pinned runtime dependencies
│   ├── models/                     # сериализованная модель
│   ├── prometheus/prometheus.yml
│   ├── grafana/provisioning/       # datasource и dashboard provider
│   ├── Dockerfile_ml_service
│   ├── docker-compose.yaml
│   ├── load_test.py
│   └── .env.example
├── dashboard.json
├── dashboard.jpg
├── Instructions.md
└── Monitoring.md
```

## Автоматические проверки

GitHub Actions проверяет форматы запроса и ответа, обработку некорректных признаков и исключение прогрева из метрик. Тесты используют подмену модели. Реальный пример выше получен отдельным HTTP-запросом.

```bash
PYTHONPATH=services python -m unittest discover -s tests
```

## Ограничения

Модель поставляется вместе с сервисом. Версия из MLflow с 33 признаками требует адаптации входной схемы. Метрики качества из MLflow к этому файлу модели не относятся.

Конфигурация рассчитана на локальный запуск. В сервисе нет аутентификации, ограничения частоты запросов и мониторинга качества прогнозов на новых данных.
