import os
import subprocess
import time

from apps.api.settings import Settings

settings = Settings()
settings.validate_runtime()
if settings.storage_backend == "s3":
    import boto3
    from botocore.exceptions import ClientError, EndpointConnectionError
    client = boto3.client("s3", endpoint_url=settings.s3_endpoint)
    for attempt in range(15):
        try:
            client.head_bucket(Bucket=settings.s3_bucket)
            break
        except ClientError as exc:
            if exc.response["Error"]["Code"] in {"404", "NoSuchBucket"}:
                if settings.environment != "development" or os.getenv("DEV_CREATE_STORAGE_BUCKET") != "true":
                    raise RuntimeError("Provision the private bucket with least-privilege credentials") from None
                client.create_bucket(Bucket=settings.s3_bucket)
                break
            raise
        except EndpointConnectionError:
            if attempt == 14:
                raise
            time.sleep(2)
subprocess.run(["python", "-m", "alembic", "upgrade", "head"], check=True)
os.execvp("python", ["python", "-m", "uvicorn", "apps.api.main:app", "--host", "0.0.0.0",
                     "--port", os.getenv("PORT", "8000"), "--no-access-log", "--ws-max-size", "20971520"])
