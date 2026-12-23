import pytest

from indeed_scraper import app as app_module
from indeed_scraper import runner
from indeed_scraper.models import Job, db


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    app = app_module.create_app()
    with app.app_context():
        db.create_all()
    return app


def create(app, monkeypatch):
    monkeypatch.setattr(app_module, "start_crawl", lambda job_id: None)
    return app.test_client().post("/jobcreate", json={"keyword": "python", "location": "Texas"})


def test_create_then_get(app, monkeypatch):
    created = create(app, monkeypatch)
    assert created.status_code == 202
    got = app.test_client().post("/jobget", json={"jobid": created.json["job_id"]})
    assert got.json["job_details"]["keyword"] == "python"
    assert got.json["job_details"]["status"] == "started"


def test_bad_requests(app):
    client = app.test_client()
    assert client.post("/jobcreate", data="nope").status_code == 400
    assert client.post("/jobget", json={}).status_code == 400
    assert client.post("/jobget", json={"jobid": 99}).status_code == 404


@pytest.mark.parametrize("fails", [False, True])
def test_runner_stores_the_outcome(app, monkeypatch, fails):
    job_id = create(app, monkeypatch).json["job_id"]

    def crawl(keyword, location):
        if fails:
            raise RuntimeError("blocked")
        return [{"jobkey": "abc"}]

    monkeypatch.setattr(runner, "crawl", crawl)
    runner.run(job_id)
    with app.app_context():
        job = db.session.get(Job, job_id)
        assert (job.status, job.json_data) == (
            ("failed", None) if fails else ("completed", [{"jobkey": "abc"}])
        )
