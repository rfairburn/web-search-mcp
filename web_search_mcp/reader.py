import trafilatura
import logging
import httpx
from typing import Literal, Any

from .http_client import http_client

logger = logging.getLogger("web-search-mcp")


def fetch_page(
    url: str,
    mode: Literal["read", "extract", "parse", "preview"] = "read",
    output_format: Literal["text", "markdown", "json"] = "text",
    max_tokens: int = 1000,
    include_tables: bool = False,
    timeout: int = 30,
) -> dict:
    """
    Extract clean content from a URL.

    Args:
        url: The URL to extract (must be http:// or https://)
        mode:
            - "read": Clean article text for reading (default, excludes tables/images)
            - "extract": Full extraction with metadata, tables, images
            - "parse": Structured extraction keeping links and structure
            - "preview": Quick preview (first 200 chars) with metadata only
        output_format: "text" (plain), "markdown" (formatted), or "json" (structured)
        max_tokens: Maximum token count (~4 chars/token). Default 1000 (~4000 chars).
                   Ignored in preview mode.
        include_tables: Include HTML tables (expensive, noisy, default False).
                      Auto-enabled in "parse" and "extract" modes.
        timeout: Request timeout in seconds (default 30)

    Returns:
        Dict with keys:
        - url: The requested URL
        - status: "success", "error", or "empty"
        - content: Extracted text (None if error or empty)
        - metadata: Dict with title, author, word_count, char_count, truncated, has_tables
        - tables: List of table dicts (only if include_tables=True)
        - error: Error message (only if status="error")
    """
    try:
        # Validate URL
        if not url or not url.strip():
            return {
                "url": url,
                "status": "error",
                "error": "URL parameter is required and cannot be empty",
                "content": None,
                "metadata": {},
            }

        url = url.strip()

        if not url.startswith(("http://", "https://")):
            return {
                "url": url,
                "status": "error",
                "error": "URL must start with http:// or https://",
                "content": None,
                "metadata": {},
            }

        # Map user-friendly format names to trafilatura format names
        format_mapping = {"text": "txt", "markdown": "markdown", "json": "json"}
        trafilatura_format = format_mapping.get(output_format, output_format)

        # Configure extraction based on mode
        extraction_config: dict[str, Any] = {
            "output_format": trafilatura_format,
            "with_metadata": mode in ("extract", "parse"),
            "include_tables": include_tables or mode in ("parse", "extract"),
            "include_images": mode == "extract",
            "include_links": mode in ("parse", "extract"),
            "include_comments": False,  # Never include comments by default
            "deduplicate": True,
        }

        # Download content
        response = http_client.get(url, timeout=timeout)
        response.raise_for_status()

        # Check content-type to avoid binary data
        content_type = response.headers.get("content-type", "")
        unsupported_types = [
            "application/pdf",
            "image/",
            "application/zip",
            "application/octet-stream",
            "video/",
            "audio/",
        ]

        for unsupported in unsupported_types:
            if unsupported in content_type:
                return {
                    "url": url,
                    "status": "error",
                    "error": f"Unsupported content type: {content_type}. Provide a text/HTML URL.",
                    "content": None,
                    "metadata": {},
                }

        html_content = response.text

        if not html_content:
            return {
                "url": url,
                "status": "error",
                "error": "Empty response from server",
                "content": None,
                "metadata": {},
            }

        # Preview mode: quick check only
        if mode == "preview":
            # Quick extraction for preview
            preview_content = trafilatura.extract(
                html_content,
                output_format="txt",
                with_metadata=True,
                include_tables=False,
                include_images=False,
                deduplicate=True,
            )

            if isinstance(preview_content, tuple):
                preview_text, meta = preview_content
                preview_text = str(preview_text)[:200] if preview_text else ""
            else:
                preview_text = str(preview_content)[:200] if preview_content else ""
                meta = None

            # Check if page has tables without extracting them
            has_tables = "<table" in html_content.lower()

            return {
                "url": url,
                "status": "success" if preview_text else "empty",
                "content": preview_text if preview_text else None,
                "metadata": {
                    "title": getattr(meta, "title", None) if meta else None,
                    "author": getattr(meta, "author", None) if meta else None,
                    "description": getattr(meta, "description", None) if meta else None,
                    "preview_only": True,
                    "has_tables": has_tables,
                    "char_count": len(preview_text) if preview_text else 0,
                },
                "error": None if preview_text else "No readable text found",
            }

        # Full extraction
        extracted_data = trafilatura.extract(html_content, **extraction_config)

        content = None
        metadata_dict: dict[str, Any] = {}

        # Handle metadata extraction
        if extraction_config["with_metadata"] and isinstance(extracted_data, tuple):
            content, meta_obj = extracted_data
            metadata_dict = {
                "title": getattr(meta_obj, "title", None),
                "author": getattr(meta_obj, "author", None),
                "date": getattr(meta_obj, "date", None),
                "description": getattr(meta_obj, "description", None),
            }
        else:
            content = extracted_data

        # Check if content is empty
        if not content:
            return {
                "url": url,
                "status": "empty",
                "error": "No readable text found",
                "content": None,
                "metadata": {
                    "title": None,
                    "word_count": 0,
                    "char_count": 0,
                },
            }

        content_str = str(content)

        # Convert tokens to characters (~4 chars per token)
        max_chars = max_tokens * 4

        # Truncate if necessary
        truncated = len(content_str) > max_chars
        actual_truncated = False
        if truncated:
            if output_format == "json":
                try:
                    import json

                    content_data = json.loads(content_str)

                    # Attempt to truncate the content within the JSON structure
                    # trafilatura JSON output is always a dict with "text" key plus metadata
                    if isinstance(content_data, dict) and "text" in content_data:
                        text = content_data["text"]
                        # Always collapse to {"text": ...} format when over budget to reliably stay within token limits
                        text = text[:max_chars]
                        last_space = text.rfind(" ")
                        if last_space > max_chars * 0.8:
                            text = text[:last_space]
                        content_data = {"text": text}
                        content_str = json.dumps(content_data)
                        actual_truncated = True
                    elif isinstance(content_data, list):
                        # For lists, truncate each string element while preserving JSON validity
                        if len(content_data) > 0 and isinstance(content_data[0], str):
                            truncated_list = []
                            current_len = 0
                            for item in content_data:
                                item_str = str(item)
                                # Try to add this item without breaking max_chars
                                if (
                                    current_len + len(item_str) + 2 <= max_chars
                                ):  # +2 for quotes/brackets
                                    truncated_list.append(item_str[: max_chars - current_len])
                                    current_len += len(item_str) + 2
                                else:
                                    break
                            if len(truncated_list) < len(content_data):
                                content_str = json.dumps(truncated_list)
                                actual_truncated = True
                            elif len(truncated_list) == len(content_data):
                                # List fits within budget, but we still need to convert to {"text": ...} format
                                content_str = json.dumps({"text": content_str})
                                actual_truncated = True
                    else:
                        # For any other JSON type, strip all keys and keep only "text"
                        content_data = {"text": content_str[:max_chars]}
                        content_str = json.dumps(content_data)
                        actual_truncated = True
                except Exception as e:
                    logger.warning(f"Failed to truncate JSON content gracefully: {e}")
                    # If we can't parse, strip all keys and keep only "text"
                    content_data = {"text": content_str[:max_chars]}
                    content_str = json.dumps(content_data)
                    actual_truncated = True
            else:
                content_str = content_str[:max_chars]
                # Try to end at a word boundary
                last_space = content_str.rfind(" ")
                if last_space > max_chars * 0.8:  # Only if we're not cutting too much
                    content_str = content_str[:last_space]
                actual_truncated = True

        response_data: dict[str, Any] = {
            "url": url,
            "status": "success",
            "content": content_str,
            "metadata": {
                **metadata_dict,
                "word_count": len(content_str.split()),
                "char_count": len(content_str),
                "truncated": actual_truncated,
                "max_tokens": max_tokens,
            },
        }

        return response_data

    except httpx.TimeoutException:
        logger.error(f"Timeout during fetch of {url}")
        return {
            "url": url,
            "status": "error",
            "error": f"Request timed out after {timeout}s",
            "content": None,
            "metadata": {},
        }
    except httpx.HTTPStatusError as e:
        logger.error(f"HTTP error {e.response.status_code} during fetch of {url}")
        return {
            "url": url,
            "status": "error",
            "error": f"HTTP {e.response.status_code}: {e.response.reason_phrase}",
            "content": None,
            "metadata": {},
        }
    except httpx.RequestError as e:
        logger.error(f"Request error during fetch of {url}: {e}")
        return {
            "url": url,
            "status": "error",
            "error": f"Network error: {str(e)}",
            "content": None,
            "metadata": {},
        }
    except Exception as e:
        logger.error(f"Reader error for {url}: {e}")
        return {
            "url": url,
            "status": "error",
            "error": f"Extraction failed: {str(e)}",
            "content": None,
            "metadata": {},
        }
