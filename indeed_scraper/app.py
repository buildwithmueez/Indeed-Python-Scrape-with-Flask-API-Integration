import os
import subprocess
import sys

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_migrate import Migrate

from .models import Job, db


def start_crawl(job_id):
    """Run the crawl in its own process and return immediately.

    Twisted's reactor can't be restarted, so a crawl can't share the API process.
    """
    subprocess.Popen([sys.executable, "-m", "indeed_scraper.runner", str(job_id)])


def create_app(config=None):
    load_dotenv()
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
        "DATABASE_URL", "mysql+pymysql://root@localhost:3306/indeed_scraper"
    )
    app.config.update(config or {})
    db.init_app(app)
    Migrate(app, db)

    @app.post("/jobcreate")
    def job_create():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(status="error", message="Send a JSON object"), 400

        job = Job(
            keyword=data.get("keyword", "software engineer"),
            location=data.get("location", "California"),
            status="started",
        )
        db.session.add(job)
        db.session.commit()

        try:
            start_crawl(job.id)
        except OSError:
            app.logger.exception("Could not start the crawl for job %s", job.id)
            job.status = "failed"
            db.session.commit()
            return jsonify(status="error", job_id=job.id, message="Could not start the crawl"), 500

        return jsonify(status="success", job_id=job.id), 202

    @app.post("/jobget")
    def job_get():
        data = request.get_json(silent=True)
        job_id = data.get("jobid") if isinstance(data, dict) else None
        if not isinstance(job_id, int):
            return jsonify(status="error", message="jobid must be an integer"), 400

        job = db.session.get(Job, job_id)
        if job is None:
            return jsonify(status="error", message=f"No job with id {job_id}"), 404
        return jsonify(status="success", job_details=job.to_dict())

    return app
