import time
from .db_handler import DatabaseHandler
from .html_parser import HtmlParser
from .site_configs import SITE_CONFIGS
class NewsCrawler:

    def __init__(self, db_config: dict, site: str = "report.az") -> None:
        if site not in SITE_CONFIGS:
            raise ValueError(f"Unknown site '{site}'. Available: {list(SITE_CONFIGS.keys())}")
        
        self.site = site
        self.config = SITE_CONFIGS[site]
        self.base_url = f"https://{site}"
        self.db_handler = DatabaseHandler(db_config, source_name=site)
        self.html_parser = HtmlParser(site=site)
        self.seen_urls: set[str] = set()

    def crawl_section(self,
                      max_pages: int = 10,
                      category: str = "biznes") -> None:
        if category not in self.config["section_map"]:
            raise ValueError(f"Неизвестная категория '{category}'. Доступные: {list(self.config['section_map'].keys())}")

        section_path = self.config["section_map"][category]
        section_url = f"{self.base_url}/{section_path}/"

        category_code = category
        self.seen_urls.clear()

        page = 1

        while page <= max_pages:
            if page == 1:
                list_url = section_url
            else:
                paging = self.config["paging_format"].format(page=page)
                list_url = f"{section_url}{paging}"
            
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