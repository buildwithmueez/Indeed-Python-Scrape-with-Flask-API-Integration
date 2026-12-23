import json
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest
from scrapy.http import HtmlResponse

from indeed_scraper.spider import IndeedSpider, split_pay_and_type


@pytest.fixture
def spider(monkeypatch):
    monkeypatch.setenv("SCRAPEOPS_API_KEY", "test-key")
    monkeypatch.setenv("MAX_RESULTS", "50")
    spider = IndeedSpider(keyword="C++ developer", location="New York")
    spider.crawler = SimpleNamespace(stats=SimpleNamespace(inc_value=lambda key: None))
    return spider


def page(body):
    return HtmlResponse("https://example.com", body=body, encoding="utf-8")


def search_page(cards, total):
    data = {"metaData": {"mosaicProviderJobCardsModel": {
        "results": cards, "tierSummaries": [{"jobCount": total}]}}}
    return page(
        '<script>window.mosaic.providerData["mosaic-provider-jobcards"]='
        + json.dumps(data) + ";</script>"
    )


def target(request):
    return parse_qs(urlparse(request.url).query)["url"][0]


def test_search_url_survives_the_proxy(spider):
    query = parse_qs(urlparse(target(spider.search_request(20))).query)
    assert query["q"] == ["C++ developer"]
    assert query["l"] == ["New York"]
    assert query["start"] == ["20"]


@pytest.mark.parametrize("total,pages", [(8, 0), (25, 2), (400, 4), (5000, 4)])
def test_first_page_queues_the_rest_up_to_the_limit(spider, total, pages):
    requests = list(spider.parse_search(search_page([{"jobkey": "abc"}], total), offset=0))
    assert "jk=abc" in target(requests[0])
    assert len(requests) == 1 + pages


def test_page_without_job_data_yields_nothing(spider):
    assert list(spider.parse_search(page("<h1>Blocked</h1>"), offset=0)) == []


def test_parse_job(spider):
    data = {"jobInfoWrapperModel": {"jobInfoModel": {"sanitizedJobDescription": "<p>Hi</p>"}}}
    html = (
        '<div data-testid="inlineHeader-companyLocation"><div>Austin, TX</div></div>'
        '<div class="css-tvvxwd ecydgvn1">$1,200 - $1,700 a week</div>'
        '<div class="css-tvvxwd ecydgvn1">Full-time</div>'
        f"<script>window._initialData={json.dumps(data)};</script>"
    )
    card = {"jobkey": "abc", "title": "Engineer", "company": "Acme"}
    [item] = spider.parse_job(page(html), card=card, position=3)
    assert item == {
        "position": 3, "jobkey": "abc", "jobTitle": "Engineer", "company": "Acme",
        "location": ["Austin, TX"], "salary": "$1,200 - $1,700 a week",
        "jobType": ["Full-time"], "benefits": [], "jobDescription": "<p>Hi</p>",
    }


def test_split_without_salary():
    assert split_pay_and_type(["Full-time", "Day shift"]) == (None, ["Full-time", "Day shift"])
