# Indeed scraper with a Flask API

Start an Indeed search over HTTP, let it crawl in the background, and fetch the listings by job ID. Built with Scrapy, Flask and MySQL.

```
POST /jobcreate ──> row in MySQL (started) ──> crawl in its own process
                                                   │  Indeed, through ScrapeOps
POST /jobget    <── status + listings      <───────┘  completed | failed
```

## Design notes

- **Each crawl is a separate process.** Scrapy runs on Twisted, whose reactor can't be restarted, so a second crawl inside the Flask process would fail. A process per crawl avoids that, and a crash can't take the API down.
- **Read the embedded JSON where possible.** Indeed ships its search results as JSON inside a script tag. That changes less often than the page's generated CSS classes. Salary, job type and benefits still come from CSS selectors.
- **"Finished" doesn't mean "worked".** A blocked page still ends the crawl normally. A job is marked `completed` only if at least one search page was parsed.

## Setup

You need Python 3.10+, MySQL and a [ScrapeOps](https://scrapeops.io) API key.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # add your ScrapeOps key and database URL
mysql -u root -e "CREATE DATABASE indeed_scraper"
flask --app indeed_scraper.app db upgrade
flask --app indeed_scraper.app run
```

| Variable | Default | |
|---|---|---|
| `SCRAPEOPS_API_KEY` | none | Required |
| `DATABASE_URL` | local MySQL, `indeed_scraper` | Any SQLAlchemy URL; SQLite works for a quick try |
| `MAX_RESULTS` | `50` | Limits how many search pages are crawled |

## API

**`POST /jobcreate`** returns `202` straight away.

```bash
curl -X POST localhost:5000/jobcreate -H 'Content-Type: application/json' \
  -d '{"keyword": "python developer", "location": "New York"}'
# {"job_id": 1, "status": "success"}
```

**`POST /jobget`** returns the status, plus the listings once the job is `completed`.

```bash
curl -X POST localhost:5000/jobget -H 'Content-Type: application/json' -d '{"jobid": 1}'
```

```json
{
  "status": "success",
  "job_details": {
    "id": 1,
    "keyword": "python developer",
    "location": "New York",
    "status": "completed",
    "json_data": [
      {
        "position": 0,
        "jobkey": "3c5dda19ff87d5b3",
        "jobTitle": "Python Developer",
        "company": "Example Co",
        "location": ["New York, NY"],
        "salary": "$1,200 - $1,700 a week",
        "jobType": ["Full-time"],
        "benefits": ["401(k)", "Health insurance"],
        "jobDescription": "<div>…</div>"
      }
    ]
  }
}
```

To run the spider without the API or a database, export `SCRAPEOPS_API_KEY` and use Scrapy directly:

```bash
scrapy runspider indeed_scraper/spider.py -a keyword="C++" -a location="New York" -O output.json
```

## Layout

```
indeed_scraper/
  app.py       Flask app and endpoints
  runner.py    runs one crawl and stores the outcome
  spider.py    search pages, job pages, parsing
  models.py    the jobs table
migrations/    Alembic migrations
tests/         run against a local fake Indeed; no key needed
```

Run the tests with `pip install -r requirements-dev.txt && pytest`.

## Limitations

- Written against Indeed's pages as of January 2024. The parser is tested on fixtures, not on the live site, so expect to update the CSS selectors in `spider.py`.
- There is no queue: every `/jobcreate` starts a crawl immediately. Add a worker queue before exposing this to real traffic.
- If a crawl process is killed, its job stays `started`.
- The API has no authentication. Keep it on a private network.
- Check Indeed's terms before you run this.

## Credits

Built by [Mueez](https://github.com/buildwithmueez) and Ejaz Ahmad. The crawl approach started from the [ScrapeOps Indeed tutorial](https://github.com/python-scrapy-playbook/indeed-python-scrapy-scraper).
