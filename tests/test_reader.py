from unittest.mock import patch, MagicMock
from web_search_mcp.reader import fetch_page


def test_fetch_page_success():
    """Test successful page fetching and content extraction."""
    with (
        patch("web_search_mcp.reader.http_client") as mock_client,
        patch("web_search_mcp.reader.trafilatura") as mock_trafilatura,
    ):
        # Mock HTTP client
        mock_response = MagicMock()
        mock_response.text = "<html><body><h1>Test</h1><p>Content</p></body></html>"
        mock_response.raise_for_status.return_value = None
        mock_response.headers = {}
        mock_client.get.return_value = mock_response

        # Mock trafilatura
        mock_trafilatura.extract.return_value = "Test Content"

        url = "https://example.com"
        result = fetch_page(url)

        assert result["url"] == url
        assert result["status"] == "success"
        assert "Test Content" in result["content"]
        assert "metadata" in result
        assert result["metadata"]["char_count"] == len("Test Content")
        mock_client.get.assert_called_once()
        mock_trafilatura.extract.assert_called_once()


def test_fetch_page_download_fails():
    """Test when the page download returns empty content."""
    with patch("web_search_mcp.reader.http_client") as mock_client:
        mock_response = MagicMock()
        mock_response.text = ""
        mock_response.raise_for_status.return_value = None
        mock_response.headers = {}
        mock_client.get.return_value = mock_response

        url = "https://example.com/empty"
        result = fetch_page(url)

        assert result["status"] == "error"
        assert "error" in result
        assert "Empty response" in result["error"]


def test_fetch_page_extraction_fails():
    """Test when content extraction returns None."""
    with (
        patch("web_search_mcp.reader.http_client") as mock_client,
        patch("web_search_mcp.reader.trafilatura") as mock_trafilatura,
    ):
        mock_response = MagicMock()
        mock_response.text = "<html><body></body></html>"
        mock_response.raise_for_status.return_value = None
        mock_response.headers = {}
        mock_client.get.return_value = mock_response

        mock_trafilatura.extract.return_value = None

        url = "https://example.com/empty"
        result = fetch_page(url)

        assert result["status"] == "empty"
        assert "error" in result
        assert "No readable text found" in result["error"]
        assert result["content"] is None


def test_fetch_page_generic_exception():
    """Test handling of a generic exception during fetching."""
    with patch("web_search_mcp.reader.http_client") as mock_client:
        mock_client.get.side_effect = Exception("Network timeout")

        url = "https://example.com/timeout"
        result = fetch_page(url)

        assert result["status"] == "error"
        assert "error" in result
        assert "Network timeout" in result["error"]


def test_fetch_page_with_metadata():
    """Test successful page fetching with metadata extraction using mode='extract'."""
    with (
        patch("web_search_mcp.reader.http_client") as mock_client,
        patch("web_search_mcp.reader.trafilatura") as mock_trafilatura,
    ):
        # Mock HTTP client
        mock_response = MagicMock()
        mock_response.text = "<html><head><title>Test Title</title></head><body><h1>Test</h1><p>Content</p></body></html>"
        mock_response.raise_for_status.return_value = None
        mock_response.headers = {}
        mock_client.get.return_value = mock_response

        # Mock metadata
        mock_metadata = MagicMock()
        mock_metadata.title = "Test Title"
        mock_metadata.author = "Test Author"
        mock_metadata.date = "2023-01-01"
        mock_metadata.description = "Test Description"
        mock_metadata.keywords = "test, keywords"
        mock_metadata.fingerprint = "abc123"

        # Mock trafilatura to return content and metadata (tuple)
        mock_trafilatura.extract.return_value = ("Test Content", mock_metadata)

        url = "https://example.com"
        result = fetch_page(url, mode="extract")

        assert result["url"] == url
        assert result["status"] == "success"
        assert "Test Content" in result["content"]
        assert "metadata" in result
        assert result["metadata"]["title"] == "Test Title"
        assert result["metadata"]["author"] == "Test Author"
        mock_client.get.assert_called_once()
        # Single call to trafilatura.extract with include_tables=True
        assert mock_trafilatura.extract.call_count == 1


def test_fetch_page_with_different_formats():
    """Test page fetching with different output formats."""
    with (
        patch("web_search_mcp.reader.http_client") as mock_client,
        patch("web_search_mcp.reader.trafilatura") as mock_trafilatura,
    ):
        # Mock HTTP client
        mock_response = MagicMock()
        mock_response.text = "<html><body><h1>Test</h1><p>Content</p></body></html>"
        mock_response.raise_for_status.return_value = None
        mock_response.headers = {}
        mock_client.get.return_value = mock_response

        # Test default format (text)
        mock_trafilatura.extract.return_value = "Test Content"

        url = "https://example.com"
        result = fetch_page(url)  # Uses default format

        assert result["url"] == url
        assert result["status"] == "success"
        assert "Test Content" in result["content"]
        mock_trafilatura.extract.assert_called_once()

        # Reset mock call count
        mock_trafilatura.extract.reset_mock()

        # Test markdown format
        mock_trafilatura.extract.return_value = "# Test\nContent"

        result = fetch_page(url, output_format="markdown")

        assert result["url"] == url
        assert "# Test" in result["content"]
        mock_trafilatura.extract.assert_called_once()

        # Reset for JSON test
        mock_trafilatura.extract.reset_mock()

        # Test JSON format
        mock_trafilatura.extract.reset_mock()
        mock_trafilatura.extract.return_value = '{"text": "JSON Content"}'
        result = fetch_page(url, output_format="json")
        assert result["status"] == "success"
        assert result["content"] == '{"text": "JSON Content"}'
        mock_trafilatura.extract.assert_called_once()

        # Test truncated JSON format
        mock_trafilatura.extract.reset_mock()
        # Large JSON string
        large_json = '{"text": "' + "A" * 500 + '"}'
        mock_trafilatura.extract.return_value = large_json
        # 10 tokens * 4 = 40 chars
        result = fetch_page(url, output_format="json", max_tokens=10)
        assert result["status"] == "success"
        # Check if it's valid JSON
        import json

        content_data = json.loads(result["content"])
        assert "text" in content_data
        assert len(content_data["text"]) <= 40
        assert result["metadata"]["truncated"] is True

        # Test JSON format with different shape (non-text field)
        mock_trafilatura.extract.reset_mock()
        other_shape_json = '{"other": "' + "B" * 500 + '"}'
        mock_trafilatura.extract.return_value = other_shape_json
        result = fetch_page(url, output_format="json", max_tokens=10)
        assert result["status"] == "success"
        # Should truncate to {"text": "..."} format
        import json

        content_data = json.loads(result["content"])
        assert "text" in content_data
        assert result["metadata"]["truncated"] is True

        # Test JSON format with list shape (small, fits in budget)
        mock_trafilatura.extract.reset_mock()
        list_json = '["item1", "item2"]'
        mock_trafilatura.extract.return_value = list_json
        result = fetch_page(url, output_format="json", max_tokens=10)
        assert result["status"] == "success"
        # Small list fits within budget, returned unchanged
        assert result["content"] == list_json
        assert result["metadata"]["truncated"] is False

        # Empty text should fall back to another meaningful field when truncated
        mock_trafilatura.extract.reset_mock()
        fallback_json = '{"text": "", "title": "Useful title", "other": "' + "C" * 500 + '"}'
        mock_trafilatura.extract.return_value = fallback_json
        result = fetch_page(url, output_format="json", max_tokens=10)
        content_data = json.loads(result["content"])
        assert content_data["text"] == "Useful title"
        assert result["metadata"]["truncated"] is True


def test_fetch_page_with_tables():
    """Test page fetching with tables included."""
    with (
        patch("web_search_mcp.reader.http_client") as mock_client,
        patch("web_search_mcp.reader.trafilatura") as mock_trafilatura,
    ):
        # Mock HTTP client
        mock_response = MagicMock()
        mock_response.text = (
            "<html><body><table><tr><td>Table</td></tr></table><p>Content</p></body></html>"
        )
        mock_response.raise_for_status.return_value = None
        mock_response.headers = {}
        mock_client.get.return_value = mock_response

        # Mock trafilatura
        mock_trafilatura.extract.return_value = "Content with tables"

        url = "https://example.com"
        result = fetch_page(url, include_tables=True)

        assert result["url"] == url
        assert result["status"] == "success"
        assert "Content with tables" in result["content"]
        # When include_tables=True, trafilatura is called twice (once for content, once for tables)
        assert mock_trafilatura.extract.call_count >= 1


def test_fetch_page_with_max_tokens():
    """Test page fetching with token limitation."""
    with (
        patch("web_search_mcp.reader.http_client") as mock_client,
        patch("web_search_mcp.reader.trafilatura") as mock_trafilatura,
    ):
        # Mock HTTP client
        mock_response = MagicMock()
        mock_response.text = "<html><body><p>" + "Content " * 1000 + "</p></body></html>"
        mock_response.raise_for_status.return_value = None
        mock_response.headers = {}
        mock_client.get.return_value = mock_response

        # Mock trafilatura with long content
        long_content = "Content " * 1000
        mock_trafilatura.extract.return_value = long_content

        url = "https://example.com"
        # 25 tokens * 4 = 100 chars
        result = fetch_page(url, max_tokens=25)

        assert result["url"] == url
        assert result["status"] == "success"
        assert len(result["content"]) <= 100  # Should be truncated to ~25 tokens * 4
        assert result["metadata"]["truncated"] is True
        mock_trafilatura.extract.assert_called_once()


def test_fetch_page_preview_mode():
    """Test preview mode returns short content with metadata."""
    with (
        patch("web_search_mcp.reader.http_client") as mock_client,
        patch("web_search_mcp.reader.trafilatura") as mock_trafilatura,
    ):
        mock_response = MagicMock()
        mock_response.text = "<html><body><p>" + "Long content " * 1000 + "</p></body></html>"
        mock_response.raise_for_status.return_value = None
        mock_response.headers = {}
        mock_client.get.return_value = mock_response

        # Mock metadata
        mock_metadata = MagicMock()
        mock_metadata.title = "Preview Title"
        mock_metadata.description = "Preview Description"

        mock_trafilatura.extract.return_value = ("Long content " * 100, mock_metadata)

        url = "https://example.com"
        result = fetch_page(url, mode="preview")

        assert result["url"] == url
        assert result["status"] == "success"
        assert result["content"] is not None
        assert len(result["content"]) <= 200  # Preview limited to 200 chars
        assert "metadata" in result
        assert result["metadata"]["title"] == "Preview Title"
        assert result["metadata"]["preview_only"] is True


def test_fetch_page_invalid_url():
    """Test that invalid URLs return errors."""
    # Test missing protocol
    result = fetch_page("example.com")
    assert result["status"] == "error"
    assert "must start with http" in result["error"]

    # Test empty URL
    result = fetch_page("")
    assert result["status"] == "error"
    assert "cannot be empty" in result["error"]

    # Test too-small token budget
    result = fetch_page("https://example.com", max_tokens=5)
    assert result["status"] == "error"
    assert "at least 10" in result["error"]


def test_fetch_page_unsupported_content_type():
    """Test that binary content types are rejected."""
    with patch("web_search_mcp.reader.http_client") as mock_client:
        mock_response = MagicMock()
        mock_response.text = "binary data"
        mock_response.raise_for_status.return_value = None
        mock_response.headers = {"content-type": "application/pdf"}
        mock_client.get.return_value = mock_response

        result = fetch_page("https://example.com/file.pdf")

        assert result["status"] == "error"
        assert "Unsupported content type" in result["error"]
        assert "application/pdf" in result["error"]
