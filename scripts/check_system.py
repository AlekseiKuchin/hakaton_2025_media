#!/usr/bin/env python3
"""
Скрипт для проверки работы системы:
1. Подключение к базе данных
2. Работа парсера (тестовый запуск)
3. Работа API
"""

import os
import sys
import time
from pathlib import Path

import psycopg2
import requests

# Добавляем корневую директорию в путь
sys.path.insert(0, str(Path(__file__).parent.parent))


def check_database_connection():
    """Проверка подключения к базе данных."""
    print("=" * 60)
    print("1. ПРОВЕРКА ПОДКЛЮЧЕНИЯ К БАЗЕ ДАННЫХ")
    print("=" * 60)
    
    db_config = {
        "dbname": os.environ.get("POSTGRES_DB", "news"),
        "user": os.environ.get("POSTGRES_USER", "postgres"),
        "password": os.environ.get("POSTGRES_PASSWORD", "postgres"),
        "host": os.environ.get("POSTGRES_HOST", "localhost"),
        "port": int(os.environ.get("POSTGRES_PORT", "5433")),
    }
    
    try:
        conn = psycopg2.connect(**db_config)
        with conn.cursor() as cur:
            cur.execute("SELECT version();")
            version = cur.fetchone()[0]
            print("[OK] Подключение успешно!")
            print(f"  PostgreSQL версия: {version.split(',')[0]}")
            
            # Проверка таблиц
            cur.execute("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public'
                ORDER BY table_name;
            """)
            tables = [row[0] for row in cur.fetchall()]
            print(f"  Найдено таблиц: {len(tables)}")
            if tables:
                print(f"  Таблицы: {', '.join(tables)}")
            
            # Проверка количества статей
            if "articles" in tables:
                cur.execute("SELECT COUNT(*) FROM articles;")
                count = cur.fetchone()[0]
                print(f"  Статей в базе: {count}")
        
        conn.close()
        return True
    except psycopg2.OperationalError as e:
        print(f"[ERROR] Ошибка подключения к БД: {e}")
        print(f"  Проверьте, что PostgreSQL запущен и доступен по адресу {db_config['host']}:{db_config['port']}")
        return False
    except Exception as e:
        print(f"[ERROR] Неожиданная ошибка: {e}")
        return False


def check_parser():
    """Проверка работы парсера (тестовый запуск)."""
    print("\n" + "=" * 60)
    print("2. ПРОВЕРКА ПАРСЕРА")
    print("=" * 60)
    
    try:
        from data_parser.html_parser import HtmlParser
        
        # Тестируем парсинг одной страницы
        parser = HtmlParser(site="report.az")
        test_url = "https://report.az/biznes-xeberleri/"
        
        print(f"Тестируем парсинг страницы: {test_url}")
        soup = parser.get_soup(test_url)
        
        if not soup:
            print("[ERROR] Не удалось загрузить страницу")
            return False
        
        print("[OK] Страница загружена успешно")
        
        # Проверяем парсинг списка статей
        article_urls = parser.parse_listing_page(soup)
        if article_urls:
            print(f"[OK] Найдено ссылок на статьи: {len(article_urls)}")
            print(f"  Примеры: {article_urls[:3]}")
            
            # Пробуем спарсить одну статью
            if article_urls:
                test_article_url = article_urls[0]
                print(f"\nТестируем парсинг статьи: {test_article_url}")
                article_data = parser.parse_article_page(test_article_url)
                
                if article_data:
                    print("[OK] Статья успешно спарсена!")
                    print(f"  Заголовок: {article_data.get('title', 'N/A')[:80]}...")
                    print(f"  Длина текста: {len(article_data.get('text', ''))} символов")
                    print(f"  Дата публикации: {article_data.get('published_at', 'N/A')}")
                    return True
                else:
                    print("[ERROR] Не удалось спарсить статью")
                    return False
        else:
            print("[ERROR] Не найдено ссылок на статьи")
            return False
            
    except ImportError as e:
        print(f"[ERROR] Ошибка импорта: {e}")
        return False
    except Exception as e:
        print(f"[ERROR] Ошибка при работе парсера: {e}")
        import traceback
        traceback.print_exc()
        return False


def check_api():
    """Проверка работы API."""
    print("\n" + "=" * 60)
    print("3. ПРОВЕРКА API")
    print("=" * 60)
    
    api_url = os.environ.get("API_URL", "http://localhost:8000")
    
    # Проверка health endpoint
    try:
        print(f"Проверка health endpoint: {api_url}/health")
        response = requests.get(f"{api_url}/health", timeout=5)
        if response.status_code == 200:
            print("[OK] Health check успешен")
            print(f"  Ответ: {response.json()}")
        else:
            print(f"[ERROR] Health check вернул код {response.status_code}")
            return False
    except requests.exceptions.ConnectionError:
        print(f"[ERROR] Не удалось подключиться к API по адресу {api_url}")
        print("  Убедитесь, что API запущен (docker-compose up или uvicorn)")
        return False
    except Exception as e:
        print(f"[ERROR] Ошибка при проверке health: {e}")
        return False
    
    # Проверка process-text endpoint
    try:
        print(f"\nПроверка process-text endpoint: {api_url}/v1/process-text")
        test_text = "Prezident İlham Əliyev Bakıda görüş keçirdi."
        payload = {
            "text": test_text,
            "store": True,
            "source": "test"
        }
        response = requests.post(
            f"{api_url}/v1/process-text",
            json=payload,
            timeout=10
        )
        
        if response.status_code == 200:
            data = response.json()
            print("Process-text endpoint работает")
            print(f"  Article ID: {data.get('article_id', 'N/A')}")
            print(f"  URL: {data.get('url', 'N/A')}")
            print(f"  Найдено сущностей: {len(data.get('entities', []))}")
            if data.get('entities'):
                print(f"  Сущности: {[e.get('name') for e in data.get('entities', [])]}")
            return True
        else:
            print(f"Process-text вернул код {response.status_code}")
            print(f"  Ответ: {response.text}")
            return False
    except Exception as e:
        print(f"[ERROR] Ошибка при проверке process-text: {e}")
        return False
    
    # Проверка search endpoint
    try:
        print(f"\nПроверка search endpoint: {api_url}/v1/news/search")
        response = requests.get(
            f"{api_url}/v1/news/search",
            params={"q": "test", "limit": 5},
            timeout=10
        )
        
        if response.status_code == 200:
            data = response.json()
            print("[OK] Search endpoint работает")
            print(f"  Найдено статей: {data.get('total', 0)}")
            print(f"  Возвращено: {len(data.get('items', []))}")
            return True
        else:
            print(f"[ERROR] Search вернул код {response.status_code}")
            return False
    except Exception as e:
        print(f"[ERROR] Ошибка при проверке search: {e}")
        return False


def main():
    """Главная функция."""
    print("\n" + "=" * 60)
    print("ПРОВЕРКА СИСТЕМЫ МОНИТОРИНГА СМИ")
    print("=" * 60)
    
    results = {
        "database": check_database_connection(),
        "parser": check_parser(),
        "api": check_api(),
    }
    
    print("\n" + "=" * 60)
    print("ИТОГИ ПРОВЕРКИ")
    print("=" * 60)
    
    for component, status in results.items():
        status_symbol = "[OK]" if status else "[ERROR]"
        status_text = "РАБОТАЕТ" if status else "НЕ РАБОТАЕТ"
        print(f"{status_symbol} {component.upper()}: {status_text}")
    
    all_ok = all(results.values())
    
    if all_ok:
        print("\n[OK] Все компоненты работают корректно!")
        return 0
    else:
        print("\n[ERROR] Некоторые компоненты требуют внимания")
        return 1


if __name__ == "__main__":
    sys.exit(main())

