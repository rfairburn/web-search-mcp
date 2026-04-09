from typing import Any, Literal

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    query: str
    search_type: Literal["text", "news"] = "text"
    max_results: int = Field(default=5, ge=1)
    time_range: str | None = None
    region: str | None = None
    safesearch: str = "moderate"
    page: int = 1
    backend: str = "auto"
    # Catch-all for extra filters
    filters: dict[str, Any] = {}


class FetchPageRequest(BaseModel):
    url: str
    mode: Literal["read", "extract", "parse", "preview"] = "read"
    output_format: Literal["text", "markdown", "json"] = "text"
    max_tokens: int = Field(default=1000, ge=100, le=10000)
    include_tables: bool = False
    timeout: int = Field(default=30, ge=5, le=120)
