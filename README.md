## Хакатон - Создание системы автоматического мониторинга азербайджанских СМИ для выявления рисков компаний и персон.


### Быстрый запуск:
git clone git@github.com:AlekseiKuchin/hakaton_2025_media.git  
cd hakaton_2025  
Установить uv: pip install uv  
uv sync  
docker compose up -d  

В файле main.py указать количество страниц и категорию новостей в аргументе category. Допустимые значения:  
 - "business"  # Бизнес  
 - "policy" # Политика  
 - "economy" # Экономика  
 - "incidents" # Происшествия  

и запустить uv run python main.py

### Структура проекта:

├── data_parser  
│   ├── crawler.py - краулинг и подключение других классов.  
│   ├── db_handler.py - взаимодействие с бд.  
│   ├── html_parser.py - парсинг html.  
│   ├── __init__.py  
├── docker-compose.yml - compose файл для запуска проекта (docker compose up -d).  
├── main.py - главный файл для запуска.  
├── models - сохраненные модели.  
├── pyproject.toml - главный файл конфигурации.  
├── README.md  
├── ruff.toml - файл конфигурации для ruff.  
├── scripts  
├── src  
└── uv.lock - файл для фиксации окружения.  