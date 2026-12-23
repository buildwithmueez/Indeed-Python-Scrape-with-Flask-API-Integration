"""Crawl one job and store the result. Started by the API as a separate process."""

import logging
import sys

from scrapy import signals
from scrapy.crawler import CrawlerProcess

from .app import create_app
from .models import Job, db
from .spider import IndeedSpider

log = logging.getLogger(__name__)


def crawl(keyword, location):
    items = []

    # Scrapy keeps only a weak reference to handlers, so a lambda would be dropped.
    def collect(item):
        items.append(dict(item))

    process = CrawlerProcess()
    crawler = process.create_crawler(IndeedSpider)
    crawler.signals.connect(collect, signal=signals.item_scraped)
    process.crawl(crawler, keyword=keyword, location=location)
    process.start()

    # A blocked or changed page still ends the crawl normally, so "finished" is
    # not enough: at least one search page must have been parsed.
    if not crawler.stats.get_value("indeed/search_pages"):
        raise RuntimeError("No search page could be parsed")
    return items


def run(job_id):
    app = create_app()
    with app.app_context():
        job = db.session.get(Job, job_id)
        keyword, location = job.keyword, job.location
        db.session.remove()  # don't hold a connection open during the crawl

        try:
            items, status = crawl(keyword, location), "completed"
        except Exception:
            log.exception("Job %s failed", job_id)
            items, status = None, "failed"

        job = db.session.get(Job, job_id)
        job.json_data, job.status = items, status
        db.session.commit()


if __name__ == "__main__":
    run(int(sys.argv[1]))
