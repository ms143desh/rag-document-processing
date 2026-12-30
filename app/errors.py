class AppError(Exception):
    status_code = 500
    error = "internal_error"

    def __init__(self, detail: str | None = None):
        super().__init__(detail or self.error)
        self.detail = detail


class BadRequestError(AppError):
    status_code = 400
    error = "bad_request"


class UnauthorizedError(AppError):
    status_code = 401
    error = "unauthorized"


class NotFoundError(AppError):
    status_code = 404
    error = "not_found"


class PayloadTooLargeError(AppError):
    status_code = 413
    error = "payload_too_large"


class LLMProviderError(AppError):
    status_code = 502
    error = "llm_provider_error"


class LLMTimeoutError(AppError):
    status_code = 504
    error = "llm_timeout"
