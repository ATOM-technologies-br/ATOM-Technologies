import argparse
import os
import sqlite3
import tempfile
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from dotenv import load_dotenv

from backup_db import ROOT, configured_key, create_backup

load_dotenv(ROOT / ".env")
BACKUP_MAGIC = b"ATOMBACKUPv1"
BACKUP_HEADER_SIZE = len(BACKUP_MAGIC) + 12 + 16


def decrypt_backup(backup_path, output_path, key):
    with backup_path.open("rb") as encrypted:
        header = encrypted.read(BACKUP_HEADER_SIZE)
        if len(header) != BACKUP_HEADER_SIZE or not header.startswith(BACKUP_MAGIC):
            raise ValueError("This is not a supported ATOM encrypted backup.")
        nonce_start = len(BACKUP_MAGIC)
        nonce = header[nonce_start:nonce_start + 12]
        tag = header[nonce_start + 12:]
        decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
        decryptor.authenticate_additional_data(BACKUP_MAGIC)
        try:
            with output_path.open("wb") as database:
                if os.name == "posix":
                    output_path.chmod(0o600)
                while True:
                    chunk = encrypted.read(1024 * 1024)
                    if not chunk:
                        break
                    database.write(decryptor.update(chunk))
                database.write(decryptor.finalize())
                database.flush()
                os.fsync(database.fileno())
        except InvalidTag as error:
            output_path.unlink(missing_ok=True)
            raise ValueError("Backup authentication failed; check the key and file integrity.") from error


def restore_backup(backup_path):
    backup_path = Path(backup_path).expanduser().resolve()
    if not backup_path.is_file():
        raise FileNotFoundError(f"Backup not found: {backup_path}")
    database_path = Path(os.getenv("ATOM_DB_PATH", str(ROOT / "data" / "atom.db"))).resolve()
    database_path.parent.mkdir(parents=True, exist_ok=True)

    if database_path.is_file():
        create_backup()

    temporary_database = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".atom-restore-", suffix=".sqlite3",
                                         dir=database_path.parent, delete=False) as temp_file:
            temporary_database = Path(temp_file.name)
        if os.name == "posix":
            temporary_database.chmod(0o600)

        decrypt_backup(backup_path, temporary_database, configured_key())
        source = sqlite3.connect(temporary_database)
        try:
            check = source.execute("PRAGMA integrity_check").fetchone()[0]
            if check != "ok":
                raise RuntimeError(f"Restored database integrity check failed: {check}")
            destination = sqlite3.connect(database_path)
            try:
                source.backup(destination)
                restored_check = destination.execute("PRAGMA integrity_check").fetchone()[0]
                if restored_check != "ok":
                    raise RuntimeError(f"Database restore integrity check failed: {restored_check}")
            finally:
                destination.close()
        finally:
            source.close()
        return database_path
    finally:
        if temporary_database is not None:
            temporary_database.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Restore an encrypted ATOM SQLite backup.")
    parser.add_argument("--backup", required=True, help="Path to an .sqlite3.enc backup")
    args = parser.parse_args()
    print(restore_backup(args.backup))
