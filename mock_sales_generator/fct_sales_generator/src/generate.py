import os
import math
import uuid
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from faker import Faker

from config import get_settings
from utils.schema import transactions_schema
from utils.s3 import s3_client, upload_file


def _random_purchase_timestamps(n: int, days_back: int, rng: np.random.Generator) -> pd.Series:
    """
    Gera timestamps uniformemente distribuídos nos últimos `days_back` dias.
    """
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days_back)

    start_ms = int(start.timestamp() * 1000)
    end_ms = int(now.timestamp() * 1000)

    ts_ms = rng.integers(start_ms, end_ms, size=n, endpoint=False, dtype=np.int64)
    return pd.to_datetime(ts_ms, unit="ms", utc=True)


def _make_sale_ids(n_rows: int, avg_items_per_sale: float, rng: np.random.Generator) -> np.ndarray:
    """
    Cria sale_id de forma que uma venda tenha 1..k itens.
    Aproxima o número de vendas usando avg_items_per_sale.
    """
    n_sales = max(1, int(n_rows / max(avg_items_per_sale, 1.0)))

    # itens por venda ~ Poisson + 1 (garante >=1)
    items_per_sale = rng.poisson(lam=max(avg_items_per_sale - 1.0, 0.1), size=n_sales) + 1
    # ajusta para bater exatamente n_rows
    total = int(items_per_sale.sum())

    if total < n_rows:
        # adiciona faltantes
        items_per_sale[-1] += (n_rows - total)
    elif total > n_rows:
        # remove excedentes
        excess = total - n_rows
        for i in range(n_sales - 1, -1, -1):
            if excess <= 0:
                break
            can_remove = max(items_per_sale[i] - 1, 0)
            take = min(can_remove, excess)
            items_per_sale[i] -= take
            excess -= take

    sale_ids = np.repeat(np.arange(1, n_sales + 1, dtype=np.int64), items_per_sale)
    # embaralha linhas (mistura vendas)
    rng.shuffle(sale_ids)
    return sale_ids[:n_rows]


def generate_dataframe(n_rows: int, seed: int, days_back: int) -> pd.DataFrame:
    fake = Faker()
    Faker.seed(seed)
    rng = np.random.default_rng(seed)

    # IDs
    transaction_id = np.arange(1, n_rows + 1, dtype=np.int64)

    sale_id = _make_sale_ids(n_rows=n_rows, avg_items_per_sale=2.4, rng=rng)

    buyer_id = rng.integers(1, 50000, size=n_rows, dtype=np.int64)
    store_id = rng.integers(1, 250, size=n_rows, dtype=np.int32)
    item_id = rng.integers(1, 200000, size=n_rows, dtype=np.int64)

    purchase_ts = _random_purchase_timestamps(n_rows, days_back, rng)
    purchase_date = purchase_ts.dt.date  # python date

    # quantidade float (ex: itens a granel)
    quantity = rng.uniform(1.0, 5.0, size=n_rows).astype(np.float32)

    # preço base (log-normal tende a parecer preço de catálogo)
    item_price = rng.lognormal(mean=3.2, sigma=0.6, size=n_rows).astype(np.float64)
    item_price = np.round(item_price, 2)

    # desconto: maioria pequena, alguns 0, alguns maiores
    discount_rate = rng.beta(a=2.0, b=10.0, size=n_rows)  # concentra perto de 0
    has_discount = rng.random(n_rows) < 0.75
    discount_rate = discount_rate * has_discount
    discount = np.round(item_price * quantity * discount_rate, 2)

    gross = item_price * quantity
    final_price = np.round(np.maximum(gross - discount, 0.0), 2)

    df = pd.DataFrame({
        "transaction_id": transaction_id,
        "sale_id": sale_id,
        "buyer_id": buyer_id,
        "store_id": store_id,
        "purchase_ts": purchase_ts.dt.tz_convert("UTC").dt.tz_localize(None),  # timestamp naive em UTC
        "item_id": item_id,
        "quantity": quantity,
        "item_price": item_price,
        "discount": discount,
        "final_price": final_price,
        "purchase_date": pd.to_datetime(purchase_date),  # date32 no parquet
    })

    return df


def write_partitioned_parquet_and_upload(df: pd.DataFrame, bucket: str, prefix: str, region: str, rows_per_file: int) -> None:
    """
    Particiona por purchase_date e escreve múltiplos arquivos parquet localmente,
    depois sobe pro S3.
    """
    client = s3_client(region)

    schema = transactions_schema()
    os.makedirs(".tmp_parquet", exist_ok=True)

    # particiona por data (YYYY-MM-DD)
    df["purchase_date_str"] = df["purchase_date"].dt.strftime("%Y-%m-%d")
    dates = df["purchase_date_str"].unique()

    for d in sorted(dates):
        part = df[df["purchase_date_str"] == d].drop(columns=["purchase_date_str"])
        part = part.sort_values(["sale_id", "transaction_id"])

        n = len(part)
        n_files = max(1, math.ceil(n / rows_per_file))

        for i in range(n_files):
            chunk = part.iloc[i * rows_per_file : (i + 1) * rows_per_file]

            table = pa.Table.from_pandas(chunk, schema=schema, preserve_index=False)

            file_id = uuid.uuid4().hex[:12]
            local_path = f".tmp_parquet/purchase_date={d}_{file_id}.parquet"

            pq.write_table(
                table,
                local_path,
                compression="snappy",
                use_dictionary=True
            )

            s3_key = f"{prefix}/purchase_date={d}/part-{file_id}.snappy.parquet"
            upload_file(client, local_path, bucket, s3_key)

    # limpeza simples (opcional)
    # cuidado: só apaga arquivos gerados por este script
    for fn in os.listdir(".tmp_parquet"):
        if fn.endswith(".parquet"):
            os.remove(os.path.join(".tmp_parquet", fn))


def main():
    s = get_settings()
    df = generate_dataframe(n_rows=s.rows, seed=s.seed, days_back=s.days_back)

    write_partitioned_parquet_and_upload(
        df=df,
        bucket=s.s3_bucket,
        prefix=s.s3_prefix.rstrip("/"),
        region=s.aws_region,
        rows_per_file=s.rows_per_file,
    )

    print(f"OK ✅ Geradas {len(df):,} linhas e enviadas para s3://{s.s3_bucket}/{s.s3_prefix}")


if __name__ == "__main__":
    main()
