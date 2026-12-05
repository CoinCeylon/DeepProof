"""Local prototype key management. Never regenerate a missing existing key."""
import os
import stat
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def load_key(path: Path) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
            raise RuntimeError('Unsafe witness key permissions')
        key = stream.read(33)
    if len(key) != 32:
        raise RuntimeError('Invalid witness key')
    return key


def initialize_key(path: Path) -> None:
    """Explicit first-time setup only; never overwrite or recover automatically."""
    info = path.parent.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise RuntimeError('Unsafe witness key directory')
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(AESGCM.generate_key(bit_length=256))
        stream.flush()
        os.fsync(stream.fileno())
