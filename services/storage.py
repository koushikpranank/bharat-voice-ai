import re

from cryptography.fernet import Fernet


class MediaStore:
    def __init__(self, settings):
        self.cipher = Fernet(settings.media_key.encode())
        self.root = settings.media_root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.s3 = None
        self.bucket = settings.s3_bucket
        if settings.storage_backend == "s3":
            import boto3
            self.s3 = boto3.client("s3", endpoint_url=settings.s3_endpoint)

    def validate(self, key):
        if not re.fullmatch(r"[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+", key):
            raise ValueError("Invalid media key")

    def put(self, key, raw):
        self.validate(key)
        encrypted = self.cipher.encrypt(raw)
        if self.s3:
            self.s3.put_object(Bucket=self.bucket, Key=key, Body=encrypted, ContentType="application/octet-stream")
        else:
            path = self.root / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(encrypted)

    def get(self, key):
        self.validate(key)
        if self.s3:
            encrypted = self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        else:
            encrypted = (self.root / key).read_bytes()
        return self.cipher.decrypt(encrypted)

    def delete(self, key):
        self.validate(key)
        if self.s3:
            self.s3.delete_object(Bucket=self.bucket, Key=key)
        else:
            (self.root / key).unlink(missing_ok=True)
