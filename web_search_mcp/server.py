import logging
from typing import Literal

from fastmcp import FastMCP

from .models import SearchRequest
from .search import ddg_search
from .weather import get_current_weather as weather_current
from .weather import get_forecast as weather_forecast
from .reader import fetch_page as _fetch_page
from .research import search_domain as _search_domain
from .geocode import geocode_location as _geocode_location

# Set up logging
logger = logging.getLogger("web-search-mcp")

mcp = FastMCP("Web Search Tools")


@mcp.tool
def search_web(
    query: str,
    search_type: Literal["text", "news"] = "text",
    max_results: int = 5,
    time_range: str | None = None,
    region: str | None = None,
    safesearch: str = "moderate",
    page: int = 1,
    backend: str = "auto",
) -> dict:
    """
    Unified search tool for web content and news.

    Args:
        query: Search query string
        search_type: Type of search ('text' or 'news')
        max_results: Max number of results to return (default 5)
        time_range: Time filter ('d', 'w', 'm', 'y') or None
        region: Geographic region (e.g. 'us-en', 'uk-en') or None
        safesearch: Safe search level ('moderate', 'off', 'on')
        page: Page number for pagination (default 1)
        backend: Backend to use ('auto', 'legacy', 'api')

    Returns:
        Dict with query, search_type, total_results, results, and error if applicable
    """
    try:
        req = SearchRequest(
            query=query,
            search_type=search_type,
            max_results=max_results,
            time_range=time_range,
            region=region,
            safesearch=safesearch,
            page=page,
            backend=backend,
        )
        return ddg_search(req)
    except Exception as e:
        logger.error(f"Search failed: {e}")
        return {"error": "Search failed", "details": str(e)}


@mcp.tool
def get_weather(
    latitude: float,
    longitude: float,
    mode: Literal["current", "forecast"] = "current",
    days: int = 7,
) -> dict:
    """
    Get current weather or forecast for a specific location.

    Args:
        latitude: Latitude of the location
        longitude: Longitude of the location
        mode: Type of weather data ('current' or 'forecast', default 'current')
        days: Number of days for forecast (1-16, default 7, only used when mode='forecast')

    Returns:
        Dict containing weather data or error message
    """
    if mode == "current":
        return weather_current(latitude, longitude)
    else:
        return weather_forecast(latitude, longitude, days)


@mcp.tool
def fetch_page(
    url: str,
    mode: Literal["read", "extract", "parse", "preview"] = "read",
    output_format: Literal["text", "markdown", "json"] = "text",
    max_tokens: int = 1000,
    include_tables: bool = False,
    timeout: int = 30,
) -> dict:
    """
    Read or extract content from a URL.

    Use `read` for most tasks. It is the best default for reading pages and for
    pulling cleaner table content. Use `extract` when you want a richer, noisier
    page capture with links and metadata preserved.

    Args:
        url: The URL to extract (must be http:// or https://)
        mode:
            - "read": Best default. Clean text/markdown for reading and most table extraction.
            - "extract": Rich page capture with links/metadata preserved. Noisier; avoid for clean tables.
            - "parse": Structured extraction for downstream processing when preserving links matters.
            - "preview": Quick 200-char preview with has_tables flag in metadata
        output_format: "text" (plain), "markdown" (formatted), or "json" (structured)
        max_tokens: Maximum token count (~4 chars per token). Default 1000.
        include_tables: Include HTML tables. Prefer `mode="read"` when table readability matters.
        timeout: Request timeout in seconds. Default 30.

    Returns:
        Dict with url, status (success/error/empty), content, and metadata
        (word_count, char_count, has_tables, title, etc.)

    Examples:
        # Best way to fetch a readable table
        fetch_page(url="https://example.com", mode="read", include_tables=True)

        # Preview first to check if page has tables
        fetch_page(url="https://example.com", mode="preview")

        # Rich extraction when links and metadata should be preserved
        fetch_page(url="https://example.com", mode="extract", output_format="json")
    """
    return _fetch_page(
        url=url,
        mode=mode,
        output_format=output_format,
        max_tokens=max_tokens,
        include_tables=include_tables,
        timeout=timeout,
    )


@mcp.tool
def search_domain(query: str, domain: str = "docs.python.org") -> dict:
    """
    Searches specifically for technical documentation or content on a specific domain.

    Args:
        query: What you're looking for
        domain: The domain to search (e.g. 'docs.python.org', 'stackoverflow.com')

    Returns:
        Search results from the specified domain
    """
    return _search_domain(query, domain=domain)


@mcp.tool
def geocode_location(query: str, limit: int = 5) -> dict:
    """
    Convert location names/addresses to geographic coordinates using Nominatim (OpenStreetMap) API.

    Args:
        query: Location name or address to geocode
        limit: Maximum number of results to return (default 5, max 40)

    Returns:
        Dict containing geocoding results with latitude, longitude, and location details
    """
    return _geocode_location(query, limit=limit)


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
