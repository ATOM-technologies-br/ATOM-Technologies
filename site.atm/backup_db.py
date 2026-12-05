import base64
import os
import secrets
import shutil
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


def configured_key():
    key = os.getenv("DATA_ENCRYPTION_KEY")
    if not key:
        key_path = Path(os.getenv("ATOM_DATA_KEY_PATH", str(ROOT / "data" / ".encryption.key")))
        if key_path.is_file():
            key = key_path.read_text(encoding="ascii").strip()
    if not key:
        raise RuntimeError("Set DATA_ENCRYPTION_KEY before creating backups.")
    try:
        decoded = base64.urlsafe_b64decode(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as error:
        raise RuntimeError("DATA_ENCRYPTION_KEY is invalid.") from error
    if len(decoded) != 32:
        raise RuntimeError("DATA_ENCRYPTION_KEY is invalid.")
    return decoded


def encrypt_file(source_path, target_path, key):
    nonce = secrets.token_bytes(12)
    encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(b"ATOMBACKUPv1")
    ciphertext_path = target_path.with_suffix(target_path.suffix + ".tmp")
    try:
        with source_path.open("rb") as source, ciphertext_path.open("xb") as ciphertext:
            if os.name == "posix":
                ciphertext_path.chmod(0o600)
            while True:
                chunk = source.read(1024 * 1024)
                if not chunk:
                    break
                ciphertext.write(encryptor.update(chunk))
            ciphertext.write(encryptor.finalize())

        with target_path.open("xb") as encrypted_backup:
            if os.name == "posix":
                target_path.chmod(0o600)
            encrypted_backup.write(b"ATOMBACKUPv1" + nonce + encryptor.tag)
            with ciphertext_path.open("rb") as ciphertext:
                shutil.copyfileobj(ciphertext, encrypted_backup)
        return target_path
    finally:
        ciphertext_path.unlink(missing_ok=True)


def create_backup():
    database_path = Path(os.getenv("ATOM_DB_PATH", str(ROOT / "data" / "atom.db"))).resolve()
    backup_dir_value = os.getenv("ATOM_BACKUP_DIR")
    if not backup_dir_value:
        raise RuntimeError("Set ATOM_BACKUP_DIR to a private directory outside the project.")
    backup_dir = Path(backup_dir_value).expanduser().resolve()
    if backup_dir == ROOT or ROOT in backup_dir.parents:
        raise RuntimeError("Backups must be stored outside the application directory.")
    if not database_path.is_file():
        raise FileNotFoundError(f"Database does not exist: {database_path}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        backup_dir.chmod(0o700)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    final_path = backup_dir / f"atom-{timestamp}.sqlite3.enc"
    temporary_database = None
    temporary_encrypted = final_path.with_suffix(final_path.suffix + ".pending")
    try:
        with tempfile.NamedTemporaryFile(prefix=".atom-backup-", suffix=".sqlite3",
                                         dir=backup_dir, delete=False) as temp_file:
            temporary_database = Path(temp_file.name)
        if os.name == "posix":
            temporary_database.chmod(0o600)

        source = sqlite3.connect(database_path)
        destination = sqlite3.connect(temporary_database)
        try:
            source.backup(destination)
            check = destination.execute("PRAGMA integrity_check").fetchone()[0]
            if check != "ok":
                raise RuntimeError(f"Database backup integrity check failed: {check}")
        finally:
            destination.close()
            source.close()

        key = configured_key()
        encrypt_file(temporary_database, temporary_encrypted, key)
        os.replace(temporary_encrypted, final_path)
        if os.name == "posix":
            final_path.chmod(0o600)

        cutoff = datetime.now(timezone.utc) - timedelta(days=30)
        for old_backup in backup_dir.glob("atom-*.sqlite3.enc"):
            if old_backup == final_path or not old_backup.is_file():
                continue
            modified_at = datetime.fromtimestamp(old_backup.stat().st_mtime, timezone.utc)
            if modified_at < cutoff:
                old_backup.unlink()
        return final_path
    finally:
        if temporary_database is not None:
            temporary_database.unlink(missing_ok=True)
        temporary_encrypted.unlink(missing_ok=True)


if __name__ == "__main__":
    print(create_backup())
