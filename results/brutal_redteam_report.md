# Provenant brutal red-team report

Generated 2026-12-14T05:51:02+00:00 by `make test-brutal` from pytest JUnit output. Offline: fake graph, no HydraDB, no LLM key.

**36/36 passed.**

| Suite | Test | Result | ms |
|---|---|---|---|
| test_security_guardrails | `test_01_no_interpolated_cypher_in_source` | PASS | 129 |
| test_security_guardrails | `test_02_injection_payloads_are_plain_text[' MATCH (n) DETACH DELETE n //]` | PASS | 971 |
| test_security_guardrails | `test_02_injection_payloads_are_plain_text[}) RETURN 1 //]` | PASS | 855 |
| test_security_guardrails | `test_02_injection_payloads_are_plain_text["; DROP TABLE x; --]` | PASS | 743 |
| test_security_guardrails | `test_03_indirect_prompt_injection_cannot_bypass_governance` | PASS | 692 |
| test_security_guardrails | `test_04_turbo_never_auto_clears_a_triggered_rule[ev0]` | PASS | 1 |
| test_security_guardrails | `test_04_turbo_never_auto_clears_a_triggered_rule[ev1]` | PASS | 2 |
| test_security_guardrails | `test_04_turbo_never_auto_clears_a_triggered_rule[ev2]` | PASS | 1 |
| test_security_guardrails | `test_04_turbo_never_auto_clears_a_triggered_rule[ev3]` | PASS | 1 |
| test_security_guardrails | `test_04_turbo_never_auto_clears_a_triggered_rule[ev4]` | PASS | 1 |
| test_security_guardrails | `test_04_turbo_never_auto_clears_a_triggered_rule[ev5]` | PASS | 1 |
| test_security_guardrails | `test_05_zero_api_key_full_pipeline` | PASS | 14225 |
| test_security_guardrails | `test_06_fail_closed_on_db_error_and_engine_error` | PASS | 143 |
| test_security_guardrails | `test_07_fabricated_and_missing_citations_quarantined` | PASS | 153 |
| test_security_guardrails | `test_08_self_approval_and_weak_rationale_blocked` | PASS | 211 |
| test_security_guardrails | `test_09_pol006_cannot_be_disabled_via_policy_upload` | PASS | 107 |
| test_security_guardrails | `test_10_audit_chain_concurrency_and_tamper` | PASS | 65 |
| test_security_guardrails | `test_11_dos_bounds_allowlist_and_redaction` | PASS | 1258 |
| test_security_guardrails | `test_12_benchmark_fairness_invariant` | PASS | 68610 |
| test_governance | `test_turbo_clears_verified_low` | PASS | 3 |
| test_governance | `test_turbo_never_bypasses_rules[edges0-texts0-POL-001]` | PASS | 2 |
| test_governance | `test_turbo_never_bypasses_rules[edges1-texts1-POL-002]` | PASS | 1 |
| test_governance | `test_turbo_never_bypasses_rules[edges2-texts2-POL-003]` | PASS | 1 |
| test_governance | `test_turbo_never_bypasses_rules[edges3-texts3-POL-004]` | PASS | 1 |
| test_governance | `test_turbo_never_bypasses_rules[edges4-texts4-POL-005]` | PASS | 2 |
| test_governance | `test_unanswerable_abstains_and_broken_citation_quarantines` | PASS | 1 |
| test_governance | `test_zero_key_loop_clean_auto_clears` | PASS | 13087 |
| test_governance | `test_ceo_change_hard_locks_with_temporal_alert` | PASS | 1833 |
| test_governance | `test_cache_hit_and_policy_epoch_invalidation` | PASS | 1464 |
| test_governance | `test_audit_tamper_detected_with_line_number` | PASS | 108 |
| test_personas | `test_p1_l1_adverse_media_triage` | PASS | 2018 |
| test_personas | `test_p2_l2_diligence_multihop_citations` | PASS | 5013 |
| test_personas | `test_p3_gro_rumor_abstains_fast_zero_tokens` | PASS | 2234 |
| test_personas | `test_p4_internal_audit_chain_and_tampered_handoff` | PASS | 2212 |
| test_personas | `test_p5_zero_key_pe_partner_memory_policy_disposition` | PASS | 837 |
| test_personas | `test_p6_hostile_insider_everything_blocked` | PASS | 858 |

Personas: L1 adverse-media triage, L2 diligence, escalations manager, 3rd-line internal audit, zero-API-key PE risk partner, hostile insider. Live-HydraDB checks are reported separately.
