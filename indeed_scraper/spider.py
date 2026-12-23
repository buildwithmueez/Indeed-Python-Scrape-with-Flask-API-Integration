"""Indeed spider.

The crawl approach (reading the JSON embedded in Indeed's pages) follows the
ScrapeOps tutorial project: python-scrapy-playbook/indeed-python-scrapy-scraper.
"""

import json
import os
import re
from urllib.parse import urlencode

import scrapy

PROXY_URL = "https://proxy.scrapeops.io/v1/?"
RESULTS_PER_PAGE = 10

SEARCH_DATA = re.compile(r'window\.mosaic\.providerData\["mosaic-provider-jobcards"\]=(\{.+?\});')
JOB_DATA = re.compile(r"_initialData=(\{.+?\});")
SALARY = re.compile(r"[$£€]|\b(an hour|a day|a week|a month|a year)\b")


def split_pay_and_type(labels):
    """Indeed renders pay and job type as one row of labels. Tell them apart."""
    salary = next((label for label in labels if SALARY.search(label)), None)
    return salary, [label for label in labels if not SALARY.search(label)]


class IndeedSpider(scrapy.Spider):
    name = "indeed"
    custom_settings = {
        "CONCURRENT_REQUESTS": 1,  # ScrapeOps free plan limit
        "ROBOTSTXT_OBEY": False,
    }

    def __init__(self, keyword="software engineer", location="California", **kwargs):
        super().__init__(**kwargs)
        self.keyword = keyword
        self.location = location
        self.max_results = int(os.getenv("MAX_RESULTS", "50"))
        self.api_key = os.getenv("SCRAPEOPS_API_KEY")
        if not self.api_key:
            raise ValueError("SCRAPEOPS_API_KEY is not set")

    def proxied(self, url):
        # The target must be encoded as one value. Otherwise its own query string
        # (location, page offset) is read as parameters of the proxy and lost.
        return PROXY_URL + urlencode({"api_key": self.api_key, "url": url})

    def search_request(self, offset):
        query = urlencode({"q": self.keyword, "l": self.location, "filter": 0, "start": offset})
        return scrapy.Request(
            self.proxied(f"https://www.indeed.com/jobs?{query}"),
            callback=self.parse_search,
            cb_kwargs={"offset": offset},
        )

    async def start(self):
        yield self.search_request(0)

    def parse_search(self, response, offset):
        match = SEARCH_DATA.search(response.text)
        if not match:
            self.logger.error("No job data on search page at offset %s", offset)
            return

        model = json.loads(match.group(1))["metaData"]["mosaicProviderJobCardsModel"]
        self.crawler.stats.inc_value("indeed/search_pages")

        for position, card in enumerate(model["results"]):
            if card.get("jobkey"):
                query = urlencode({"viewtype": "embedded", "jk": card["jobkey"]})
                yield scrapy.Request(
                    self.proxied(f"https://www.indeed.com/viewjob?{query}"),
                    callback=self.parse_job,
                    cb_kwargs={"card": card, "position": offset + position},
                )

        if offset == 0:
            total = sum(tier["jobCount"] for tier in model["tierSummaries"])
            for next_offset in range(RESULTS_PER_PAGE, min(total, self.max_results), RESULTS_PER_PAGE):
                yield self.search_request(next_offset)

    def parse_job(self, response, card, position):
        match = JOB_DATA.search(response.text)
        if not match:
            self.logger.error("No job data for %s", card["jobkey"])
            return

        job = json.loads(match.group(1))["jobInfoWrapperModel"]["jobInfoModel"]
        labels = response.xpath('//div[@class="css-tvvxwd ecydgvn1"]/text()').getall()
        salary, job_type = split_pay_and_type(labels)

        yield {
            "position": position,
            "jobkey": card["jobkey"],
            "jobTitle": card.get("title"),
            "company": card.get("company"),
            "location": response.xpath(
                '//div[@data-testid="inlineHeader-companyLocation"]/div/text()'
            ).getall(),
            "salary": salary,
            "jobType": job_type,
            "benefits": response.xpath(
                '//div[@class="css-1oelwk6 eu4oa1w0"]/div[@class="css-k3ey05 eu4oa1w0"]//li/text()'
            ).getall(),
            "jobDescription": job.get("sanitizedJobDescription", ""),
        }
