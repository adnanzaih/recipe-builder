import base64
import binascii
import hashlib
import hmac
import re
import secrets


MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_BYTES = 1024
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_USERNAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{2,63}\Z")
_DUMMY_SALT = bytes(16)


def normalize_username(username: str) -> str:
    if len(username) > 64:
        raise ValueError("Usernames cannot exceed 64 characters.")
    normalized = username.strip()
    if not _USERNAME_PATTERN.fullmatch(normalized):
        raise ValueError(
            "Usernames must be 3-64 characters and use only letters, numbers, "
            "periods, underscores, or hyphens."
        )
    return normalized.lower()


def validate_password(password: str) -> None:
    if len(password) > MAX_PASSWORD_BYTES:
        raise ValueError("Passwords cannot exceed 1024 bytes.")
    password_bytes = password.encode("utf-8")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError("Passwords must be at least 12 characters long.")
    if len(password_bytes) > MAX_PASSWORD_BYTES:
        raise ValueError("Passwords cannot exceed 1024 bytes.")


def hash_password(password: str) -> str:
    validate_password(password)
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
        maxmem=32 * 1024 * 1024,
    )
    return "$".join(
        (
            "scrypt",
            str(_SCRYPT_N),
            str(_SCRYPT_R),
            str(_SCRYPT_P),
            base64.b64encode(salt).decode("ascii"),
            base64.b64encode(digest).decode("ascii"),
        )
    )


_DUMMY_HASH = hashlib.scrypt(
    b"not-a-real-password",
    salt=_DUMMY_SALT,
    n=_SCRYPT_N,
    r=_SCRYPT_R,
    p=_SCRYPT_P,
    dklen=_SCRYPT_DKLEN,
    maxmem=32 * 1024 * 1024,
)


def verify_password(password: str, encoded_hash: str | None) -> bool:
    if len(password) > MAX_PASSWORD_BYTES:
        password_bytes = b""
        password_is_valid = False
    else:
        try:
            password_bytes = password.encode("utf-8")
        except UnicodeEncodeError:
            password_bytes = b""
            password_is_valid = False
        else:
            password_is_valid = len(password_bytes) <= MAX_PASSWORD_BYTES

    salt = _DUMMY_SALT
    expected_digest = _DUMMY_HASH
    record_is_valid = False
    if encoded_hash is not None:
        parts = encoded_hash.split("$")
        if len(parts) == 6:
            algorithm, n_text, r_text, p_text, salt_text, digest_text = parts
            if (
                algorithm == "scrypt"
                and n_text == str(_SCRYPT_N)
                and r_text == str(_SCRYPT_R)
                and p_text == str(_SCRYPT_P)
            ):
                try:
                    stored_salt = base64.b64decode(salt_text, validate=True)
                    stored_digest = base64.b64decode(digest_text, validate=True)
                except (ValueError, binascii.Error):
                    pass
                else:
                    if len(stored_salt) == 16 and len(stored_digest) == _SCRYPT_DKLEN:
                        salt = stored_salt
                        expected_digest = stored_digest
                        record_is_valid = True

    candidate = hashlib.scrypt(
        password_bytes,
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
        maxmem=32 * 1024 * 1024,
    )
    digest_matches = hmac.compare_digest(candidate, expected_digest)
    return password_is_valid and record_is_valid and digest_matches
