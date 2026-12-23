#!/bin/sh
set -e

MINIO_ALIAS="local"
ENDPOINT="http://ap-govt-data-collection-minio:9000"

mc alias set "$MINIO_ALIAS" "$ENDPOINT" "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"

# Create private bucket & enable object versioning for overwrite protection
mc mb --ignore-existing "$MINIO_ALIAS/$S3_BUCKET"
mc anonymous set none "$MINIO_ALIAS/$S3_BUCKET"
mc version enable "$MINIO_ALIAS/$S3_BUCKET"

# Create least-privilege policy scoped only to this bucket
cat > /tmp/poshan-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "s3:ListBucket",
        "s3:GetBucketLocation"
      ],
      "Resource": ["arn:aws:s3:::${S3_BUCKET}"]
    },
    {
      "Effect": "Allow",
      "Action": [
        "s3:GetObject",
        "s3:PutObject",
        "s3:DeleteObject"
      ],
      "Resource": ["arn:aws:s3:::${S3_BUCKET}/*"]
    }
  ]
}
EOF

mc admin policy create "$MINIO_ALIAS" ap-govt-data-collection-app-policy /tmp/poshan-policy.json 2>/dev/null || \
  mc admin policy info "$MINIO_ALIAS" ap-govt-data-collection-app-policy >/dev/null

# Create/update dedicated app user and attach policy
mc admin user add "$MINIO_ALIAS" "$S3_ACCESS_KEY_ID" "$S3_SECRET_ACCESS_KEY"
mc admin policy attach "$MINIO_ALIAS" ap-govt-data-collection-app-policy --user "$S3_ACCESS_KEY_ID" 2>/dev/null || true

echo "MinIO bucket '$S3_BUCKET' and scoped app user '$S3_ACCESS_KEY_ID' ready."
