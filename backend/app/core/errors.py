"""Errors that are safe to show to a user."""


class ClemError(Exception):
    status = 400

    def __init__(self, message: str, code: str = "bad_request"):
        super().__init__(message)
        self.message = message
        self.code = code
        self.details: dict = {}  # more to show, such as the current card


class NotFound(ClemError):
    status = 404

    def __init__(self, what: str):
        super().__init__(f"{what} was not found.", "not_found")


class NotAllowed(ClemError):
    status = 403

    def __init__(self, message: str):
        super().__init__(message, "not_allowed")


class Conflict(ClemError):
    status = 409

    def __init__(self, message: str, code: str = "conflict"):
        super().__init__(message, code)
