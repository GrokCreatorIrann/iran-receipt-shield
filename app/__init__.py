from flask import Flask, jsonify

from . import config, db, meta
from .util import ApiError


def create_app(testing=False):
    app = Flask(__name__)
    app.json.ensure_ascii = False
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_IMAGE_BYTES + 512 * 1024
    app.config["TESTING"] = testing

    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    config.IMG_DIR.mkdir(parents=True, exist_ok=True)
    db.init()

    from .api import bp

    app.register_blueprint(bp)

    def err(status, code, message):
        return jsonify({"error": {"code": code, "message": message}}), status

    @app.after_request
    def _headers(resp):
        resp.headers["X-Powered-By"] = f"{meta.PROJECT_NAME}/{meta.VERSION} ({meta.AUTHOR})"
        return resp

    @app.errorhandler(ApiError)
    def _api_error(e):
        return err(e.status, e.code, e.message)

    @app.errorhandler(404)
    def _404(e):
        return err(404, "not_found", "route not found")

    @app.errorhandler(405)
    def _405(e):
        return err(405, "method_not_allowed", "method not allowed")

    @app.errorhandler(413)
    def _413(e):
        return err(413, "image_too_large", "request is too large")

    @app.errorhandler(Exception)
    def _500(e):
        if app.config["TESTING"]:
            raise e
        app.logger.exception("unhandled error")
        return err(500, "internal_error", "internal error")

    if config.RUN_JOBS and not testing:
        from . import jobs

        jobs.start()
    return app
