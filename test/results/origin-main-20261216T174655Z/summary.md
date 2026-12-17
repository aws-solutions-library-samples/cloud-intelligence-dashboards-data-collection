# From-scratch test: FAIL

- Profile: pr-new, prefix `CID-DC-`
- Tests: 40 passed, 24 failed, 0 skipped
- CloudFormation failures: 0

## Failed tests

| Test | Message |
|---|---|
| `test_support_cases_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.support_cases_data' does not exist |
| `test_support_cases_communications` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.support_cases_communications' does not exist |
| `test_support_cases_status` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.support_cases_status' does not exist |
| `test_inventory_workspaces_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.inventory_workspaces_data' does not exist |
| `test_inventory_ami_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.inventory_ami_data' does not exist |
| `test_inventory_snapshot_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.inventory_snapshot_data' does not exist |
| `test_trusted_advisor_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.trusted_advisor_data' does not exist |
| `test_workspaces_metrics_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.workspaces_metrics_data' does not exist |
| `test_transit_gateway_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.transit_gateway_data' does not exist |
| `test_ops_agent_tables_exist_with_expected_columns` | AssertionError: ops_agent_tasks_data is missing columns ['account_id', 'agent_space_id', 'created_at', 'execution_id', 'linked_recommendations', 'reference_system', 'status', 'task_id', 'task_type'] |
| `test_opensearch_domains_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.inventory_opensearch_domains_data' does not exist |
| `test_elasticache_clusters_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.inventory_elasticache_clusters_data' does not exist |
| `test_eks_clusters_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.inventory_eks_data' does not exist |
| `test_compute_optimizer_export_triggered` | AssertionError: started 0 jobs. Expected 8. Not all jobs launched |
| `test_health_events_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.health_events_detail_data' does not exist |
| `test_license_manager_grants` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.license_manager_grants' does not exist |
| `test_license_manager_licenses` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.license_manager_licenses' does not exist |
| `test_servicequotas_history` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.service_quotas_history' does not exist |
| `test_resilience_hub_application_details` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.resilience_hub_application_details' does not exist |
| `test_marketplace_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.agreements' does not exist |
| `test_content_of_summary_not_empty` | Exception: no Summary produced in 30s |
| `test_rds_maintenance_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.rds_maintenance_data' does not exist |
| `test_kiro_user_activity_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.kiro_user_activity' does not exist |
| `test_bedrock_logs_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.bedrock_logs' does not exist |

Full output: `run.log`. Lambda and Step Function errors of the modules: `test/diagnose.sh`.
