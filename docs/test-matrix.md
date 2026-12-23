# Test matrix (T19)

Every property in the T19 card, mapped to the tests that prove it. `backend/tests/unit/test_test_matrix.py` checks that each row points at a real test and that no property loses its last row. Spec sections refer to `RAG_STUDIO_SPEC.md`; markers are `unit`, `integration` (needs Redis and Chroma), `slow`, `live` and `playwright` (against the compose stack).

| property | spec section | owner ticket | test path::name | marker |
|---|---|---|---|---|
| configuration immutability | 17 | T06 | `backend/tests/integration/test_config_immutability.py::test_raw_sql_cannot_change_remove_or_replace_a_row` | integration |
| configuration immutability | 17 | T06 | `backend/tests/integration/test_pipeline_runner.py::test_stages_read_only_the_snapshot_even_after_config_and_prompt_edits` | integration |
| configuration immutability | 17 | T14 | `backend/tests/integration/test_retrieval_evidence.py::test_frozen_snapshot_survives_new_config_and_code_revision` | integration |
| configuration immutability | 17 | T15 | `backend/tests/integration/test_chat_flow.py::test_each_message_has_its_own_snapshot_unchanged_by_later_edits` | integration |
| configuration immutability | 17 | T06 | `backend/tests/unit/test_pipeline_config.py::test_hash_independent_of_key_order` | unit |
| prompt versioning | 17 | T05 | `backend/tests/integration/test_prompt_store.py::test_save_sets_revision_parent_hash_and_leaves_r1_untouched` | integration |
| prompt versioning | 17 | T05 | `backend/tests/integration/test_prompt_resolution.py::test_resolved_revision_1_unchanged_after_revision_2_saved` | integration |
| prompt versioning | 17 | T19 | `backend/tests/integration/test_prompt_sentinel.py::test_chat_rewrite_and_answer_use_the_saved_default_versions` | integration |
| prompt versioning | 17 | T19 | `backend/tests/integration/test_prompt_sentinel.py::test_judge_uses_the_saved_default_version` | integration |
| prompt versioning | 17 | T07 | `backend/tests/integration/test_pipeline_recovery.py::test_worker_process_reads_the_snapshot_not_the_edited_prompt` | integration |
| prompt versioning | 17 | T05 | `backend/tests/unit/test_no_hardcoded_prompts.py::test_no_prompt_text_outside_seed_modules` | unit |
| index isolation | 21 | T11 | `backend/tests/integration/test_vectors_api.py::test_two_variants_with_different_dimensions_stay_isolated` | integration |
| index isolation | 21 | T11 | `backend/tests/integration/test_index_stages.py::test_second_variant_with_other_dimensions_leaves_first_untouched` | integration |
| index isolation | 21 | T14 | `backend/tests/integration/test_retrieval_evidence.py::test_old_and_new_variants_queryable_side_by_side` | integration |
| index isolation | 18 | T17 | `backend/tests/integration/test_experiment_create_api.py::test_experiment_create_validation` | integration |
| original evidence preservation | 4 | T14 | `backend/tests/integration/test_retrieval_evidence.py::test_missing_asset_file_and_deleted_chunk_still_200` | integration |
| original evidence preservation | 4 | T14 | `backend/tests/integration/test_retrieval_evidence_api.py::test_run_survives_chunk_deletion_with_evidence_unavailable` | integration |
| original evidence preservation | 6 | T08 | `backend/tests/integration/test_artifacts_api.py::test_crop_is_served_with_its_stored_sha256_and_safe_headers` | integration |
| cancellation | 3 | T07 | `backend/tests/integration/test_pipeline_runner.py::test_cancel_while_running_stops_at_the_next_check` | integration |
| cancellation | 3 | T07 | `backend/tests/integration/test_pipeline_runner.py::test_cancel_before_start_is_final_and_the_task_exits_at_the_claim` | integration |
| cancellation | 18 | T17 | `backend/tests/integration/test_experiment_run.py::test_cancel_mid_run_then_retry` | integration |
| cancellation | 9 | T07 | `backend/tests/integration/test_pipeline_recovery.py::test_cancelled_run_is_not_resurrected_after_a_worker_loss` | integration |
| retries | 9 | T07 | `backend/tests/integration/test_pipeline_runner.py::test_transient_errors_retry_with_backoff_then_succeed` | integration |
| retries | 9 | T07 | `backend/tests/integration/test_pipeline_runner.py::test_retry_keeps_identity_and_does_not_rerun_completed_stages` | integration |
| retries | 3 | T11 | `backend/tests/integration/test_index_stages.py::test_retry_after_embed_makes_zero_embedding_calls_and_count_stays` | integration |
| retries | 18 | T17 | `backend/tests/integration/test_experiment_run.py::test_retry_failed_only` | integration |
| retries | 9 | T03 | `backend/tests/unit/test_write_retry.py::test_retries_only_lock_errors` | unit |
| SQLite concurrency | 9 | T03 | `backend/tests/integration/test_concurrent_writers.py::test_api_and_worker_processes_write_concurrently_without_loss` | integration |
| SQLite concurrency | 9 | T03 | `backend/tests/integration/test_concurrent_writers.py::test_held_lock_gives_503_with_retry_after_then_succeeds_after_release` | integration |
| SQLite concurrency | 9 | T04 | `backend/tests/integration/test_upload_atomicity.py::test_held_write_lock_is_503_with_no_file` | integration |
| duplicate handling | 3 | T04 | `backend/tests/integration/test_documents_api.py::test_duplicate_same_kb_409_other_kb_202` | integration |
| duplicate handling | 3 | T04 | `backend/tests/integration/test_documents_api.py::test_parallel_identical_uploads_one_202_one_409` | integration |
| duplicate handling | 6 | T03 | `backend/tests/integration/test_knowledge_bases_api.py::test_duplicate_name_is_409_case_insensitive_with_envelope` | integration |
| duplicate handling | 9 | T07 | `backend/tests/integration/test_pipeline_recovery.py::test_double_delivery_runs_each_stage_once` | integration |
| duplicate handling | 18 | T18 | `backend/tests/integration/test_judge.py::test_judge_twice_creates_no_duplicates` | integration |
| document deletion | 3 | T04 | `backend/tests/integration/test_documents_api.py::test_delete_document` | integration |
| document deletion | 21 | T11 | `backend/tests/integration/test_vector_lifecycle.py::test_document_delete_cleans_both_variants_and_retries_while_chroma_down` | integration |
| document deletion | 6 | T08 | `backend/tests/integration/test_artifact_cleanup.py::test_deleting_a_document_removes_its_artifact_rows_and_directory` | integration |
| resource cleanup | 9 | T04 | `backend/tests/unit/test_storage.py::test_sweep_removes_old_parts_trash_orphans_keeps_referenced_and_young` | unit |
| resource cleanup | 9 | T04 | `backend/tests/integration/test_upload_atomicity.py::test_restart_keeps_documents_and_sweeps_debris` | integration |
| resource cleanup | 21 | T11 | `backend/tests/integration/test_vector_lifecycle.py::test_reconcile_deletes_orphan_fails_cancelled_building_keeps_ready` | integration |
| resource cleanup | 6 | T08 | `backend/tests/integration/test_artifact_cleanup.py::test_sweep_removes_orphan_artifact_and_run_directories_only` | integration |
| storage consistency | 21 | T11 | `backend/tests/integration/test_index_stages.py::test_chroma_count_matches_record_count_with_a_fresh_client` | integration |
| storage consistency | 21 | T11 | `backend/tests/integration/test_index_stages.py::test_validate_fails_on_dropped_record_and_foreign_kb` | integration |
| storage consistency | 6 | T08 | `backend/tests/integration/test_artifacts_api.py::test_file_deleted_from_disk_is_410` | integration |
| storage consistency | 6 | T03 | `backend/tests/integration/test_knowledge_bases_api.py::test_data_survives_a_new_app_on_the_same_file` | integration |
| error recovery | 9 | T07 | `backend/tests/integration/test_pipeline_recovery.py::test_killed_worker_resumes_from_checkpoint_after_reconcile` | integration |
| error recovery | 9 | T07 | `backend/tests/integration/test_pipeline_recovery.py::test_outbox_row_survives_a_dead_broker_and_the_api_reconciler_enqueues_it` | integration |
| error recovery | 18 | T19 | `backend/tests/integration/test_experiment_worker_kill.py::test_killed_worker_experiment_resumes_without_duplicates_or_lost_successes` | integration |
| error recovery | 4 | T15 | `backend/tests/integration/test_chat_flow.py::test_restart_interrupts_unfinished_answers_only` | integration |
| prompt injection defenses | 9 | T14 | `backend/tests/unit/test_evidence_wrapper.py::test_wrapper_neutralizes_injected_tags_and_keeps_content_verbatim` | unit |
| prompt injection defenses | 9 | T18 | `backend/tests/unit/test_evidence_wrapper.py::test_judge_answer_fence_cannot_be_closed_by_the_answer` | unit |
| prompt injection defenses | 9 | T19 | `backend/tests/integration/test_prompt_injection.py::test_injected_text_stays_inside_evidence_and_no_tools_are_bound` | integration |
| prompt injection defenses | 4 | T15 | `backend/tests/integration/test_chat_flow.py::test_unknown_citation_id_is_a_warning_not_a_row` | integration |
| input validation | 9 | T04 | `backend/tests/unit/test_storage.py::test_safe_path_rejects_escapes` | unit |
| input validation | 9 | T04 | `backend/tests/unit/test_storage.py::test_sanitize_filename_cases` | unit |
| input validation | 9 | T19 | `backend/tests/integration/test_path_safety_api.py::test_traversal_ids_never_reach_the_filesystem` | integration |
| input validation | 9 | T19 | `backend/tests/integration/test_path_safety_api.py::test_hostile_upload_names_are_sanitized_or_rejected` | integration |
| secret handling | 9 | T01 | `backend/tests/unit/test_config.py::test_secret_not_in_repr_or_startup_log` | unit |
| secret handling | 9 | T01 | `backend/tests/unit/test_config.py::test_every_logger_is_json_and_redacted` | unit |
| secret handling | 9 | T19 | `backend/tests/integration/test_secret_canary.py::test_key_stays_out_of_every_output_of_chat_and_experiment` | integration |
| secret handling | 9 | T19 | `backend/tests/integration/test_secret_canary.py::test_key_stays_out_of_real_process_logs_and_failed_runs` | integration |
| secret handling | 9 | T19 | `backend/tests/integration/test_secret_canary.py::test_connection_key_stays_in_its_own_table` | integration |
| secret handling | 9 | T19 | `backend/tests/unit/test_embedding_connections.py::test_add_connection_refuses_credentials_in_url` | unit |
| secret handling | 17 | T17 | `backend/tests/integration/test_experiment_create_api.py::test_manifest_has_no_secret` | integration |
| upload restrictions | 9 | T04 | `backend/tests/unit/test_validation.py::test_pdf_rejections` | unit |
| upload restrictions | 9 | T19 | `backend/tests/unit/test_validation.py::test_pdf_pixel_bomb_is_page_too_large` | unit |
| upload restrictions | 9 | T04 | `backend/tests/integration/test_documents_api.py::test_rejections_leave_nothing` | integration |
| upload restrictions | 9 | T04 | `backend/tests/integration/test_documents_api.py::test_rejects_oversize_and_encrypted_and_too_many_pages` | integration |
| upload restrictions | 9 | T04 | `backend/tests/integration/test_documents_api.py::test_oversize_body_is_rejected_while_streaming` | integration |
| request limits | 9 | T19 | `backend/tests/unit/test_limits.py::test_expensive_bucket_answers_429_with_envelope` | unit |
| request limits | 9 | T19 | `backend/tests/unit/test_limits.py::test_json_body_over_cap_is_413_by_length_and_when_chunked` | unit |
| request limits | 9 | T19 | `backend/tests/integration/test_request_limits_api.py::test_search_flood_is_429_with_the_shared_envelope` | integration |
| request limits | 9 | T19 | `backend/tests/integration/test_request_limits_api.py::test_oversized_json_is_413_and_creates_nothing` | integration |
| knowledge base isolation | 9 | T19 | `backend/tests/integration/test_kb_isolation_sweep.py::test_a_kb_a_address_with_a_kb_b_reference_is_404` | integration |
| knowledge base isolation | 9 | T19 | `backend/tests/integration/test_kb_isolation_sweep.py::test_a_read_of_one_kbs_data_holds_none_of_the_others_ids` | integration |
| knowledge base isolation | 9 | T19 | `backend/tests/integration/test_kb_isolation_sweep.py::test_every_operation_is_classified_and_no_entry_is_stale` | integration |
| knowledge base isolation | 4 | T14 | `backend/tests/integration/test_retrieval_evidence.py::test_cross_kb_variant_is_404_and_poisoned_record_never_selected` | integration |
| knowledge base isolation | 7 | T15 | `backend/tests/integration/test_conversations_api.py::test_patch_list_delete_and_isolation` | integration |
| complete end-to-end workflows | 5 | T07 | `frontend/e2e/stack/pipeline-live.spec.ts::failed run shows error and Retry reaches completed` | playwright |
| complete end-to-end workflows | 4 | T15 | `frontend/e2e/stack-chat/citation-opening.spec.ts::streams a Markdown answer, opens a cited page with a box` | playwright |
| complete end-to-end workflows | 18 | T17 | `frontend/e2e/stack-experiments/experiments.spec.ts::builder to run to live progress` | playwright |
| responsive UI checks | 19 | T19 | `frontend/e2e/stack-sweep/route-sweep.spec.ts::populated ${route}` | playwright |
| responsive UI checks | 19 | T19 | `frontend/e2e/stack-sweep/route-sweep.spec.ts::empty ${route}` | playwright |
| responsive UI checks | 19 | T19 | `frontend/e2e/stack-sweep/route-sweep.spec.ts::${path} ${trigger} dialog returns focus on Escape` | playwright |
| responsive UI checks | 19 | T02 | `frontend/e2e/ui/navigation.spec.ts::no horizontal overflow at each size` | playwright |
