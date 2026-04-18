# CAN BLF DBC Checker

Tool nay doc log CAN tu file `.blf`, tu nhan dien channel theo bo `DBC`, va danh gia log so voi database cho 8 bus:

- `Infor`
- `Body`
- `Chasis`
- `PT`
- `Diag`
- `BA`
- `S_CAN`
- `L_CAN`

## Chuc nang chinh

- Load 1 file `BLF`
- Gan `DBC` cho tung bus
- Tu dong map `channel` trong log sang bus theo muc do khop frame ID voi DBC
- Decode message/signal theo DBC
- Check `unknown frame`, `decode error`, `signal range`
- Check `cycle time` theo `message.cycle_time` trong DBC
- Check `alive counter` theo signal co ten dang `alive/counter/cnt`
- Export report CSV:
  - `report.html`
  - `summary.csv`
  - `channel_mapping.csv`
  - `message_report.csv`
  - `message_pass.csv`
  - `message_fail.csv`
  - `signal_report.csv`
  - `signal_pass.csv`
  - `signal_fail.csv`
  - `issues.csv`
  - `by_bus\*_messages.csv`
  - `by_bus\*_signals.csv`
  - `by_bus\*_issues.csv`

## Cai dependency

```powershell
python -m pip install -r requirements.txt
python -m pip install pyinstaller
```

## Chay ban GUI bang Python

```powershell
python .\src\can_dbc_checker_gui.py
```

## Chay ban CLI

```powershell
python .\src\can_dbc_checker.py --blf .\sample.blf --dbc Infor .\infor.dbc --dbc PT .\pt.dbc --report-dir .\report
```

## Build file EXE cho Windows

```powershell
.\build_exe.bat
```

Hoac:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_exe.ps1
```

Dong goi ban gui team:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\package_release.ps1
```

Sau khi build xong, file nam tai:

```text
.\dist\can-dbc-checker.exe
```

Goi phat hanh cho team se nam tai:

```text
.\release\can-dbc-checker-windows-<version>\
.\release\can-dbc-checker-windows-<version>.zip
```

Mo file `.exe`, chon:

1. File `BLF`
2. Thu muc export
3. DBC cho tung bus
4. `Analyze Log`
5. Loc theo `Bus / Search / PASS / FAIL`
6. `Export Report Pack`

`one-file exe` nay co the copy sang may Windows khac va chay ma khong can cai Python rieng.
