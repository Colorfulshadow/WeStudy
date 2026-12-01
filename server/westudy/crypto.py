"""模型密钥加密保存：数据库里只有密文，解密用的 secret.key 放在数据目录里。"""

from __future__ import annotations

import contextlib

from cryptography.fernet import Fernet, InvalidToken

from .config import get_config


def _fernet() -> Fernet:
    path = get_config().data_dir / "secret.key"
    if not path.exists():
        with contextlib.suppress(FileExistsError), open(path, "xb") as file:
            file.write(Fernet.generate_key())
        with contextlib.suppress(OSError):
            path.chmod(0o600)
    return Fernet(path.read_bytes().strip())


def encrypt(text: str) -> str:
    return _fernet().encrypt(text.encode()).decode() if text else ""


def decrypt(token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        # secret.key 被换掉或删掉了：当作没有密钥，让用户重新填一次
        return ""
