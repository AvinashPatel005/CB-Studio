@echo off
rem Starts the official Cosmic Byte Firefly app with the firmware check fixed.
rem Close GK16 Studio first - only one app can talk to the keyboard at a time.
powershell -NoProfile -Command "Start-Process pyw -ArgumentList '\"%~dp0tools\firefly_fixed.py\"' -Verb RunAs"
