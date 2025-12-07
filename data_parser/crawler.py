import time

from .db_handler import DatabaseHandler
from .html_parser import HtmlParser

class NewsCrawler:
    SECTION_MAP = {
        "biznes": "biznes-xeberleri", # Бизнес
        "siyaset": "siyasi-xeberler", #Политика
        "iqtisadiyyat": "iqtisadiyyat-xeberleri", #Экономика
        "cemiyyet": "cemiyyet" #Происшествия
    }
    BASE_URL = "https://report.az"

    db_handler: "DatabaseHandler"
    html_parser: "HtmlParser"

    def __init__(self, db_config: dict) -> None:
        self.db_handler = DatabaseHandler(db_config)
        self.html_parser = HtmlParser()
        self.seen_urls: set[str] = set()

    def crawl_section(self, max_pages: int = 10, category: str = "biznes") -> None:
        if category not in self.SECTION_MAP:
            raise ValueError(f"Неизвестная категория '{category}'. Доступные: {list(self.SECTION_MAP.keys())}")

        section_path = self.SECTION_MAP[category]
        section_url = f"{self.BASE_URL}/{section_path}"

        category_code = category
        self.seen_urls.clear()

        page = 1

        while page <= max_pages:
            list_url = section_url if page == 1 else f"{section_url}/page/{page}"
            print(f"\nСтраница листинга: {list_url}")
            soup = self.html_parser.get_soup(list_url)
            if not soup:
                break

            article_urls = self.html_parser.parse_listing_page(soup)
            if not article_urls:
                print("Ссылок не найдено — конец")
                break

            for url in article_urls:
                if url in self.seen_urls:
                    continue
                self.seen_urls.add(url)

                print(f"  → Парсинг: {url}")
                data = self.html_parser.parse_article_page(url)
                if not data:
                    print("    Не удалось спарсить")
                    continue

                self.db_handler.create_table()

                self.db_handler.upsert_article(
                    section_code=category_code,
                    url=data["url"],
                    title=data["title"],
                    text=data["text"],
                    published_at=data["published_at"],
                )

                time.sleep(1.5)

            page += 1
            time.sleep(2)

        print("\nГотово!")
        self.db_handler.close()