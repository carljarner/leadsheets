"""What the data modules raise when a request can't be answered. app.py turns
both into a response, so the routes needn't catch them."""


class NotFound(KeyError):
    """There's no such thing (or the id can't be one): a 404."""


class Refused(ValueError):
    """What was sent can't be stored: a 400 with the message, which the page
    shows as it is, so write it for a person."""
