"""Create the S3 docs bucket, the S3 Vectors bucket and index, and upload the documents."""
import boto3

from config import (DOCS_BUCKET, DOCS_DIR, EMBED_DIMENSIONS, REGION, VECTOR_BUCKET,
                    VECTOR_INDEX, save_state)

s3 = boto3.client("s3", region_name=REGION)
vectors = boto3.client("s3vectors", region_name=REGION)

# TODO: create the docs bucket (us-east-1 needs no LocationConstraint) and upload every file in DOCS_DIR
s3.create_bucket(Bucket=DOCS_BUCKET)
s3.put_public_access_block(
    Bucket=DOCS_BUCKET,
    PublicAccessBlockConfiguration={
        "BlockPublicAcls": True, "IgnorePublicAcls": True,
        "BlockPublicPolicy": True, "RestrictPublicBuckets": True,
    },
)
for path in DOCS_DIR.glob("*.md"):
    s3.upload_file(str(path), DOCS_BUCKET, f"docs/{path.name}")
    print("uploaded", path.name)
# <<< SOLUTION

# >>> SOLUTION: create the vector bucket and an index (float32, cosine, dimension 1024, text kept as non-filterable metadata)
vectors.create_vector_bucket(vectorBucketName=VECTOR_BUCKET)
index = vectors.create_index(
    vectorBucketName=VECTOR_BUCKET,
    indexName=VECTOR_INDEX,
    dataType="float32",
    dimension=EMBED_DIMENSIONS,
    distanceMetric="cosine",
    metadataConfiguration={"nonFilterableMetadataKeys": ["AMAZON_BEDROCK_TEXT", "AMAZON_BEDROCK_METADATA"]},
)
raise NotImplementedError

index_arn = vectors.get_index(vectorBucketName=VECTOR_BUCKET, indexName=VECTOR_INDEX)["index"]["indexArn"]
save_state(docs_bucket=DOCS_BUCKET, vector_bucket=VECTOR_BUCKET, index_arn=index_arn)
print("vector index:", index_arn)
