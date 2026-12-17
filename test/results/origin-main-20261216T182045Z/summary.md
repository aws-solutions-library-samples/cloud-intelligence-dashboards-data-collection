# From-scratch test: FAIL

- Profile: pr-new, prefix `CID-DC-`
- Tests: 44 passed, 20 failed, 0 skipped
- CloudFormation failures: 0

## Failed tests

| Test | Message |
|---|---|
| `test_support_cases_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.support_cases_data' does not exist |
| `test_support_cases_communications` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.support_cases_communications' does not exist |
| `test_support_cases_status` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.support_cases_status' does not exist |
| `test_inventory_workspaces_data` | AssertionError: inventory_workspaces_data is empty |
| `test_inventory_ami_data` | AssertionError: inventory_ami_data is empty |
| `test_inventory_snapshot_data` | AssertionError: inventory_snapshot_data is empty |
| `test_trusted_advisor_data` | AssertionError: trusted_advisor_data is empty |
| `test_workspaces_metrics_data` | AssertionError: workspaces_metrics_data is empty |
| `test_transit_gateway_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.transit_gateway_data' does not exist |
| `test_opensearch_domains_data` | AssertionError: opensearch_domains_data is empty |
| `test_elasticache_clusters_data` | AssertionError: elasticache_clusters_data is empty |
| `test_eks_clusters_data` | AssertionError: eks_clusters_data is empty |
| `test_compute_optimizer_export_triggered` | AssertionError: started 0 jobs. Expected 8. Not all jobs launched |
| `test_health_events_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.health_events_detail_data' does not exist |
| `test_license_manager_grants` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.license_manager_grants' does not exist |
| `test_license_manager_licenses` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.license_manager_licenses' does not exist |
| `test_servicequotas_history` | AssertionError: service_quotas_history is empty |
| `test_resilience_hub_application_details` | AssertionError: resiliencehub_daily_assessments is empty |
| `test_marketplace_data` | Exception: Athena query failed: TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.optimization_data.agreements' does not exist |
| `test_content_of_summary_not_empty` | Exception: no Summary produced in 30s |

Full output: `run.log`. Lambda and Step Function errors of the modules: `test/diagnose.sh`.
