# MIB sources

Reference copies of the Cisco Small Business (CISCOSB) MIB modules used to write and check
the "Cisco SG300 by SNMP" template. They are not needed to use the template (Zabbix polls
numeric OIDs); `tools/validate_template.py` resolves the CISCOSB OIDs of the template
against these files.

Source: LibreNMS, <https://github.com/librenms/librenms/tree/master/mibs/cisco>
(files copied unchanged; copyright Cisco Systems, Inc.).

| File | Used for |
| --- | --- |
| `CISCOSB-MIB.mib` | root `switch001` (1.3.6.1.4.1.9.6.1.101) and `rndMng` |
| `CISCOSB-rndMng.mib` | CPU utilization (`rlCpuUtilEnable`, `rlCpuUtilDuringLast*`) |
| `CISCOSB-HWENVIROMENT.mib` | fan and power supply states (`rlEnvMonFanStatusTable`, `rlEnvMonSupplyStatusTable`) |
| `CISCOSB-POE-MIB.mib` | per-port PoE voltage, current and power (`rlPethPsePortTable`) |
| `CISCOSB-DEVICEPARAMS-MIB.mib`, `CISCOSB-PHY-MIB.mib`, `CISCOSB-Physicaldescription-MIB.mib`, `CISCOSB-SENSORENTMIB.mib` | reviewed, not used (see the README of the template) |
