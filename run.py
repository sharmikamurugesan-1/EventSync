import os
from dotenv import load_dotenv

load_dotenv()

from app import create_app
from app.extensions import db
from app.services.seed_service import ensure_roles_and_settings

app = create_app(os.environ.get("FLASK_ENV", "development"))

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        ensure_roles_and_settings()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=app.config.get("DEBUG", False))
