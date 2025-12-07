import requests
from datetime import datetime
from typing import Optional

from bs4 import BeautifulSoup

class HtmlParser:
    BASE_URL = "https://report.az"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (compatible; NewsParser/1.0; +https://example.com/bot)",
        "Accept-Language": "az,ru;q=0.9,en;q=0.8",
    }

    def get_soup(self, url: str) -> Optional[BeautifulSoup]:
        try:
            r = requests.get(url, headers=self.HEADERS, timeout=15)
            r.raise_for_status()
            r.encoding = 'utf-8'
            return BeautifulSoup(r.text, "html.parser")
        except requests.RequestException as e:
            print(f"[ERROR] {url} → {e}")
            return None

    def parse_listing_page(self, soup: BeautifulSoup) -> list[str]:
        links = []
        for a in soup.select("a.news__item"):
            href = a.get("href")
            if href:
                full_url = self.BASE_URL + href if not href.startswith("http") else href
                links.append(full_url)
        return links

    def extract_published_at(self, soup: BeautifulSoup) -> Optional[datetime]:
        date_ul = soup.select_one("ul.news__date")
        if date_ul:
            lis = date_ul.find_all("li")
            if len(lis) >= 2:
                date_txt = lis[0].get_text(strip=True).lower().replace(",", "")
                time_txt = lis[1].get_text(strip=True)
                parts = date_txt.split()
                if len(parts) == 3:
                    day = int(parts[0])
                    month_str = parts[1]
                    year = int(parts[2])
                    months_az = {
                        "yanvar": 1, "fevral": 2, "mart": 3, "aprel": 4,
                        "may": 5, "iyun": 6, "iyul": 7, "avqust": 8,
                        "sentyabr": 9, "oktyabr": 10, "noyabr": 11, "dekabr": 12,
                    }
                    month = months_az.get(month_str)
                    if month:
                        try:
                            h, m = map(int, time_txt.split(":"))
                            return datetime(year, month, day, h, m)
                        except ValueError:
                            pass
        meta_tag = soup.find("meta", property="article:published_time")
        if meta_tag:
            try:
                return datetime.fromisoformat(meta_tag["content"].replace("Z", "+00:00"))
            except ValueError:
                pass
        return None

    def parse_article_page(self, url: str) -> Optional[dict]:
        soup = self.get_soup(url)
        if not soup:
            return None

        title_tag = soup.select_one("h1.section-title")
        title = title_tag.get_text(strip=True) if title_tag else ""
        if not title:
            print("    → Title не найден")
            return None

        published_at = self.extract_published_at(soup)

        content = soup.select_one("div.news-detail__desc")
        if not content:
            print("    → Content не найден")
            return None
        for bad in content.select("div.tags, a, script, style"):
            bad.decompose()

        paragraphs = [p.get_text(strip=True) for p in content.select("p")
                      if len(p.get_text(strip=True)) > 50]
        text = "\n\n".join(paragraphs)

        if len(text) < 300:
            print(f"    → Text слишком короткий ({len(text)} симв.)")
            return None

        print(f"    → OK: Title '{title[:50]}.', Text len={len(text)}, Date={published_at}")

        return {
            "url": url,
            "title": title,
            "text": text,
            "published_at": published_at,
        }