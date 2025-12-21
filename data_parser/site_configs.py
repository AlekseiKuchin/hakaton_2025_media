SITE_CONFIGS = {
        "report.az": {
            "section_map": {
                "business": "biznes-xeberleri",  # Бизнес
                "policy": "siyasi-xeberler",  # Политика
                "economy": "iqtisadiyyat-xeberleri",  # Экономика
                "incidents": "cemiyyet"  # Происшествия
            },
            "paging_format": "/page/{page}",
            "listing_selector": "a.news__item",
            "title_selector": "h1.section-title",
            "date_selector": "ul.news__date",
            "content_selector": "div.news-detail__desc",
            "content_bad_selectors": "div.tags, a, script, style",
            "content_paragraph_selector": "p",
            "min_text_length": 300,
            "full_url_prefix": "https://report.az",
            "date_has_year": False
        },
        "az.trend.az": {
            "section_map": {
                "business": "business/economy",
                "policy": "azerbaijan/politics",
                "economy": "business/economy",
                "incidents": "azerbaijan/incident"
            },
            "paging_format": "?page={page}",
            "listing_selector": "ul.news-list.with-images li a",
            "title_selector": "h1",
            "date_selector": ".date-time, time, .published, .article-date",
            "content_selector": "main, .article-body, .news-text",
            "content_bad_selectors": "script, style",
            "content_paragraph_selector": "p",
            "min_text_length": 300,
            "full_url_prefix": "https://az.trend.az",
            "date_has_year": True
        },
        "1news.az": {
          "section_map": {
            "business": "az/iqtisadiyyat",
            "economy": "az/iqtisadiyyat",
            "policy": "az/siyaset",
            "incidents": "az/cemiyyet",
            },
            "paging_format": "?page={page}",
            "listing_selector": "section.mainContainer .leftColumn .sectionNewsList5 .news a, "
            "section.mainContainer .leftColumn article.mainArticle h3.title a",
            "title_selector": "h1.articleTitle, h1.title, h1",
            "date_selector": "time.date",
            "content_selector": "article.mainArticle div.content",
            "content_bad_selectors": [
                "script", "style", "ins", ".AdviadNativeVideo", 
                ".leftColumnBanner", ".leftColumnMobileBanner", 
                ".articleBottom", ".socials", ".views", ".thumb"
            ],
            "content_paragraph_selector": "p",
            "min_text_length": 300,
            "full_url_prefix": "https://1news.az",
            "date_has_year": True
            }

    }