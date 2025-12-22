# API поиск по новостям

## Эндпоинт

GET `/v1/news/search`

## Параметры запроса

* q (string, optional) - поиск по тексту в заголовке и тексте статьи
* entity (string, optional) - поиск по названию сущности
* entity_type (string, optional) - фильтр по типу сущности: PER, ORG, LOC
* source (string, optional) - точное совпадение источника
* date_from (datetime, optional) - фильтр по дате публикации (от)
* date_to (datetime, optional) - фильтр по дате публикации (до)
* limit (int, default=20) - количество результатов (1-200)
* offset (int, default=0) - смещение для пагинации

## Формат ответа

```json
{
  "total": 3,
  "items": [
    {
      "id": 19,
      "source_name": "az.trend.az",
      "category_code": "policy",
      "url": "https://az.trend.az/azerbaijan/politics/4128581.html",
      "title": "Prezident İlham Əliyev: Azərbaycan-Keniya münasibətlərinin hazırkı inkişaf səviyyəsi məmnunluq doğurur",
      "text": "Полный текст статьи...",
      "published_at": "2025-12-11T09:05:00",
      "language": "az"
    }
  ]
}
```

## Примеры запросов

### Поиск по тексту

* Запрос: `GET /v1/news/search?q=Keniya&limit=3`
* Используемые поля: articles.title, articles.text
* Логика: регистронезависимый поиск подстроки в заголовке или тексте

### Поиск по сущности

* Запрос: `GET /v1/news/search?entity=Maliyyə%20Nazirliyi&limit=5`
* Используемые таблицы: articles, article_entities, entities
* Используемые поля: entities.name
* Логика: поиск подстроки в названии сущности через таблицу article_entities
* Примечание: работает только если сущности были извлечены через NER и сохранены в БД

### Поиск по типу сущности

* Запрос: `GET /v1/news/search?entity_type=LOC&limit=3`
* Используемые таблицы: articles, article_entities, entities
* Используемые поля: entities.entity_type
* Логика: фильтр по типу сущности (PER, ORG, LOC)
* Примечание: можно использовать отдельно или вместе с entity

### Поиск по сущности и типу

* Запрос: `GET /v1/news/search?entity=Keniya&entity_type=LOC&limit=3`
* Используемые таблицы: articles, article_entities, entities
* Используемые поля: entities.name, entities.entity_type
* Логика: поиск по названию сущности с фильтром по типу

### Поиск по источнику

* Запрос: `GET /v1/news/search?source=az.trend.az&limit=10`
* Используемые поля: articles.source_name
* Логика: точное совпадение с названием источника

### Поиск по дате

* Запрос: `GET /v1/news/search?date_from=2025-12-10&date_to=2025-12-11&limit=20`
* Используемые поля: articles.published_at
* Логика: фильтр по диапазону дат публикации

### Комбинированный поиск

* Запрос: `GET /v1/news/search?q=sərəncam&source=report.az&limit=5`
* Логика: все условия объединяются через AND

## Логика поиска

### Поиск по тексту (q)

* Поля: articles.title, articles.text
* Тип поиска: регистронезависимый (ILIKE)
* Условие: OR между полями title и text

### Поиск по сущности (entity)

* Таблицы: articles JOIN article_entities JOIN entities
* Поля: entities.name
* Тип поиска: регистронезависимый (ILIKE)
* Требование: сущности должны быть извлечены через NER и сохранены в таблицу entities

### Поиск по типу сущности (entity_type)

* Таблицы: articles JOIN article_entities JOIN entities
* Поля: entities.entity_type
* Тип поиска: точное совпадение
* Значения: PER (персона), ORG (организация), LOC (локация)
* Может использоваться отдельно или вместе с entity

### Поиск по источнику (source)

* Поля: articles.source_name
* Тип поиска: точное совпадение
* Регистрозависимый

### Фильтр по дате

* Поля: articles.published_at
* date_from: >= указанной даты
* date_to: <= указанной даты

## Сортировка результатов

* По published_at DESC (новые сначала)
* При одинаковой дате по id DESC
* Статьи с NULL в published_at идут в конце

## Ограничения

* limit: 1-200, по умолчанию 20
* offset: >= 0, по умолчанию 0
* entity_type: только PER, ORG, LOC (иначе ошибка 422)

## Примечания

* Поиск по entity и entity_type требует наличия данных в таблицах entities и article_entities
* При MODEL_BACKEND=mock таблица entities пустая, поиск по сущностям не вернет результатов
* Поиск по тексту (q) работает всегда, независимо от наличия сущностей
* Все параметры опциональны и могут комбинироваться
