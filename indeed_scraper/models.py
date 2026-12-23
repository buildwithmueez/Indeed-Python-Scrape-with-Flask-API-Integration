from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Job(db.Model):
    __tablename__ = "jobs"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    keyword = db.Column(db.String(255), nullable=False)
    location = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="started")
    json_data = db.Column(db.JSON)

    def to_dict(self):
        return {
            "id": self.id,
            "keyword": self.keyword,
            "location": self.location,
            "status": self.status,
            "json_data": self.json_data,
        }
