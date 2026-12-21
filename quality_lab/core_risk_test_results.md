# Risk integration test evidence
Source commit: 90da70bc84fd30a05d8a4d4da7160834395cbdf2.
Command: python -m unittest -v test_core_risk test_core_intake
Result: 11 passed, 0 failed, 0.001 seconds.
Four local intake/risk source and test blob hashes matched GitHub. Initial run failed because qeu_monitoring and its test module were absent locally. Restored parse_stamp, patterns and historical_alerts from fetched GitHub source (render omitted); reran successfully. Full qeu_monitoring module hash and original regression suite not verified in this run. Synthetic only; no production changes. Next: full regression suite and dashboard integration.
