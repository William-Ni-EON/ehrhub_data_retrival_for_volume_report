import boto3
from opensearchpy import OpenSearch
from opensearchpy import RequestsHttpConnection
from requests_aws4auth import AWS4Auth
import os
import csv
import json
import argparse
from datetime import datetime

# Uncomment if you need to set a specific AWS profile
# os.environ["AWS_PROFILE"] = "DatascienceTeam-T2"


def get_aws_credentials():
    """Get fresh AWS credentials from boto3 session"""
    session = boto3.Session()
    credentials = session.get_credentials()

    if credentials is None:
        raise RuntimeError("AWS credentials not found. Ensure you are authenticated.")

    return credentials


def connect_to_opensearch():
    """Connect to OpenSearch with AWS credentials"""
    region = os.environ.get('AWS_DEFAULT_REGION', 'us-west-2')

    # Get fresh credentials from boto3
    credentials = get_aws_credentials()

    awsauth = AWS4Auth(
        credentials.access_key,
        credentials.secret_key,
        region,
        'es',
        session_token=credentials.token
    )

    # AWS OpenSearch configuration
    host = 'search-ehr-fx4yf4itkauuipv6lz7egjbpxy.us-west-2.es.amazonaws.com'
    port = 443

    client = OpenSearch(
        hosts=[{'host': host, 'port': port}],
        http_auth=awsauth,
        use_ssl=True,
        verify_certs=True,
        connection_class=RequestsHttpConnection,
    )

    return client


def get_hl7_indexes(client):
    """Get all HL7 indexes"""
    try:
        response = client.cat.indices(format='json')
        indexes = [index['index'] for index in response if index['index'].startswith('hl7-')]
        return sorted(indexes)
    except Exception as e:
        print(f"Error retrieving indexes: {e}")
        return []


def extract_json_fields(doc, field_mapping=None):
    """Extract fields from document using field mapping"""
    if field_mapping:
        # Use field mapping from config
        extracted = {}
        for config_field, source_field in field_mapping.items():
            # Handle nested fields like "segmentDictionary.MSH_1_3_1_1_1"
            # which may be at doc.segmentDictionary or doc.metadata.segmentDictionary
            parts = source_field.split('.')
            value = doc

            # Try direct path first
            for key in parts:
                if isinstance(value, dict):
                    value = value.get(key)
                    if value is None:
                        break
                else:
                    value = None
                    break

            # If not found and path starts with segmentDictionary, try metadata.segmentDictionary
            if value is None and parts[0] == 'segmentDictionary':
                value = doc
                new_path = ['metadata'] + parts
                for key in new_path:
                    if isinstance(value, dict):
                        value = value.get(key)
                        if value is None:
                            break
                    else:
                        value = None
                        break

            extracted[config_field] = value if value is not None else ''
        return extracted

    # Fallback to original extraction if no field mapping
    segment_dict = doc.get('segmentDictionary', {})

    # Helper function to safely get nested segment fields
    def get_segment_field(segment_name, field_index, component_index=None):
        segment = segment_dict.get(segment_name, {})
        fields = segment.get('fields', [])
        if field_index < len(fields):
            field = fields[field_index]
            if component_index is not None and isinstance(field, list):
                return field[component_index] if component_index < len(field) else ''
            return field if isinstance(field, str) else ''
        return ''

    return {
        # Index (set by caller)
        'index': '',

        # Document ID
        'id': doc.get('id', ''),
        'message_id': doc.get('messageId', ''),
        'timestamp': doc.get('timeStamp', ''),

        # MSH - Message Header Segment
        'msh_field_separator': get_segment_field('MSH', 0),
        'msh_encoding_characters': get_segment_field('MSH', 1),
        'msh_sending_application': get_segment_field('MSH', 2),
        'msh_sending_facility': get_segment_field('MSH', 3),
        'msh_receiving_application': get_segment_field('MSH', 4),
        'msh_receiving_facility': get_segment_field('MSH', 5),
        'msh_datetime': get_segment_field('MSH', 6),
        'msh_security': get_segment_field('MSH', 7),
        'msh_message_type': get_segment_field('MSH', 8),
        'msh_message_control_id': get_segment_field('MSH', 9),
        'msh_processing_id': get_segment_field('MSH', 10),
        'msh_version_id': get_segment_field('MSH', 11),

        # PID - Patient Identification Segment
        'pid_set_id': get_segment_field('PID', 0),
        'pid_patient_id': get_segment_field('PID', 1),
        'pid_patient_identifier_list': get_segment_field('PID', 2),
        'pid_alternate_patient_id': get_segment_field('PID', 3),
        'pid_patient_name': get_segment_field('PID', 4),
        'pid_mothers_maiden_name': get_segment_field('PID', 5),
        'pid_date_of_birth': get_segment_field('PID', 6),
        'pid_sex': get_segment_field('PID', 7),
        'pid_patient_alias': get_segment_field('PID', 8),
        'pid_race': get_segment_field('PID', 9),
        'pid_patient_address': get_segment_field('PID', 10),
        'pid_county_code': get_segment_field('PID', 11),
        'pid_phone_number_home': get_segment_field('PID', 12),
        'pid_phone_number_business': get_segment_field('PID', 13),
        'pid_primary_language': get_segment_field('PID', 14),
        'pid_marital_status': get_segment_field('PID', 15),
        'pid_religion': get_segment_field('PID', 16),
        'pid_patient_account_number': get_segment_field('PID', 17),
        'pid_ssn': get_segment_field('PID', 18),

        # PV1 - Patient Visit Segment
        'pv1_set_id': get_segment_field('PV1', 0),
        'pv1_patient_class': get_segment_field('PV1', 1),
        'pv1_assigned_patient_location': get_segment_field('PV1', 2),
        'pv1_admission_type': get_segment_field('PV1', 3),
        'pv1_preadmit_number': get_segment_field('PV1', 4),
        'pv1_prior_patient_location': get_segment_field('PV1', 5),
        'pv1_attending_doctor': get_segment_field('PV1', 6),
        'pv1_referring_doctor': get_segment_field('PV1', 7),
        'pv1_consulting_doctor': get_segment_field('PV1', 8),
        'pv1_hospital_service': get_segment_field('PV1', 9),
        'pv1_temporary_location': get_segment_field('PV1', 10),
        'pv1_preadmit_test_indicator': get_segment_field('PV1', 11),
        'pv1_readmission_indicator': get_segment_field('PV1', 12),
        'pv1_admit_source': get_segment_field('PV1', 13),
        'pv1_ambulatory_status': get_segment_field('PV1', 14),
        'pv1_vip_indicator': get_segment_field('PV1', 15),
        'pv1_admitting_doctor': get_segment_field('PV1', 16),
        'pv1_patient_type': get_segment_field('PV1', 17),
        'pv1_visit_number': get_segment_field('PV1', 18),
        'pv1_financial_class': get_segment_field('PV1', 19),

        # OBR - Observation Request Segment
        'obr_set_id': get_segment_field('OBR', 0),
        'obr_placer_order_number': get_segment_field('OBR', 1),
        'obr_filler_order_number': get_segment_field('OBR', 2),
        'obr_universal_service_id': get_segment_field('OBR', 3),
        'obr_priority': get_segment_field('OBR', 4),
        'obr_requested_datetime': get_segment_field('OBR', 5),
        'obr_observation_datetime': get_segment_field('OBR', 6),
        'obr_observation_end_datetime': get_segment_field('OBR', 7),
        'obr_collection_volume': get_segment_field('OBR', 8),
        'obr_collector_identifier': get_segment_field('OBR', 9),
        'obr_specimen_action_code': get_segment_field('OBR', 10),
        'obr_danger_code': get_segment_field('OBR', 11),
        'obr_relevant_clinical_info': get_segment_field('OBR', 12),
        'obr_specimen_received_datetime': get_segment_field('OBR', 13),
        'obr_specimen_source': get_segment_field('OBR', 14),
        'obr_ordering_provider': get_segment_field('OBR', 15),

        # OBX - Observation Result Segment (first occurrence)
        'obx_set_id': get_segment_field('OBX', 0),
        'obx_value_type': get_segment_field('OBX', 1),
        'obx_observation_identifier': get_segment_field('OBX', 2),
        'obx_observation_sub_id': get_segment_field('OBX', 3),
        'obx_observation_value': get_segment_field('OBX', 4),
        'obx_units': get_segment_field('OBX', 5),
        'obx_references_range': get_segment_field('OBX', 6),
        'obx_abnormal_flags': get_segment_field('OBX', 7),
        'obx_probability': get_segment_field('OBX', 8),
        'obx_nature_of_abnormal_test': get_segment_field('OBX', 9),
        'obx_observation_result_status': get_segment_field('OBX', 10),
        'obx_date_last_observation': get_segment_field('OBX', 11),
    }


def extract_health_system_name(index_pattern, table_mapping=None):
    """Extract health system name from index pattern and map using table_mapping
    (e.g., 'hl7-universityofcoloradohealth-yearly-2026' -> 'uchealth' via table_mapping)
    """
    # Remove wildcard if present
    clean_pattern = index_pattern.rstrip('*')
    parts = clean_pattern.split('-')
    if len(parts) >= 2 and parts[0] == 'hl7':
        # Extract the raw health system name from index
        raw_name = parts[1]

        # Use table_mapping if available to map to canonical name
        if table_mapping and raw_name in table_mapping:
            return table_mapping[raw_name]

        return raw_name
    return 'unknown'


def query_hl7_documents_batch(client, index_pattern, start_date=None, end_date=None, field_mapping=None, table_mapping=None, batch_callback=None):
    """
    Query HL7 documents using scroll API in batches
    Calls batch_callback(batch_docs) for each 10,000 document batch
    Returns health_system_name
    """
    # Default date range: last 30 days
    if end_date is None:
        end_date = datetime.now()
    if start_date is None:
        start_date = datetime(2025, 1, 1)  # Default to Jan 1, 2025

    query = {
        "query": {
            "range": {
                "timeStamp": {
                    "gte": start_date.isoformat(),
                    "lte": end_date.isoformat()
                }
            }
        },
        "track_total_hits": True
    }

    print(f"Querying index pattern: {index_pattern}")
    print(f"Date range: {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}")

    try:
        response = client.search(
            index=index_pattern,
            body=query,
            scroll='5m',
            size=1000,
            timeout=60
        )

        scroll_id = response['_scroll_id']
        hits = response['hits']['hits']
        total_docs = response['hits']['total']['value']
        processed_docs = 0
        batch_docs = []
        batch_size = 10000

        print(f"Total documents found: {total_docs}")

        # Process initial batch
        for hit in hits:
            doc = hit['_source']
            record = extract_json_fields(doc, field_mapping)
            record['index'] = hit['_index']
            batch_docs.append(record)

            if len(batch_docs) >= batch_size:
                # Call callback to process batch
                if batch_callback:
                    batch_callback(batch_docs)
                processed_docs += len(batch_docs)
                print(f"Processed: {processed_docs}/{total_docs} documents")
                batch_docs = []

        # Continue scrolling
        while hits:
            try:
                response = client.scroll(scroll_id=scroll_id, scroll='5m')
                hits = response['hits']['hits']

                if hits:
                    for hit in hits:
                        doc = hit['_source']
                        record = extract_json_fields(doc, field_mapping)
                        record['index'] = hit['_index']
                        batch_docs.append(record)

                        if len(batch_docs) >= batch_size:
                            # Call callback to process batch
                            if batch_callback:
                                batch_callback(batch_docs)
                            processed_docs += len(batch_docs)
                            print(f"Processed: {processed_docs}/{total_docs} documents")
                            batch_docs = []

            except Exception as e:
                print(f"\nError during scroll: {e}")
                break

        # Process remaining documents
        if batch_docs:
            if batch_callback:
                batch_callback(batch_docs)
            processed_docs += len(batch_docs)
            print(f"Processed: {processed_docs}/{total_docs} documents")

        print(f"\nCompleted processing {processed_docs} documents")

        # Clear scroll context
        try:
            client.clear_scroll(scroll_id=scroll_id)
        except:
            pass

        # Extract health system name from the index and map it
        health_system_name = extract_health_system_name(index_pattern, table_mapping)

        return health_system_name

    except Exception as e:
        print(f"Error querying documents: {e}")
        return 'unknown'


def write_results_to_csv(results, filename):
    """Write results to CSV file"""
    if not results:
        print("No results to write")
        return

    try:
        fieldnames = list(results[0].keys())

        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            for result in results:
                writer.writerow(result)

        print(f"Results written to {filename}")
        return True

    except Exception as e:
        print(f"Error writing to CSV: {e}")
        return False


def upload_to_s3(local_file, s3_bucket, s3_key):
    """Upload file to S3"""
    try:
        s3_client = boto3.client('s3')
        s3_client.upload_file(local_file, s3_bucket, s3_key)
        print(f"  ✓ Uploaded to s3://{s3_bucket}/{s3_key}")

        # Delete local file after successful upload
        os.remove(local_file)
        print(f"  ✓ Deleted local file: {os.path.basename(local_file)}")
        return True

    except Exception as e:
        print(f"  ✗ Error uploading to S3: {e}")
        return False


def load_config(config_file):
    """Load configuration from JSON file"""
    try:
        with open(config_file, 'r') as f:
            config = json.load(f)
        print(f"✓ Loaded configuration from: {config_file}")
        return config
    except Exception as e:
        print(f"✗ Error loading configuration: {e}")
        return None


def main():
    # Parse command-line arguments
    parser = argparse.ArgumentParser(description='OpenSearch HL7 Query Tool')
    parser.add_argument('--config', help='Path to configuration JSON file')
    parser.add_argument('--index-pattern', help='OpenSearch index pattern')
    parser.add_argument('--start-date', help='Start date (YYYY-MM-DD)')
    parser.add_argument('--end-date', help='End date (YYYY-MM-DD)')
    parser.add_argument('--max-docs', type=int, default=10000, help='Maximum documents to retrieve')
    parser.add_argument('--output-dir', help='Output directory for CSV files')
    parser.add_argument('--table-name', help='Table name for S3 subdirectory organization')

    args = parser.parse_args()

    print("=" * 80)
    print("OpenSearch HL7 Query Tool")
    print("=" * 80)

    # Load configuration if provided
    config = {}
    if args.config:
        config = load_config(args.config)
        if not config:
            print("✗ Failed to load configuration. Exiting.")
            return

    # Get parameters from config or command-line arguments
    index_pattern = args.index_pattern or config.get('index_pattern', 'hl7-ardent*')
    start_date_str = args.start_date or config.get('start_date', '2024-08-01')
    end_date_str = args.end_date or config.get('end_date', datetime.now().strftime('%Y-%m-%d'))
    max_docs = args.max_docs or config.get('max_docs', 10000)
    output_dir = args.output_dir or config.get('output_directory', '/tmp')
    table_name = args.table_name or config.get('table_name', 'hl7_data')

    # Parse dates
    try:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d')
    except ValueError as e:
        print(f"✗ Invalid date format: {e}")
        return

    # Ensure output directory exists
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        print(f"✓ Created output directory: {output_dir}")

    # Connect to OpenSearch
    try:
        client = connect_to_opensearch()
    except Exception as e:
        print(f"✗ Failed to create OpenSearch client: {e}")
        return

    # Test connection
    try:
        info = client.info()
        print(f"✓ Connected to cluster: {info['cluster_name']}")
        print(f"  Version: {info['version']['number']}")
        print("-" * 80)
    except Exception as e:
        print(f"✗ Failed to connect to OpenSearch: {e}")
        return

    # Get available HL7 indexes
    hl7_indexes = get_hl7_indexes(client)
    print(f"\nFound {len(hl7_indexes)} HL7 indexes:")
    for idx in hl7_indexes[:10]:  # Show first 10
        print(f"  - {idx}")
    if len(hl7_indexes) > 10:
        print(f"  ... and {len(hl7_indexes) - 10} more")

    print(f"\n{'='*80}")
    print("Query Configuration:")
    print(f"  Start date: {start_date.strftime('%Y-%m-%d')}")
    print(f"  End date: {end_date.strftime('%Y-%m-%d')}")
    print(f"  Max documents per index: {max_docs}")
    print(f"  Output directory: {output_dir}")
    print(f"{'='*80}")

    # Get list of indexes from config or use index pattern
    indexes_to_query = config.get('indexes', [])
    if not indexes_to_query:
        # Fallback to index pattern if no indexes list in config
        indexes_to_query = [index_pattern]

    # Get field mapping and table mapping from config
    field_mapping = config.get('field_mapping', None)
    table_mapping = config.get('table_mapping', None)

    print(f"\nQuerying {len(indexes_to_query)} indexes from configuration...")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    batch_counter = {}  # Track batch number per index

    def process_batch(batch_docs, current_index_name, current_health_system):
        """Callback to process each batch of documents"""
        if not batch_docs:
            return

        # Track batch number for this index
        if current_index_name not in batch_counter:
            batch_counter[current_index_name] = 1
        else:
            batch_counter[current_index_name] += 1

        batch_num = batch_counter[current_index_name]

        # Create filename with batch number if multiple batches
        if batch_num == 1:
            csv_filename = f"hl7_query_{current_index_name}_{timestamp}.csv"
        else:
            csv_filename = f"hl7_query_{current_index_name}_{timestamp}_part{batch_num}.csv"

        csv_file_path = os.path.join(output_dir, csv_filename)

        # Write batch to CSV
        success = write_results_to_csv(batch_docs, csv_file_path)

        if success:
            print(f"\n✓ [{current_index_name}] Exported {len(batch_docs):,} records (batch {batch_num})")
            print(f"  File: {csv_filename}")

            # Upload to S3 immediately
            if config.get('s3', {}).get('enabled', False):
                s3_bucket = config['s3'].get('bucket')
                s3_base_prefix = config['s3'].get('prefix', '')

                if not s3_bucket:
                    print(f"  ✗ S3 bucket not configured")
                else:
                    # Include health system in path: prefix/health_system/filename
                    s3_key = f"{s3_base_prefix}{current_health_system}/{csv_filename}"
                    s3_success = upload_to_s3(csv_file_path, s3_bucket, s3_key)

                    if s3_success:
                        print(f"  ✓ Uploaded to S3 and deleted local file")
                    else:
                        print(f"  ✗ S3 upload failed, local file kept")
            else:
                print(f"  ⚠ S3 upload disabled")
        else:
            print(f"\n✗ [{current_index_name}] Failed to write CSV file")

    # Query indexes and process in batches
    total_documents = 0
    for idx, index_name in enumerate(indexes_to_query, 1):
        print(f"\n[{idx}/{len(indexes_to_query)}] Querying index: {index_name}")

        # Refresh AWS credentials before each query to avoid token expiration
        try:
            client = connect_to_opensearch()
            print("  ✓ Refreshed AWS credentials")
        except Exception as e:
            print(f"  ✗ Failed to refresh credentials: {e}")
            continue

        # Detect health system for organizing S3 folders
        health_system = extract_health_system_name(index_name, table_mapping)

        # Create lambda to capture current index and health system
        def batch_callback(batch_docs, i=index_name, h=health_system):
            process_batch(batch_docs, i, h)

        # Query with batch processing
        detected_health_system = query_hl7_documents_batch(
            client,
            index_name,
            start_date=start_date,
            end_date=end_date,
            field_mapping=field_mapping,
            table_mapping=table_mapping,
            batch_callback=batch_callback
        )

    print(f"\n{'='*80}")
    print("All documents processed and uploaded to S3")
    print(f"{'='*80}")


if __name__ == "__main__":
    main()
