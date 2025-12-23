# Mock Sales Generator (100k)

## Como rodar

1) Crie e ative um ambiente virtual (opcional)
2) Instale dependências:
   pip install -r requirements.txt

3) Configure variáveis:
   cp .env.example .env
   # edite S3_BUCKET, AWS_REGION, S3_PREFIX

4) Rode:
   python -m src.generate_mock_sales

## Output no S3

Os arquivos ficam em:
s3://<bucket>/<prefix>/purchase_date=YYYY-MM-DD/part-<id>.snappy.parquet

Particionamento por `purchase_date`.
