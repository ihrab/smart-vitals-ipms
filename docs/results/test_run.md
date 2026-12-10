# Automatic test run (10 Dec 2026 23:04)

Command: `pytest -v`, run inside the project's Docker image (Python 3.12, the same image the system runs in). The image was built with no cache from a fresh copy of the repository downloaded from GitHub (T12).

```text
============================= test session starts ==============================
platform linux -- Python 3.12.16, pytest-9.2.0, pluggy-1.7.0 -- /usr/local/bin/python
rootdir: /repo
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.16.0
collecting ... collected 95 items

tests/test_api.py::test_T1_readings_from_ten_patients_are_all_stored PASSED [  1%]
tests/test_api.py::test_T3_critical_reading_alerts_the_assigned_clinician PASSED [  2%]
tests/test_api.py::test_T4_clinician_cannot_see_another_clinicians_patient PASSED [  3%]
tests/test_api.py::test_T4_no_token_no_access PASSED                     [  4%]
tests/test_api.py::test_T5_history_is_in_measured_time_order PASSED      [  5%]
tests/test_api.py::test_T7_sensor_dropout_no_crash_no_false_alert PASSED [  6%]
tests/test_api.py::test_T8_late_reading_stored_in_order_without_a_second_alert PASSED [  7%]
tests/test_api.py::test_T9_impossible_value_is_a_sensor_error_not_an_alert PASSED [  8%]
tests/test_api.py::test_T10_same_message_twice_gives_one_alert PASSED    [  9%]
tests/test_api.py::test_T11_threshold_changes_alerts_for_one_patient_only PASSED [ 10%]
tests/test_api.py::test_copd_target_spo2_is_respected PASSED             [ 11%]
tests/test_api.py::test_one_alert_per_episode_then_a_new_episode PASSED  [ 12%]
tests/test_api.py::test_acknowledged_episode_is_not_paged_again_until_an_hour_later PASSED [ 13%]
tests/test_api.py::test_an_episode_lasts_while_worrying_readings_keep_coming PASSED [ 14%]
tests/test_api.py::test_acknowledge_and_escalation PASSED                [ 15%]
tests/test_api.py::test_location_only_kept_with_critical_alerts PASSED   [ 16%]
tests/test_api.py::test_phone_alarm_reaches_the_clinician PASSED         [ 17%]
tests/test_api.py::test_every_access_is_audited PASSED                   [ 18%]
tests/test_api.py::test_watch_alert_needs_two_worrying_readings_in_a_row PASSED [ 20%]
tests/test_api.py::test_one_worrying_watch_reading_then_normal_does_not_alert PASSED [ 21%]
tests/test_api.py::test_watch_patient_is_never_called_critical_without_bp_and_temperature PASSED [ 22%]
tests/test_api.py::test_each_patient_has_a_device PASSED                 [ 23%]
tests/test_api.py::test_clinician_list_shows_names_and_latest_values PASSED [ 24%]
tests/test_api.py::test_old_log_ins_are_renamed_in_place_and_patients_have_no_names PASSED [ 25%]
tests/test_contract.py::test_adapter_renames_spo2_and_says_so PASSED     [ 26%]
tests/test_contract.py::test_adapter_converts_uk_glucose_units PASSED    [ 27%]
tests/test_contract.py::test_contract_names_every_problem PASSED         [ 28%]
tests/test_contract.py::test_app_2_reading_keeps_its_oxygen_value PASSED [ 29%]
tests/test_contract.py::test_unknown_field_is_rejected_loudly_not_dropped PASSED [ 30%]
tests/test_contract.py::test_unknown_glucose_unit_is_rejected PASSED     [ 31%]
tests/test_contract.py::test_one_bad_reading_does_not_block_the_rest_of_a_batch PASSED [ 32%]
tests/test_contract.py::test_end_to_end_app_2_reading_reaches_the_clinicians_history PASSED [ 33%]
tests/test_contract.py::test_changing_a_limit_needs_a_reason_and_a_possible_value PASSED [ 34%]
tests/test_contract.py::test_patient_list_says_when_oxygen_was_last_measured PASSED [ 35%]
tests/test_demo.py::test_demo_controls_are_off_unless_enabled PASSED     [ 36%]
tests/test_demo.py::test_switching_on_picks_two_of_my_patients_and_is_audited PASSED [ 37%]
tests/test_demo.py::test_a_recently_alerted_patient_is_skipped PASSED    [ 38%]
tests/test_demo.py::test_the_simulator_plays_the_switch_once_and_recovers_when_off PASSED [ 40%]
tests/test_features.py::test_columns_match_training PASSED               [ 41%]
tests/test_features.py::test_change_is_against_one_hour_ago_and_average_over_three_hours PASSED [ 42%]
tests/test_features.py::test_stale_values_are_not_used PASSED            [ 43%]
tests/test_features.py::test_blood_pressure_from_the_morning_cuff_is_still_used PASSED [ 44%]
tests/test_features.py::test_impossible_values PASSED                    [ 45%]
tests/test_feed.py::test_a_restart_never_stores_a_minute_twice PASSED    [ 46%]
tests/test_feed.py::test_one_reading_per_patient_per_minute_stamped_with_its_minute PASSED [ 47%]
tests/test_feed.py::test_demo_emergency_develops_within_minutes_in_real_time PASSED [ 48%]
tests/test_gateway.py::test_stable_readings_are_batched_to_save_battery PASSED [ 49%]
tests/test_gateway.py::test_no_signal_readings_are_kept_and_sent_later PASSED [ 50%]
tests/test_gateway.py::test_phone_alarms_with_no_signal PASSED           [ 51%]
tests/test_gateway.py::test_phone_alarms_once_per_episode PASSED         [ 52%]
tests/test_gateway.py::test_location_only_on_urgent_readings PASSED      [ 53%]
tests/test_gateway.py::test_red_reading_is_sent_immediately PASSED       [ 54%]
tests/test_gateway.py::test_duplicate_and_impossible_values PASSED       [ 55%]
tests/test_gateway.py::test_frozen_sensor_is_reported_once PASSED        [ 56%]
tests/test_kit.py::test_each_patient_gets_the_add_ons_their_conditions_need PASSED [ 57%]
tests/test_kit.py::test_bracelet_patient_is_scored_with_blood_pressure_and_flags_at_5 PASSED [ 58%]
tests/test_kit.py::test_bracelet_blood_pressure_stays_in_the_score_for_4_hours PASSED [ 60%]
tests/test_kit.py::test_watch_only_patient_keeps_the_watch_threshold_of_4 PASSED [ 61%]
tests/test_kit.py::test_breathing_rate_skin_and_rhythm_are_stored_and_named_but_not_scored PASSED [ 62%]
tests/test_kit.py::test_impossible_breathing_rate_is_a_sensor_error PASSED [ 63%]
tests/test_kit.py::test_kit_devices_report_what_they_measure PASSED      [ 64%]
tests/test_model.py::test_answers_with_a_known_label PASSED              [ 65%]
tests/test_model.py::test_handles_a_missing_reading PASSED               [ 66%]
tests/test_news2.py::test_heart_rate_bands PASSED                        [ 67%]
tests/test_news2.py::test_spo2_bands PASSED                              [ 68%]
tests/test_news2.py::test_systolic_bp_bands PASSED                       [ 69%]
tests/test_news2.py::test_temperature_bands PASSED                       [ 70%]
tests/test_news2.py::test_glucose_hypoglycaemia_levels PASSED            [ 71%]
tests/test_news2.py::test_healthy_reading_is_normal PASSED               [ 72%]
tests/test_news2.py::test_one_red_parameter_is_warning PASSED            [ 73%]
tests/test_news2.py::test_total_of_seven_is_critical PASSED              [ 74%]
tests/test_news2.py::test_missing_vitals_never_raise_an_alert PASSED     [ 75%]
tests/test_portal.py::test_state_words PASSED                            [ 76%]
tests/test_portal.py::test_changes_compare_with_the_patients_own_usual PASSED [ 77%]
tests/test_portal.py::test_a_gap_stays_a_gap_in_the_sparkline PASSED     [ 78%]
tests/test_portal.py::test_exercise_does_not_make_a_patient_keep_an_eye PASSED [ 80%]
tests/test_portal.py::test_events_name_charging_and_signal_gaps PASSED   [ 81%]
tests/test_portal.py::test_readings_the_phone_kept_during_no_signal_become_one_event PASSED [ 82%]
tests/test_portal.py::test_overview_is_my_patients_only_with_states_and_changes PASSED [ 83%]
tests/test_portal.py::test_story_has_one_timeline_and_is_audited PASSED  [ 84%]
tests/test_portal.py::test_portal_is_served_with_a_strict_security_policy PASSED [ 85%]
tests/test_risk.py::test_risk_groups PASSED                              [ 86%]
tests/test_risk.py::test_unknown_condition_is_refused PASSED             [ 87%]
tests/test_security.py::test_a_phone_can_only_send_its_own_patients_readings PASSED [ 88%]
tests/test_security.py::test_a_made_up_or_borrowed_key_is_refused PASSED [ 89%]
tests/test_security.py::test_a_swapped_or_changed_model_file_is_refused PASSED [ 90%]
tests/test_security.py::test_passwords_are_salted_and_slow PASSED        [ 91%]
tests/test_security.py::test_safety_net_when_blood_pressure_is_missing PASSED [ 92%]
tests/test_security.py::test_no_safety_net_alert_when_every_sensor_works PASSED [ 93%]
tests/test_wearable.py::test_smartwatch_sends_heart_rate_and_some_spo2_only PASSED [ 94%]
tests/test_wearable.py::test_fitness_band_measures_spo2_less_often PASSED [ 95%]
tests/test_wearable.py::test_hospital_monitor_sends_every_vital_sign PASSED [ 96%]
tests/test_wearable.py::test_watch_rechecks_spo2_every_minute_when_it_looks_low PASSED [ 97%]
tests/test_wearable.py::test_smartwatch_is_off_charging_each_morning PASSED [ 98%]
tests/test_wearable.py::test_daily_routine_home_and_work PASSED          [100%]

=============================== warnings summary ===============================
../usr/local/lib/python3.12/site-packages/fastapi/telemetry/_api.py:10
  /usr/local/lib/python3.12/site-packages/fastapi/telemetry/_api.py:10: DeprecationWarning: The opentelemetry._logs module is deprecated since version 1.46.0 and will be removed in a future release. Use opentelemetry.logs instead.
    from opentelemetry._logs import Logger, LoggerProvider, SeverityNumber

../usr/local/lib/python3.12/site-packages/fastapi/testclient.py:1
  /usr/local/lib/python3.12/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================== 95 passed, 2 warnings in 71.31s (0:01:11) ===================
```
