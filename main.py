from data_parser import NewsCrawler

if __name__ == "__main__":
    db_config = {
        "dbname": "news",
        "user": "postgres",
        "password": "postgres",
        "host": "localhost",
        "port": 5432,
    }
    crawler = NewsCrawler(db_config)
    crawler.crawl_section(max_pages=20, category="biznes")