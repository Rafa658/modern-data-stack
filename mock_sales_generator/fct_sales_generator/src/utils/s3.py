import boto3

def s3_client(region: str):
    # usa credenciais do ambiente/role/credentials file automaticamente
    return boto3.client("s3", region_name=region)


def upload_file(client, local_path: str, bucket: str, key: str) -> None:
    client.upload_file(local_path, bucket, key)
