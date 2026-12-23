"""Phase 5: searching the web, reading pages, opening links."""
import html
import re
import ssl
import urllib.parse
import urllib.request
import webbrowser
from html.parser import HTMLParser

from mochi.tools import CONTEXT, SAFE, Result, ToolError, tool

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/130.0 Safari/537.36")


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form", "aside"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "section", "article"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self._skip, self.title, self._in_title = [], 0, "", False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        if tag == "title":
            self._in_title = True
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)

    def text(self) -> str:
        t = "".join(self.parts)
        t = re.sub(r"[ \t\r\f\v]+", " ", t)
        return re.sub(r"\n\s*\n+", "\n\n", t).strip()


def _ssl_context() -> ssl.SSLContext:
    """Windows' certificate store plus certifi's bundle, so sites whose certificate chain
    Windows doesn't know yet still open."""
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except Exception:
        pass
    return ctx


_SSL = _ssl_context()


def _fetch(url: str, timeout: int = 15, headers: dict = None, data: bytes = None) -> str:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept-Language": "en",
                                                          **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout, context=_SSL) as r:
        ctype = r.headers.get("Content-Type", "")
        if "html" not in ctype and "text" not in ctype:
            raise ToolError(f"That link isn't a web page ({ctype or 'unknown type'}).")
        charset = r.headers.get_content_charset() or "utf-8"
        return r.read(3_000_000).decode(charset, errors="replace")


def _duckduckgo_raw(query: str) -> str:
    return _fetch("https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query))


def _duckduckgo(query: str, n: int = 6) -> list:
    page = _duckduckgo_raw(query)
    strip = lambda s: html.unescape(re.sub(r"<.*?>", "", s)).strip()
    links = re.findall(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page, re.S)
    links += re.findall(r'<a[^>]*href="([^"]+)"[^>]*class="result__a"[^>]*>(.*?)</a>', page, re.S)
    snippets = [strip(x) for x in re.findall(r'class="result__snippet"[^>]*>(.*?)</(?:a|div|td)>',
                                             page, re.S)]
    results = []
    for i, (href, title) in enumerate(links[:n]):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(html.unescape(href)).query)
        url = q.get("uddg", [html.unescape(href)])[0]
        if url.startswith("//"):
            url = "https:" + url
        results.append((strip(title), url, snippets[i] if i < len(snippets) else ""))
    if not results:
        results = _duckduckgo_lite(query, n)
    return results


def _duckduckgo_lite(query: str, n: int = 6) -> list:
    """DuckDuckGo's lite page: used when the normal page answers with a bot check."""
    page = _fetch("https://lite.duckduckgo.com/lite/",
                  data=urllib.parse.urlencode({"q": query}).encode())
    strip = lambda s: html.unescape(re.sub(r"<.*?>", "", s)).strip()
    links = re.findall(r"<a[^>]*href=\"([^\"]+)\"[^>]*class='result-link'[^>]*>(.*?)</a>", page, re.S)
    snippets = [strip(x) for x in re.findall(r"class='result-snippet'[^>]*>(.*?)</td>", page, re.S)]
    return [(strip(t), html.unescape(u), snippets[i] if i < len(snippets) else "")
            for i, (u, t) in enumerate(links[:n])]


@tool("Search the internet for up-to-date information (news, weather, facts, prices, how-tos). "
      "Returns an answer with sources.",
      {"query": ("string", "What to search for")})
def web_search(query: str) -> Result:
    gemini = CONTEXT.get("gemini")
    if gemini is not None:
        try:
            answer, sources = gemini.grounded_search(query)
            if answer:
                src = "\n".join(f"- {t}: {u}" for t, u in sources[:5])
                return Result(f"{answer}\n\nSources:\n{src}" if src else answer)
        except Exception:
            pass  # fall back to a plain web search below
    try:
        results = _duckduckgo(query)
    except Exception as e:
        raise ToolError(f"I couldn't reach the search engine: {e}")
    if not results:
        return Result(f"No results found for '{query}'.")
    lines = [f"{i}. {t}\n   {u}\n   {s}" for i, (t, u, s) in enumerate(results, 1)]
    return Result("Search results (open one with read_webpage for details):\n" + "\n".join(lines))


@tool("Read the text of a web page so you can summarise it or answer questions about it.",
      {"url": ("string", "Full address starting with http")})
def read_webpage(url: str) -> Result:
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    try:
        page = _fetch(url)
    except ToolError:
        raise
    except Exception as e:
        raise ToolError(f"I couldn't open that page: {e}")
    p = _TextExtractor()
    p.feed(page)
    text = p.text()
    if len(text) < 200:
        return Result(f"The page '{p.title.strip()}' has almost no readable text "
                      "(it may need a real browser).")
    cut = "\n[...page continues...]" if len(text) > 15000 else ""
    return Result(f"Title: {p.title.strip()}\nURL: {url}\n\n{text[:15000]}{cut}")


@tool("Open a website or link in the user's web browser.",
      {"url": ("string", "Address, e.g. youtube.com or a full link")})
def open_url(url: str) -> Result:
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    webbrowser.open(url)
    return Result(f"Opened {url} in the browser.")


@tool("Open a search in the user's browser, on Google or YouTube, so they can see the results.",
      {"query": ("string", "What to search for"),
       "site": ("string", "google (default) or youtube", False)})
def search_in_browser(query: str, site: str = "google") -> Result:
    q = urllib.parse.quote_plus(query)
    url = (f"https://www.youtube.com/results?search_query={q}" if "you" in (site or "").lower()
           else f"https://www.google.com/search?q={q}")
    webbrowser.open(url)
    return Result(f"Opened a {site or 'google'} search for '{query}' in the browser.")
