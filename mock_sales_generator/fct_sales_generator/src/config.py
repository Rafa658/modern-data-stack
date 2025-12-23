import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    aws_region: str = os.getenv("AWS_REGION", "us-east-1")
    s3_bucket: str = os.getenv("S3_BUCKET", "")
    s3_prefix: str = os.getenv("S3_PREFIX", "mock/sales_transactions")

    # volume
    rows: int = int(os.getenv("ROWS", "100000"))
    seed: int = int(os.getenv("SEED", "42"))

    # janela temporal (dias no passado)
    days_back: int = int(os.getenv("DAYS_BACK", "90"))

    # granularidade de arquivos (linhas por arquivo parquet)
    rows_per_file: int = int(os.getenv("ROWS_PER_FILE", "20000"))


def get_settings() -> Settings:
    s = Settings()
    if not s.s3_bucket:
        raise ValueError("S3_BUCKET não definido. Configure no .env ou variáveis de ambiente.")
    return s
