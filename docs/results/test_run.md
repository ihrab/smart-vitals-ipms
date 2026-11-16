# Automatic test run (16 Nov 2026 10:46)

Command: `pytest -v`, run inside the project's Docker image (Python 3.12, the same image the system runs in).

```text
============================= test session starts ==============================
platform linux -- Python 3.12.16, pytest-9.2.0, pluggy-1.7.0 -- /usr/local/bin/python
rootdir: /repo
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.16.0
collecting ... collected 62 items

tests/test_api.py::test_T1_readings_from_ten_patients_are_all_stored PASSED [  1%]
tests/test_api.py::test_T3_critical_reading_alerts_the_assigned_clinician PASSED [  3%]
tests/test_api.py::test_T4_clinician_cannot_see_another_clinicians_patient PASSED [  4%]
tests/test_api.py::test_T4_no_token_no_access PASSED                     [  6%]
tests/test_api.py::test_T5_history_is_in_measured_time_order PASSED      [  8%]
tests/test_api.py::test_T7_sensor_dropout_no_crash_no_false_alert PASSED [  9%]
tests/test_api.py::test_T8_late_reading_stored_in_order_without_a_second_alert PASSED [ 11%]
tests/test_api.py::test_T9_impossible_value_is_a_sensor_error_not_an_alert PASSED [ 12%]
tests/test_api.py::test_T10_same_message_twice_gives_one_alert PASSED    [ 14%]
tests/test_api.py::test_T11_threshold_changes_alerts_for_one_patient_only PASSED [ 16%]
tests/test_api.py::test_copd_target_spo2_is_respected PASSED             [ 17%]
tests/test_api.py::test_one_alert_per_episode_then_a_new_episode PASSED  [ 19%]
tests/test_api.py::test_acknowledge_and_escalation PASSED                [ 20%]
tests/test_api.py::test_location_only_kept_with_critical_alerts PASSED   [ 22%]
tests/test_api.py::test_phone_alarm_reaches_the_clinician PASSED         [ 24%]
tests/test_api.py::test_every_access_is_audited PASSED                   [ 25%]
tests/test_api.py::test_watch_alert_needs_two_worrying_readings_in_a_row PASSED [ 27%]
tests/test_api.py::test_one_worrying_watch_reading_then_normal_does_not_alert PASSED [ 29%]
tests/test_api.py::test_watch_patient_is_never_called_critical_without_bp_and_temperature PASSED [ 30%]
tests/test_api.py::test_each_patient_has_a_device PASSED                 [ 32%]
tests/test_contract.py::test_adapter_renames_spo2_and_says_so PASSED     [ 33%]
tests/test_contract.py::test_adapter_converts_uk_glucose_units PASSED    [ 35%]
tests/test_contract.py::test_contract_names_every_problem PASSED         [ 37%]
tests/test_contract.py::test_app_2_reading_keeps_its_oxygen_value PASSED [ 38%]
tests/test_contract.py::test_unknown_field_is_rejected_loudly_not_dropped PASSED [ 40%]
tests/test_contract.py::test_unknown_glucose_unit_is_rejected PASSED     [ 41%]
tests/test_contract.py::test_one_bad_reading_does_not_block_the_rest_of_a_batch PASSED [ 43%]
tests/test_contract.py::test_end_to_end_app_2_reading_reaches_the_clinicians_history PASSED [ 45%]
tests/test_contract.py::test_changing_a_limit_needs_a_reason_and_a_possible_value PASSED [ 46%]
tests/test_contract.py::test_patient_list_says_when_oxygen_was_last_measured PASSED [ 48%]
tests/test_features.py::test_columns_match_training PASSED               [ 50%]
tests/test_features.py::test_change_is_against_one_hour_ago_and_average_over_three_hours PASSED [ 51%]
tests/test_features.py::test_stale_values_are_not_used PASSED            [ 53%]
tests/test_features.py::test_blood_pressure_from_the_morning_cuff_is_still_used PASSED [ 54%]
tests/test_features.py::test_impossible_values PASSED                    [ 56%]
tests/test_gateway.py::test_stable_readings_are_batched_to_save_battery PASSED [ 58%]
tests/test_gateway.py::test_no_signal_readings_are_kept_and_sent_later PASSED [ 59%]
tests/test_gateway.py::test_phone_alarms_with_no_signal PASSED           [ 61%]
tests/test_gateway.py::test_phone_alarms_once_per_episode PASSED         [ 62%]
tests/test_gateway.py::test_location_only_on_urgent_readings PASSED      [ 64%]
tests/test_gateway.py::test_red_reading_is_sent_immediately PASSED       [ 66%]
tests/test_gateway.py::test_duplicate_and_impossible_values PASSED       [ 67%]
tests/test_gateway.py::test_frozen_sensor_is_reported_once PASSED        [ 69%]
tests/test_model.py::test_answers_with_a_known_label PASSED              [ 70%]
tests/test_model.py::test_handles_a_missing_reading PASSED               [ 72%]
tests/test_news2.py::test_heart_rate_bands PASSED                        [ 74%]
tests/test_news2.py::test_spo2_bands PASSED                              [ 75%]
tests/test_news2.py::test_systolic_bp_bands PASSED                       [ 77%]
tests/test_news2.py::test_temperature_bands PASSED                       [ 79%]
tests/test_news2.py::test_glucose_hypoglycaemia_levels PASSED            [ 80%]
tests/test_news2.py::test_healthy_reading_is_normal PASSED               [ 82%]
tests/test_news2.py::test_one_red_parameter_is_warning PASSED            [ 83%]
tests/test_news2.py::test_total_of_seven_is_critical PASSED              [ 85%]
tests/test_news2.py::test_missing_vitals_never_raise_an_alert PASSED     [ 87%]
tests/test_risk.py::test_risk_groups PASSED                              [ 88%]
tests/test_risk.py::test_unknown_condition_is_refused PASSED             [ 90%]
tests/test_wearable.py::test_smartwatch_sends_heart_rate_and_some_spo2_only PASSED [ 91%]
tests/test_wearable.py::test_fitness_band_measures_spo2_less_often PASSED [ 93%]
tests/test_wearable.py::test_hospital_monitor_sends_every_vital_sign PASSED [ 95%]
tests/test_wearable.py::test_watch_rechecks_spo2_every_minute_when_it_looks_low PASSED [ 96%]
tests/test_wearable.py::test_smartwatch_is_off_charging_each_morning PASSED [ 98%]
tests/test_wearable.py::test_daily_routine_home_and_work PASSED          [100%]

=============================== warnings summary ===============================
../usr/local/lib/python3.12/site-packages/fastapi/testclient.py:1
  /usr/local/lib/python3.12/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================== 62 passed, 1 warning in 8.75s =========================
```
