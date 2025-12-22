from data_parser import NewsCrawler

if __name__ == "__main__":
    db_config = {
        "dbname": "news",
        "user": "postgres",
        "password": "postgres",
        "host": "localhost",
        "port": 5433,
    }
    
    # Для report.az
    crawler_report = NewsCrawler(db_config, site="report.az")
    crawler_report.crawl_section(max_pages=50,
                                 category="business")
    
    # Для az.trend.az
    crawler_trend = NewsCrawler(db_config, site="az.trend.az")
    crawler_trend.crawl_section(max_pages=50,
                                category="policy")
    # Для 1news.az
    crawler_1news = NewsCrawler(db_config, site="1news.az")
    crawler_1news.crawl_section(max_pages=50,
                                category="incidents")