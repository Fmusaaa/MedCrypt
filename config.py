"""Central protocol constants and safety limits for MedCrypt v2."""

from __future__ import annotations

PROTOCOL_MAGIC = b"MDC2"
PROTOCOL_VERSION = 2
# Bound into the image fingerprint so a future mask change cannot silently
# authenticate against a v2 payload.
MASK_ALGORITHM_VERSION = 2

# Lossless containers accepted as encode input. JPEG is rejected everywhere.
SUPPORTED_INPUT_FORMATS = frozenset({"PNG", "BMP", "TIFF"})
STEGO_OUTPUT_FORMAT = "PNG"

SALT_BYTES = 16
AES_KEY_BYTES = 32
GCM_NONCE_BYTES = 12
GCM_TAG_BYTES = 16

# MAGIC(4) | version(1) | flags(1) | salt(16) | nonce(12) | body length(4)
HEADER_BYTES = 38
HEADER_BITS = HEADER_BYTES * 8

MIN_PASSWORD_CHARS = 12
MAX_PASSWORD_BYTES = 1_024

# Argon2id profiles. The standard profile is the application default; the
# OWASP-minimum profile (19 MiB, t=2, p=1) is the lowest setting v2 accepts
# and is used by tests and batch experiments. PBKDF2 is a versioned
# compatibility alternative only.
ARGON2_STANDARD_TIME_COST = 3
ARGON2_STANDARD_MEMORY_KIB = 64 * 1024
ARGON2_MINIMUM_TIME_COST = 2
ARGON2_MINIMUM_MEMORY_KIB = 19 * 1024
ARGON2_PARALLELISM = 1
PBKDF2_ITERATIONS = 600_000

# 4096 x 4096 admits full-resolution DX chest radiographs while bounding the
# temporary mask and position arrays of a desktop prototype.
MAX_IMAGE_PIXELS = 4_096 * 4_096
MIN_IMAGE_SIDE = 32
MAX_BODY_BYTES = 4 * 1024 * 1024
# Upper bound for the decompressed expertise document (zlib bomb guard).
MAX_DOCUMENT_BYTES = 1 * 1024 * 1024
MAX_SHORT_FIELD_LENGTH = 128
MAX_TEXT_FIELD_LENGTH = 4_096

# Anatomical mask geometry, as fractions of the image width.
ROI_MARGIN_FRACTION = 0.02
MARKER_MARGIN_FRACTION = 0.01
