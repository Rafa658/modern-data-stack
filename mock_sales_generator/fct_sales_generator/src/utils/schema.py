import pyarrow as pa

def transactions_schema() -> pa.Schema:
    return pa.schema([
        ("transaction_id", pa.int64()),          # chave primária
        ("sale_id", pa.int64()),                 # uma venda pode ter mais de um item
        ("buyer_id", pa.int64()),
        ("store_id", pa.int32()),
        ("purchase_ts", pa.timestamp("ms")),     # timestamp de compra
        ("item_id", pa.int64()),
        ("quantity", pa.float32()),              # float
        ("item_price", pa.float64()),
        ("discount", pa.float64()),
        ("final_price", pa.float64()),
        ("purchase_date", pa.date32()),          # útil pra particionar (YYYY-MM-DD)
    ])
