# From-scratch test: FAIL

- Profile: pr-new, prefix `CID-DC-`
- Tests: 0 passed, 64 failed, 0 skipped
- CloudFormation failures: 2

## Failed tests

| Test | Message |
|---|---|
| `test_deployment_works` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_budgets_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_cost_anomaly_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_support_cases_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_support_cases_communications` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_support_cases_status` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_ecs_chargeback_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_inventory_workspaces_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_inventory_ami_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_inventory_ebs_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_inventory_snapshot_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_inventory_ec2_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_inventory_vpc_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_inventory_rds_snapshot_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_inventory_lambda_functions_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_inventory_network_interfaces_functions_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_rds_usage_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_organizations_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_trusted_advisor_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_workspaces_metrics_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_transit_gateway_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_ops_agent_tables_exist_with_expected_columns` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_opensearch_domains_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_elasticache_clusters_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_rds_db_instances_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_rds_db_clusters_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_eks_clusters_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_pricing_computesavingsplan_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_pricing_ec2_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_pricing_elasticache_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_pricing_opensearch_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_pricing_rds_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_pricing_lambda_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_pricing_regionnames_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_compute_optimizer_export_triggered` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_health_events_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_license_manager_grants` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_license_manager_licenses` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_quicksight_users` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_quicksight_groups` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_quicksight_groupmembership` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_servicequotas_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_servicequotas_history` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_aws_feeds_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_hashicorp_feeds_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_datadog_feeds_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_orca_security_feeds_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_wiz_feeds_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_crowdstrike_feeds_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_tenable_feeds_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_databricks_feeds_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_gitlab_feeds_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_circle_ci_feeds_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_resilience_hub_application_details` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_marketplace_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_content_of_summary_not_empty` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_rds_db_engine_versions_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_rds_db_major_engine_versions_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_ec2_instance_types_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_elasticache_engine_versions_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_elasticache_reserved_cache_nodes_offerings_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_rds_maintenance_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_kiro_user_activity_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |
| `test_bedrock_logs_data` | failed on setup with "RuntimeError: Teardown incomplete, stacks still exist (tables kept): CID-DC-OptimizationDataCollectionStack: DELETE_FAILED (The following resource(s) failed to delete: [S3Bucket] |

## CloudFormation failures

| Account | Stack | Resource | Reason |
|---|---|---|---|
| 237090007117 | CID-DC-OptimizationDataCollectionStack | CID-DC-OptimizationDataCollectionStack | The following resource(s) failed to delete: [S3Bucket].  |
| 237090007117 | CID-DC-OptimizationDataCollectionStack | S3Bucket | Resource handler returned message: "The bucket you tried to delete is not empty. You must delete all versions in the bucket. (Service: S3, Status Code: 409, Request ID: 3CJXD2WDX371NXXV, Extended Request ID: 2STWaHIW0soE/KS4lwiKB8LBHL58U4y9XJzRcS2LG9Pv679hdOvalYz2Oj2xIQqCmQah5aC7ePiSYmm0EtKi5FwlsxjBXSCl) (SDK Attempt Count: 1)" (RequestToken: 3c24b29f-ba51-f958-db05-4170ac7867d3, HandlerErrorCode: |

Full output: `run.log`. Lambda and Step Function errors of the modules: `test/diagnose.sh`.
