# Automatic test run (09 Nov 2026 21:18)

Command: `pytest -v` from the project folder.

```text
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- C:\Users\ihrab\venvs\smart-vitals\Scripts\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\ihrab\OneDrive\Documents\CMS22301\smart-vitals-ipms
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.16.0, platformdirs-4.14.5
collecting ... collected 52 items

tests/test_api.py::test_T1_readings_from_ten_patients_are_all_stored PASSED [  1%]
tests/test_api.py::test_T3_critical_reading_alerts_the_assigned_clinician PASSED [  3%]
tests/test_api.py::test_T4_clinician_cannot_see_another_clinicians_patient PASSED [  5%]
tests/test_api.py::test_T4_no_token_no_access PASSED                     [  7%]
tests/test_api.py::test_T5_history_is_in_measured_time_order PASSED      [  9%]
tests/test_api.py::test_T7_sensor_dropout_no_crash_no_false_alert PASSED [ 11%]
tests/test_api.py::test_T8_late_reading_stored_in_order_without_a_second_alert PASSED [ 13%]
tests/test_api.py::test_T9_impossible_value_is_a_sensor_error_not_an_alert PASSED [ 15%]
tests/test_api.py::test_T10_same_message_twice_gives_one_alert PASSED    [ 17%]
tests/test_api.py::test_T11_threshold_changes_alerts_for_one_patient_only PASSED [ 19%]
tests/test_api.py::test_copd_target_spo2_is_respected PASSED             [ 21%]
tests/test_api.py::test_one_alert_per_episode_then_a_new_episode PASSED  [ 23%]
tests/test_api.py::test_acknowledge_and_escalation PASSED                [ 25%]
tests/test_api.py::test_location_only_kept_with_critical_alerts PASSED   [ 26%]
tests/test_api.py::test_phone_alarm_reaches_the_clinician PASSED         [ 28%]
tests/test_api.py::test_every_access_is_audited PASSED                   [ 30%]
tests/test_api.py::test_watch_alert_needs_two_worrying_readings_in_a_row PASSED [ 32%]
tests/test_api.py::test_one_worrying_watch_reading_then_normal_does_not_alert PASSED [ 34%]
tests/test_api.py::test_watch_patient_is_never_called_critical_without_bp_and_temperature PASSED [ 36%]
tests/test_api.py::test_each_patient_has_a_device PASSED                 [ 38%]
tests/test_features.py::test_columns_match_training PASSED               [ 40%]
tests/test_features.py::test_change_is_against_one_hour_ago_and_average_over_three_hours PASSED [ 42%]
tests/test_features.py::test_stale_values_are_not_used PASSED            [ 44%]
tests/test_features.py::test_blood_pressure_from_the_morning_cuff_is_still_used PASSED [ 46%]
tests/test_features.py::test_impossible_values PASSED                    [ 48%]
tests/test_gateway.py::test_stable_readings_are_batched_to_save_battery PASSED [ 50%]
tests/test_gateway.py::test_no_signal_readings_are_kept_and_sent_later PASSED [ 51%]
tests/test_gateway.py::test_phone_alarms_with_no_signal PASSED           [ 53%]
tests/test_gateway.py::test_phone_alarms_once_per_episode PASSED         [ 55%]
tests/test_gateway.py::test_location_only_on_urgent_readings PASSED      [ 57%]
tests/test_gateway.py::test_red_reading_is_sent_immediately PASSED       [ 59%]
tests/test_gateway.py::test_duplicate_and_impossible_values PASSED       [ 61%]
tests/test_gateway.py::test_frozen_sensor_is_reported_once PASSED        [ 63%]
tests/test_model.py::test_answers_with_a_known_label PASSED              [ 65%]
tests/test_model.py::test_handles_a_missing_reading PASSED               [ 67%]
tests/test_news2.py::test_heart_rate_bands PASSED                        [ 69%]
tests/test_news2.py::test_spo2_bands PASSED                              [ 71%]
tests/test_news2.py::test_systolic_bp_bands PASSED                       [ 73%]
tests/test_news2.py::test_temperature_bands PASSED                       [ 75%]
tests/test_news2.py::test_glucose_hypoglycaemia_levels PASSED            [ 76%]
tests/test_news2.py::test_healthy_reading_is_normal PASSED               [ 78%]
tests/test_news2.py::test_one_red_parameter_is_warning PASSED            [ 80%]
tests/test_news2.py::test_total_of_seven_is_critical PASSED              [ 82%]
tests/test_news2.py::test_missing_vitals_never_raise_an_alert PASSED     [ 84%]
tests/test_risk.py::test_risk_groups PASSED                              [ 86%]
tests/test_risk.py::test_unknown_condition_is_refused PASSED             [ 88%]
tests/test_wearable.py::test_smartwatch_sends_heart_rate_and_some_spo2_only PASSED [ 90%]
tests/test_wearable.py::test_fitness_band_measures_spo2_less_often PASSED [ 92%]
tests/test_wearable.py::test_hospital_monitor_sends_every_vital_sign PASSED [ 94%]
tests/test_wearable.py::test_watch_rechecks_spo2_every_minute_when_it_looks_low PASSED [ 96%]
tests/test_wearable.py::test_smartwatch_is_off_charging_each_morning PASSED [ 98%]
tests/test_wearable.py::test_daily_routine_home_and_work PASSED          [100%]

============================= 52 passed in 8.97s ==============================
```n