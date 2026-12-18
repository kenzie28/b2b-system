"""PostError: how every flow reports a request it will not carry out, and its small helpers."""

from core.models import ReferenceDocument


class PostError(Exception):
    """A post that fails a check. The transaction rolls back; nothing is written."""

    def __init__(self, message, *, errors=None, payload=None, status=400):
        super().__init__(message)
        self.message = message
        self.errors = errors or []
        self.payload = payload
        self.status = status

    def body(self):
        body = {'detail': self.message, 'errors': self.errors}
        if self.payload is not None:
            body.update(self.payload)
        return body


def raise_if(errors, message='Periksa isian yang ditandai.'):
    """Raise a PostError carrying ``errors`` when there are any."""
    if errors:
        raise PostError(message, errors=errors)


def new_document(code, user):
    """ReferenceDocument.buat, with its ValueError (an unknown code) raised as a PostError."""
    try:
        return ReferenceDocument.buat(code, user)
    except ValueError as exc:
        raise PostError(str(exc)) from exc
