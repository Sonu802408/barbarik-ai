import ipaddress
import re
import socket
from html.parser import HTMLParser
from typing import Any, Dict, List
from urllib.parse import parse_qs, unquote, urlparse

import httpx

from app.core.exceptions import ValidationError

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


class _DuckDuckGoParser(HTMLParser):
    """Lightweight HTML parser for DuckDuckGo HTML search results."""

    def __init__(self) -> None:
        super().__init__()
        self.results: List[Dict[str, str]] = []
        self._in_title_link = False
        self._in_snippet = False
        self._current_title: List[str] = []
        self._current_url = ""
        self._current_snippet: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        cls = (attr_map.get("class") or "").lower()
        if tag == "a" and "result__a" in cls:
            self._in_title_link = True
            self._current_title = []
            raw_href = attr_map.get("href") or ""
            self._current_url = self._normalize_ddg_url(raw_href)
        elif tag in ("a", "div", "span") and "result__snippet" in cls:
            self._in_snippet = True
            self._current_snippet = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_title_link:
            self._in_title_link = False
        elif tag in ("a", "div", "span") and self._in_snippet:
            self._in_snippet = False
            title = " ".join("".join(self._current_title).split())
            snippet = " ".join("".join(self._current_snippet).split())
            if title and self._current_url:
                self.results.append(
                    {"title": title, "url": self._current_url, "snippet": snippet}
                )
            self._current_title = []
            self._current_url = ""
            self._current_snippet = []

    def handle_data(self, data: str) -> None:
        if self._in_title_link:
            self._current_title.append(data)
        elif self._in_snippet:
            self._current_snippet.append(data)

    @staticmethod
    def _normalize_ddg_url(raw_href: str) -> str:
        if raw_href.startswith("//"):
            raw_href = "https:" + raw_href
        parsed = urlparse(raw_href)
        if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
            uddg = parse_qs(parsed.query).get("uddg")
            if uddg:
                return unquote(uddg[0])
        return raw_href


class _WebpageTextParser(HTMLParser):
    """Extracts clean readable text, title, and links from HTML pages."""

    _SKIP_TAGS = {"script", "style", "noscript", "svg", "iframe"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: List[str] = []
        self.text_parts: List[str] = []
        self.links: List[Dict[str, str]] = []
        self._link_href: str | None = None
        self._link_text: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in self._SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if lower == "title":
            self._in_title = True
        elif lower in {"p", "div", "section", "article", "li", "h1", "h2", "h3", "h4", "br", "tr"}:
            self.text_parts.append("\n")
        elif lower == "a":
            href = dict(attrs).get("href") or ""
            if href.startswith(("http://", "https://")) and len(self.links) < 15:
                self._link_href = href
                self._link_text = []

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if lower == "title":
            self._in_title = False
        elif lower == "a" and self._link_href:
            label = " ".join("".join(self._link_text).split())
            if label:
                self.links.append({"text": label[:120], "url": self._link_href})
            self._link_href = None
            self._link_text = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.title_parts.append(data)
        if self._link_href is not None:
            self._link_text.append(data)
        stripped = data.strip()
        if stripped:
            self.text_parts.append(stripped + " ")


def _validate_public_url(url: str) -> str:
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValidationError("URL must start with http:// or https:// and include a valid domain.")
    host = (parsed.hostname or "").strip().lower()
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or host.endswith(".local"):
        raise ValidationError("Fetching internal or localhost URLs is disabled for security.")
    try:
        ip_obj = ipaddress.ip_address(host)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local:
            raise ValidationError("Fetching private or loopback IP addresses is disabled.")
    except ValueError:
        try:
            resolved = socket.gethostbyname(host)
            ip_obj = ipaddress.ip_address(resolved)
            if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local:
                raise ValidationError("Resolved host points to a private/loopback network.")
        except OSError:
            pass
    return cleaned


class WebKnowledgeService:
    """Provides live internet search and webpage reading for BARBARIK AI Agent Mode."""

    @staticmethod
    async def web_search(query: str, max_results: int = 6) -> Dict[str, Any]:
        q = (query or "").strip()
        if not q:
            raise ValidationError("Search query cannot be empty.")
        limit = max(1, min(int(max_results or 6), 10))
        results: List[Dict[str, str]] = []
        source_used = "duckduckgo"

        try:
            async with httpx.AsyncClient(
                timeout=12.0,
                follow_redirects=True,
                headers={"User-Agent": _USER_AGENT},
            ) as client:
                resp = await client.post(
                    "https://html.duckduckgo.com/html/",
                    data={"q": q, "kl": "wt-wt"},
                )
                if resp.status_code == 200:
                    parser = _DuckDuckGoParser()
                    parser.feed(resp.text)
                    results = parser.results[:limit]

                if not results:
                    # Fallback to DuckDuckGo Instant Answer API + Wikipedia OpenSearch
                    wiki_resp = await client.get(
                        "https://en.wikipedia.org/w/api.php",
                        params={
                            "action": "opensearch",
                            "search": q,
                            "limit": limit,
                            "namespace": 0,
                            "format": "json",
                        },
                    )
                    if wiki_resp.status_code == 200:
                        data = wiki_resp.json()
                        if isinstance(data, list) and len(data) >= 4:
                            titles, descs, urls = data[1], data[2], data[3]
                            for t, d, u in zip(titles, descs, urls):
                                results.append({"title": str(t), "url": str(u), "snippet": str(d)})
                            source_used = "wikipedia"
        except httpx.HTTPError as exc:
            return {
                "query": q,
                "source": "error",
                "results": [],
                "error": f"Internet search unavailable: {exc}",
            }

        return {
            "query": q,
            "source": source_used,
            "count": len(results),
            "results": results,
        }

    @staticmethod
    async def fetch_webpage(url: str, max_chars: int = 8000) -> Dict[str, Any]:
        safe_url = _validate_public_url(url)
        char_limit = max(1000, min(int(max_chars or 8000), 16000))

        try:
            async with httpx.AsyncClient(
                timeout=15.0,
                follow_redirects=True,
                headers={"User-Agent": _USER_AGENT},
            ) as client:
                resp = await client.get(safe_url)
        except httpx.HTTPError as exc:
            return {
                "url": safe_url,
                "ok": False,
                "error": f"Failed to fetch webpage: {exc}",
            }

        if resp.status_code >= 400:
            return {
                "url": safe_url,
                "ok": False,
                "status_code": resp.status_code,
                "error": f"Webpage returned HTTP {resp.status_code}.",
            }

        content_type = (resp.headers.get("content-type") or "").lower()
        raw_text = resp.text
        if "json" in content_type or "text/plain" in content_type:
            return {
                "url": str(resp.url),
                "ok": True,
                "status_code": resp.status_code,
                "title": str(resp.url),
                "content": raw_text[:char_limit],
                "links": [],
            }

        parser = _WebpageTextParser()
        parser.feed(raw_text)
        title = " ".join("".join(parser.title_parts).split()) or str(resp.url)
        cleaned_body = re.sub(r"\n{3,}", "\n\n", "".join(parser.text_parts)).strip()

        return {
            "url": str(resp.url),
            "ok": True,
            "status_code": resp.status_code,
            "title": title[:200],
            "content": cleaned_body[:char_limit],
            "truncated": len(cleaned_body) > char_limit,
            "links": parser.links,
        }
