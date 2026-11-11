"""Safe domain exceptions used across MedCrypt layers.

User-facing messages are written in Indonesian because the prototype UI is.
None of them may contain patient data, passwords, keys, or payload bytes.
"""

from __future__ import annotations


class MedCryptError(Exception):
    """Base class for expected, safely reportable MedCrypt failures."""


class ImageValidationError(MedCryptError):
    """The image is unsupported, malformed, or exceeds a safety bound."""


class UnsupportedPayloadError(MedCryptError):
    """No readable MedCrypt v2 public header exists in this image."""


class AuthenticationError(MedCryptError):
    """AES-GCM rejected the payload.

    The cause is deliberately not distinguished: a wrong password, a changed
    pixel, a changed header, and a payload moved to another image all end
    here, and no plaintext is ever returned.
    """


class CorruptedPayloadError(MedCryptError):
    """An authenticated payload is not a well-formed expertise document."""


class InsufficientCapacityError(MedCryptError):
    """The RONI cannot hold the public header plus the encrypted body."""


class MaskApprovalRequiredError(MedCryptError):
    """Encoding was requested before the ROI/RONI mask was reviewed."""


class DependencyUnavailableError(MedCryptError):
    """An approved runtime dependency needed for processing is absent."""
