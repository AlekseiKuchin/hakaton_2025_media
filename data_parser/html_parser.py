import requests
from datetime import datetime
from typing import Optional

from bs4 import BeautifulSoup

from .site_configs import SITE_CONFIGS

class HtmlParser:
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (compatible; NewsParser/1.0; +https://example.com/bot)",
        "Accept-Language": "az,ru;q=0.9,en;q=0.8",
    }

    months_az = {
        "yanvar": 1, "fevral": 2, "mart": 3, "aprel": 4,
        "may": 5, "iyun": 6, "iyul": 7, "avqust": 8,
        "sentyabr": 9, "oktyabr": 10, "noyabr": 11, "dekabr": 12,
    }

    def __init__(self, site: str = "report.az"):
        self.site = site
        self.config = SITE_CONFIGS[site]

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
        for a in soup.select(self.config["listing_selector"]):
            href = a.get("href")
            if href:
                full_url = self.config["full_url_prefix"] + href if not href.startswith("http") else href
                links.append(full_url)
        return links

    def extract_published_at(self, soup: BeautifulSoup) -> Optional[datetime]:
        date_elem = soup.select_one(self.config["date_selector"])
        if not date_elem:
            return None
        date_txt = date_elem.get_text(strip=True).lower().strip()
        print(f"    → Raw date: '{date_txt}'")
        date_txt = date_txt.replace(" (utc+04)", "").replace("(utc+04)", "").strip()
        parts = date_txt.split()

        if self.site == "report.az":
            if len(parts) >= 3:
                day = int(parts[0])
                month_str = parts[1]
                year = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else datetime.now().year
                time_txt = parts[3] if len(parts) > 3 else None
                month = self.months_az.get(month_str)
                if month and time_txt:
                    try:
                        h, m = map(int, time_txt.split())
                        return datetime(year, month, day, h, m)
                    except ValueError:
                        pass

        elif self.site == "az.trend.az":
            if len(parts) >= 4:
                try:
                    day = int(parts[0])
                    month_str = parts[1]
                    year = int(parts[2])
                    time_txt = parts[3]
                    month = self.months_az.get(month_str)
                    if month:
                        h, m = map(int, time_txt.split(":"))
                        return datetime(year, month, day, h, m)
                except (ValueError, IndexError):
                    pass
        elif self.site == "1news.az":
            date_elem = soup.select_one(self.config["date_selector"])
            if date_elem:
                dt_attr = date_elem.get("datetime")
                if dt_attr:
                    try:
                        return datetime.fromisoformat(dt_attr)
                    except ValueError:
                        pass

            if len(parts) >= 5:
                try:
                    for pattern in ["%H:%M — %d / %m / %Y", "%H:%M — %d/%m/%Y"]:
                        try:
                            return datetime.strptime(date_txt, pattern)
                        except ValueError:
                            continue
                except Exception:
                    pass

        meta_tag = soup.find("meta", {"property": "article:published_time"})
        if meta_tag:
            try:
                return datetime.fromisoformat(meta_tag["content"].replace("Z", "+00:00"))
            except:
                pass
        return None

    def parse_article_page(self, url: str) -> Optional[dict]:
        soup = self.get_soup(url)
        if not soup:
            return None

        title_tag = soup.select_one(self.config["title_selector"])
        title = title_tag.get_text(strip=True) if title_tag else ""
        if not title:
            print("    → Title не найден")
            return None

        published_at = self.extract_published_at(soup)

        if self.config["content_selector"]:
            content = soup.select_one(self.config["content_selector"])
        else:
            content = soup

        if not content:
            print("    → Content не найден")
            return None
        
        if self.config.get("content_bad_selectors"):
            if isinstance(self.config["content_bad_selectors"], str):
                for bad in content.select(self.config["content_bad_selectors"]):
                    bad.decompose()
            elif isinstance(self.config["content_bad_selectors"], list):
                bad_selectors = ", ".join(self.config["content_bad_selectors"])
                for bad in content.select(bad_selectors):
                    bad.decompose()

        paragraphs = [p.get_text(strip=True) for p in content.select(self.config["content_paragraph_selector"])
                      if len(p.get_text(strip=True)) > 50]
        
        if self.site == "1news.az":
            for bad in content.select('.AdviadNativeVideo, .leftColumnBanner,'
            '.leftColumnMobileBanner, script, ins'):
                bad.decompose()
            for ul in content.select('ul'):
                if not ul.get_text(strip=True):
                    ul.decompose()
        if self.site == "1news.az":
            seen = set()
            unique_paragraphs = []
            for p in paragraphs:
                if p not in seen:
                    seen.add(p)
                    unique_paragraphs.append(p)
            paragraphs = unique_paragraphs
        
        if self.site == "az.trend.az" and paragraphs and "bakı. trend" in paragraphs[0].lower():
            paragraphs = paragraphs[1:]

        text = "\n\n".join(paragraphs)

        if len(text) < self.config["min_text_length"]:
            print(f"    → Text слишком короткий ({len(text)} симв.)")
            return None

        print(f"    → OK: Title '{title[:50]}.', Text len={len(text)}, Date={published_at}")

        return {
            "url": url,
            "title": title,
            "text": text,
            "published_at": published_at,
        }