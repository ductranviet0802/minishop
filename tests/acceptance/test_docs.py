import os
from html.parser import HTMLParser
from urllib.parse import urlsplit

import pytest
from openapi_spec_validator import validate

from tests.support import OPERATIONS


class SwaggerAssets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "script" and "src" in attributes:
            self.paths.append((attributes["src"], "javascript"))
        if tag == "link" and attributes.get("rel") == "stylesheet":
            self.paths.append((attributes["href"], "text/css"))


def test_operational_health_and_swagger(root_client):
    assert root_client.get("/health/live").status_code == 200
    assert root_client.get("/health/ready").status_code == 200
    docs = root_client.get("/docs")
    assert docs.status_code == 200
    assert "Swagger UI" in docs.text
    assert "/openapi.json" in docs.text
    html = SwaggerAssets()
    html.feed(docs.text)
    assert {asset_type for _, asset_type in html.paths} == {"javascript", "text/css"}
    for path, asset_type in html.paths:
        url = urlsplit(path)
        assert not url.scheme and not url.netloc and url.path.startswith("/")
        asset = root_client.get(path)
        assert asset.status_code == 200
        assert asset_type in asset.headers["content-type"]

    schema = root_client.get("/openapi.json")
    assert schema.status_code == 200
    spec = schema.json()
    validate(spec)
    assert {
        operation["operationId"]
        for path in spec["paths"].values()
        for operation in path.values()
    } == {operation[0] for operation in OPERATIONS.values()}


def test_swagger_try_it_out(root_client, origin):
    if os.getenv("BROWSER_SMOKE") != "1":
        pytest.skip("Enable BROWSER_SMOKE in a runner with Playwright Chromium installed")
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(origin + "/docs")
        operation = page.locator("#operations-Products-listProducts")
        operation.locator(".opblock-summary-control").click()
        operation.get_by_role("button", name="Try it out").click()
        operation.get_by_role("textbox").fill("MUG-01")
        with page.expect_response(origin + "/api/v1/products?sku=MUG-01") as request:
            operation.get_by_role("button", name="Execute").click()
        response = request.value
        assert response.status == 200
        assert (response.json()["items"][0]["sku"], response.json()["total"]) == ("MUG-01", 1)
        expect(operation.locator(".live-responses-table")).to_contain_text("Mini Shop Mug")
        browser.close()
