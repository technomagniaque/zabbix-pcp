#!/usr/bin/env python3
"""../../tools/live_errors.py for this SNMP template.

    ../tools/disposable-zabbix.sh run python3 -u -B tools/run_errors.py .

SPDX-License-Identifier: MIT
"""
import snmp_copy

import live_errors

snmp_copy.install()
raise SystemExit(live_errors.main())
