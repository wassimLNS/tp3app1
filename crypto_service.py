"""Local development KMS adapter. Replace this trust boundary with an isolated KMS for deployment."""
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def derive(secret, context):
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"CryptHealth/HKDF/v1", info=context.encode()).derive(secret)


def seal(key, plaintext, context):
    nonce = os.urandom(12)
    return base64.b64encode(nonce + AESGCM(key).encrypt(nonce, plaintext, context)).decode()


def open_seal(key, envelope, context):
    packed = base64.b64decode(envelope, validate=True)
    return AESGCM(key).decrypt(packed[:12], packed[12:], context)


class LocalKMS:
    def __init__(self, path, root=None):
        path = Path(path)
        if root is not None:
            self.root = root
        elif os.environ.get("CRYPTHEALTH_KMS_ROOT"):
            self.root = base64.b64decode(os.environ["CRYPTHEALTH_KMS_ROOT"], validate=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                pass
            else:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(os.urandom(32))
            self.root = path.read_bytes()
        if len(self.root) != 32:
            raise ValueError("KMS root must contain exactly 32 random bytes")

    def wrap_zone(self, key, zone, version):
        return seal(self.root, key, f"zone:{zone}:v{version}".encode())

    def zone(self, db, zone):
        row = db.execute("SELECT * FROM zones WHERE id=?", (zone,)).fetchone()
        if row is None:
            key = os.urandom(32)
            db.execute("INSERT INTO zones VALUES (?,?,?)", (zone, 1, self.wrap_zone(key, zone, 1)))
            return key
        return open_seal(self.root, row["wrapped_key"], f"zone:{zone}:v{row['version']}".encode())

    def token(self, kind, value):
        # One national compatibility domain; deliberately separated from clinical keys.
        key = derive(self.root, "blind-index:national:v1:" + kind)
        return hmac.new(key, value.strip().upper().encode(), hashlib.sha256).digest()[:16].hex()

    @staticmethod
    def context(record):
        fields = ("id", "patient_id", "doctor_id", "hospital_id", "created_at", "version", "status")
        if record["version"] >= 2:
            fields += ("disease_token", "medicine_token")
        return canonical({k: record[k] for k in fields})

    def encrypt(self, db, record, clinical):
        material = os.urandom(32)
        context = self.context(record)
        key = derive(material, f"clinical:{record['id']}:v{record['version']}")
        return seal(key, canonical(clinical), context), seal(self.zone(db, record["hospital_id"]), material, context)

    def decrypt(self, db, record):
        context = self.context(record)
        material = open_seal(self.zone(db, record["hospital_id"]), record["wrapped_key"], context)
        return json.loads(open_seal(derive(material, f"clinical:{record['id']}:v{record['version']}"), record["ciphertext"], context))

    def rotate(self, db, zone):
        old = self.zone(db, zone)
        new = os.urandom(32)
        rows = db.execute("SELECT * FROM records WHERE hospital_id=?", (zone,)).fetchall()
        for row in rows:
            ctx = self.context(row)
            material = open_seal(old, row["wrapped_key"], ctx)
            db.execute("UPDATE records SET wrapped_key=? WHERE id=?", (seal(new, material, ctx), row["id"]))
        version = db.execute("SELECT version FROM zones WHERE id=?", (zone,)).fetchone()[0] + 1
        db.execute("UPDATE zones SET version=?,wrapped_key=? WHERE id=?", (version, self.wrap_zone(new, zone, version), zone))
        return {"version": version, "rewrapped": len(rows)}
