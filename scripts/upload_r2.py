"""Upload merged PDFs to the R2 bucket and set the CORS policy."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

import boto3  # noqa: E402
from botocore.config import Config  # noqa: E402

BUCKET = os.environ.get('R2_BUCKET', 'merean-books')

s3 = boto3.client(
    's3',
    endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
    aws_access_key_id=os.environ['R2_ACCESS_KEY_ID'],
    aws_secret_access_key=os.environ['R2_SECRET_ACCESS_KEY'],
    region_name='auto',
    config=Config(signature_version='s3v4'),
)


def main():
    s3.put_bucket_cors(Bucket=BUCKET, CORSConfiguration={'CORSRules': [{
        'AllowedOrigins': [config.SITE_URL],
        'AllowedMethods': ['GET', 'HEAD'],
        'AllowedHeaders': ['*'],
        'ExposeHeaders': ['Content-Length', 'Content-Range', 'Accept-Ranges'],
        'MaxAgeSeconds': 86400,
    }]})

    catalog = json.load(open(os.path.join(config.DATA, 'catalog.json'), encoding='utf8'))
    done = 0
    for book in catalog:
        path = os.path.join(config.BOOKS, book['grade'], book['slug'] + '.pdf')
        if not os.path.exists(path):
            print('missing', path)
            continue
        key = f"{book['grade']}/{book['slug']}.pdf"
        s3.upload_file(path, BUCKET, key, ExtraArgs={
            'ContentType': 'application/pdf',
            'CacheControl': 'public, max-age=31536000, immutable',
        })
        done += 1
        if done % 25 == 0:
            print(done)

    print('uploaded', done)


if __name__ == '__main__':
    main()
