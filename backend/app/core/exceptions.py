"""Domain exceptions mapped to HTTP responses in app.main."""


class NotFoundError(Exception):
    """Requested entity does not exist."""


class ConflictError(Exception):
    """Request conflicts with existing data (e.g. duplicate item/event)."""


class InvalidInputError(Exception):
    """Input is syntactically valid but violates a business rule."""
