"""Помилки REST API повертаються у форматі JSON із відповідним кодом стану HTTP."""
from flask import jsonify
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException

from . import api_bp


def error_response(status: int, message: str):
    return jsonify({"error": {"status": status, "message": message}}), status


@api_bp.errorhandler(CSRFError)
def csrf_error(error):
    return error_response(400, "Відсутній або недійсний CSRF-токен.")


def http_error(error: HTTPException):
    return error_response(error.code, error.description)


# Обробники для конкретних кодів мають пріоритет над загальними обробниками застосунку (404.html тощо)
for status_code in (400, 401, 403, 404, 405, 413):
    api_bp.register_error_handler(status_code, http_error)
