# OpenSearch HL7 Query Tool

Extract HL7 messages from AWS OpenSearch and export to CSV files, with automatic S3 upload and local file cleanup.

## Overview

This tool queries OpenSearch indexes containing HL7 health data, processes documents in 10,000-record batches for memory efficiency, and uploads each batch directly to S3. Documents are extracted using configurable field mappings from nested HL7 segment structures.

## Features

- **Batch Processing**: Processes 10,000 documents at a time to avoid memory issues with large datasets
- **Real-time Upload**: Uploads each batch to S3 immediately after saving to CSV
- **Auto Cleanup**: Deletes local files after successful S3 upload
- **Token Refresh**: Automatically refreshes AWS credentials before each index query to avoid expiration
- **Flexible Configuration**: Uses JSON config files for indexes, date ranges, field mappings, and S3 paths
- **Health System Organization**: Automatically organizes files by health system in separate S3 directories

## Prerequisites

### System Requirements
- Python 3.7 or higher
- Internet access to AWS OpenSearch and S3
- AWS credentials with permissions for OpenSearch and S3

### Python Packages
Install required packages:
```bash
pip install boto3 opensearch-py requests-aws4auth
```

### AWS Configuration
1. **IAM Permissions Required**:
   - `es:*` - Full access to OpenSearch domain (or specific actions: search, get)
   - `s3:PutObject` - Upload files to S3
   - `s3:DeleteObject` - Delete files from S3 (optional, for cleanup)

2. **Credentials Setup** (one of these):
   - AWS CLI configured: `aws configure`
   - Environment variables:
     ```bash
     export AWS_ACCESS_KEY_ID=your_access_key
     export AWS_SECRET_ACCESS_KEY=your_secret_key
     export AWS_SESSION_TOKEN=your_session_token  # If using temporary credentials
     export AWS_DEFAULT_REGION=us-west-2
     ```
   - EC2 IAM Role (recommended for EC2 instances)

## Files

| File | Purpose |
|------|---------|
| `opensearch_hl7_query.py` | Main Python script |
| `opensearch_hl7_config_uchealth_test.json` | Config for University of Colorado Health (Jan 2026) |
| `opensearch_hl7_config_lifepoint_baptist.json` | Config for Lifepoint & Baptist (Apr-Oct 2026) |
| `opensearch_hl7_config.json` | Full config with all health systems |

## Configuration Files

### Structure
```json
{
  "export_directory": "/local/path/for/temp/files",
  "indexes": ["hl7-health-system-yearly-2026", ...],
  "field_mapping": {
    "output_column_name": "source.field.path",
    ...
  },
  "table_mapping": {
    "index_name_part": "canonical_health_system_name",
    ...
  },
  "start_date": "2026-01-01",
  "end_date": "2026-02-01",
  "s3": {
    "enabled": true,
    "bucket": "eon-snowflake-source",
    "prefix": "ehrhub/"
  }
}
```

### Key Fields

- **indexes**: List of OpenSearch indexes to query. Can use wildcards (e.g., `hl7-baptist*`)
- **field_mapping**: Maps output CSV column names to HL7 segment dictionary paths
  - Example: `"msh_1_3_1_1_1": "segmentDictionary.MSH_1_3_1_1_1"`
- **table_mapping**: Maps health system identifiers from index names to canonical names
  - Example: `"baptist": "baptist"`, `"lpnt-*": "lifepoint"`
- **start_date** / **end_date**: Date range (format: `YYYY-MM-DD`). End date should be next day to include full day
  - Example: For Jan 31, use end_date `2026-02-01` to include all of Jan 31
- **s3.prefix**: S3 folder prefix. Files organize by health system: `prefix/health_system/filename`

## Usage

### Basic Command
```bash
python3 opensearch_hl7_query.py --config opensearch_hl7_config_lifepoint_baptist.json
```

### With Output Directory
```bash
python3 opensearch_hl7_query.py \
  --config opensearch_hl7_config_lifepoint_baptist.json \
  --output-dir /tmp/hl7_export/
```

### Command-line Options
```
--config PATH              Path to JSON configuration file
--output-dir PATH          Local directory for temporary CSV files (default: export_directory from config)
--index-pattern PATTERN    Override index pattern from config
--start-date YYYY-MM-DD    Override start date from config
--end-date YYYY-MM-DD      Override end date from config
```

## Operational Steps

### 1. Prepare Configuration
Create or select a configuration file:
```bash
# For testing with UCHealth (January 2026)
python3 opensearch_hl7_query.py --config opensearch_hl7_config_uchealth_test.json

# For production with Lifepoint & Baptist (April-October 2026)
python3 opensearch_hl7_query.py --config opensearch_hl7_config_lifepoint_baptist.json
```

### 2. Verify AWS Credentials
```bash
# Test AWS credentials
aws sts get-caller-identity

# Test OpenSearch connectivity (optional)
python3 test_queries.py
```

### 3. Run Export
```bash
python3 opensearch_hl7_query.py --config your_config.json --output-dir /tmp/
```

### 4. Monitor Progress
The script outputs:
- Total documents found in each index
- Batch progress (e.g., "Processed: 10000/547871 documents")
- File names and S3 paths
- Errors or skipped batches

Example output:
```
[1/55] Querying index: hl7-baptist-yearly-2026
  ✓ Refreshed AWS credentials
Total documents found: 2,500,000

✓ [hl7-baptist-yearly-2026] Exported 10,000 records (batch 1)
  File: hl7_query_hl7-baptist-yearly-2026_20261019_101530.csv
  ✓ Uploaded to s3://eon-snowflake-source/ehrhub/baptist/hl7_query_... and deleted local file
```

### 5. Verify S3 Upload
```bash
# List uploaded files
aws s3 ls s3://eon-snowflake-source/ehrhub/baptist/ --recursive

# Count files per health system
aws s3 ls s3://eon-snowflake-source/ehrhub/ --recursive | wc -l
```

## Creating Custom Configurations

### For New Health System
1. Identify OpenSearch indexes: `aws opensearch describe-domains` or check OpenSearch Dashboards
2. Update `table_mapping` to include the health system identifier → canonical name
3. Add indexes to `indexes` array
4. Set date range and S3 prefix
5. Reuse `field_mapping` from existing configs

### Example: Adding NewHealth System
```json
{
  "table_mapping": {
    "newhealth": "newhealth"
  },
  "indexes": [
    "hl7-newhealth-yearly-2026"
  ],
  "start_date": "2026-01-01",
  "end_date": "2026-12-31",
  "s3": {
    "enabled": true,
    "bucket": "eon-snowflake-source",
    "prefix": "ehrhub/"
  }
}
```

## Troubleshooting

### Error: "The security token included in the request is expired"
**Cause**: Long-running exports with temporary AWS credentials
**Solution**: Script automatically refreshes credentials before each index query. If error persists:
- Re-authenticate: `aws sso login` or `aws configure`
- Use EC2 IAM role instead of temporary credentials

### Error: "No data collected"
**Cause**: No documents match date range or indexes don't exist
**Solution**:
- Verify date range: Check document counts with `count_documents_by_month.py`
- Verify indexes: `aws opensearch describe-elasticsearch-domains`

### CSV Files Not Uploading to S3
**Cause**: S3 configuration disabled or insufficient permissions
**Solution**:
- Check `"s3": {"enabled": true}` in config
- Verify IAM permissions: `s3:PutObject` on target bucket
- Check S3 bucket and prefix are correct

### Memory Issues During Export
**Cause**: Batch size too large or insufficient system memory
**Solution**:
- Batch size is hardcoded to 10,000 (optimal). If OOM errors occur, reduce system load
- Run on larger EC2 instance or run smaller date ranges sequentially

## Performance Notes

- **Batch Size**: Fixed at 10,000 documents per batch
- **Scroll Timeout**: 5 minutes per scroll iteration
- **Expected Speed**: ~100-200 docs/second (network and OpenSearch dependent)
- **Memory Usage**: Minimal (~50-200MB) due to batch processing

For 1M documents across 55 indexes: ~2-4 hours

## File Organization in S3

After export, S3 structure looks like:
```
s3://eon-snowflake-source/ehrhub/
├── baptist/
│   ├── hl7_query_hl7-baptist-yearly-2026_20261019_101530.csv
│   ├── hl7_query_hl7-baptist-yearly-2026_20261019_101530_part2.csv
│   └── ...
├── lifepoint/
│   ├── hl7_query_hl7-lpnt-andalusiaregionalhospital-yearly-2026_20261019_101530.csv
│   ├── hl7_query_hl7-lpnt-ashleyregionalmc-yearly-2026_20261019_101530.csv
│   └── ...
└── uchealth/
    ├── hl7_query_hl7-universityofcoloradohealth-yearly-2026_20261019_101530.csv
    └── ...
```

## Deployment to EC2

1. **Copy files to EC2**:
   ```bash
   scp -i key.pem opensearch_hl7_query.py config.json ec2-user@instance:/home/ec2-user/
   ```

2. **Install dependencies**:
   ```bash
   ssh -i key.pem ec2-user@instance
   pip3 install boto3 opensearch-py requests-aws4auth
   ```

3. **Attach IAM role** to EC2 instance with:
   - `es:*` permissions for OpenSearch
   - `s3:*` permissions for S3 bucket

4. **Run script**:
   ```bash
   python3 opensearch_hl7_query.py --config config.json
   ```

5. **Monitor with nohup** (for long-running):
   ```bash
   nohup python3 opensearch_hl7_query.py --config config.json > export.log 2>&1 &
   tail -f export.log
   ```

## Support & Questions

- Check logs: Last 50 lines of output will show errors and batch progress
- Verify config: Validate JSON syntax with `jq config.json`
- Test connectivity: Run `python3 test_queries.py` to test OpenSearch access
- Check S3 permissions: `aws s3 ls s3://eon-snowflake-source/` (should list without errors)
