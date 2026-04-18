CAN BLF DBC Checker

Branding
- Official brand logo is included in the `branding` folder
- The app icon and HTML report use the same logo for consistent team identity

Windows tool for testers to:
- Load one BLF log
- Attach DBC files for each bus
- Auto-map log channels to DBC buses
- Check message/signal PASS or FAIL against DBC
- Check cycle time and alive counter
- Export CSV files plus a professional HTML report

Quick start
1. Open `can-dbc-checker.exe`
2. Select the BLF log file
3. Select an export folder
4. Add DBC files for the buses you want to check
5. Click `Analyze Log`
6. Review results on screen
7. Click `Export Report Pack`

Main outputs
- `report.html` for presentation/reporting
- `message_pass.csv`
- `message_fail.csv`
- `signal_pass.csv`
- `signal_fail.csv`
- `issues.csv`
- `by_bus\...` files for each network

Notes
- No Python installation is required
- If Windows SmartScreen appears, choose `More info` then `Run anyway`
- Best use case: CAN BLF logs from vehicle test and matching DBC files
