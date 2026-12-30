"""Persistent, per-deployment Ed25519 keys for the synthetic hosted demonstration."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from gamis.security.keys import Ed25519Signer, KeyManagementError, KeyStatus, SoftwareKeyManager, TrustedKey, TrustStore

ENV_VAR_ENVIRONMENT = "GAMIS_ENV"
_REPO_ROOT = Path(__file__).resolve().parents[3]


class DeploymentKeyStore(SoftwareKeyManager):
    """Keep deployment-specific signing keys on the configured persistent filesystem."""

    def __init__(self, directory: Path | str, environ: Mapping[str, str] | None = None):
        environ = os.environ if environ is None else environ
        if environ.get(ENV_VAR_ENVIRONMENT, "").lower() != "production":
            raise KeyManagementError("DeploymentKeyStore requires GAMIS_ENV=production")
        password = environ.get("GAMIS_PRODUCTION_KEY_PASSWORD", "")
        if len(password.encode("utf-8")) < 32:
            raise KeyManagementError("GAMIS_PRODUCTION_KEY_PASSWORD must contain at least 32 bytes")
        self._password = password.encode("utf-8")
        self.directory = Path(directory).expanduser().resolve()
        if self.directory == _REPO_ROOT or _REPO_ROOT in self.directory.parents:
            raise KeyManagementError("deployment keys must be stored outside the source tree")
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name == "posix":
            os.chmod(self.directory, 0o700)
        super().__init__(TrustStore())
        self._load()

    def _paths(self, record: TrustedKey) -> tuple[Path, Path]:
        stem = f"{record.key_name}.v{record.key_version}"
        return self.directory / f"{stem}.key.pem", self.directory / f"{stem}.pub.json"

    def _key_created(self, record: TrustedKey, private_key: Ed25519PrivateKey) -> None:
        key_path, _ = self._paths(record)
        pem = private_key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.BestAvailableEncryption(self._password),
        )
        fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(pem)
            stream.flush()
            os.fsync(stream.fileno())
        self._record_changed(record)

    def _record_changed(self, record: TrustedKey) -> None:
        _, public_path = self._paths(record)
        public_path.write_text(record.model_dump_json(indent=2) + "\n", encoding="utf-8")

    def _load(self) -> None:
        records = sorted((TrustedKey.model_validate_json(path.read_text(encoding="utf-8"))
                          for path in self.directory.glob("*.pub.json")), key=lambda key: (key.key_name, key.key_version))
        for record in records:
            self.trust_store.add(record)
        for record in records:
            if record.status is not KeyStatus.ACTIVE:
                continue
            key_path, _ = self._paths(record)
            if os.name == "posix":
                os.chmod(key_path, 0o600)
            private_key = serialization.load_pem_private_key(key_path.read_bytes(), password=self._password)
            if not isinstance(private_key, Ed25519PrivateKey):
                raise KeyManagementError(f"private key file for {record.key_name} is not Ed25519")
            signer = Ed25519Signer(private_key, key_name=record.key_name, key_version=record.key_version,
                                   principal=record.principal)
            if signer.key_id != record.key_id:
                raise KeyManagementError(f"private key file does not match public record for {record.key_name}")
            self._signers[record.key_name] = signer
