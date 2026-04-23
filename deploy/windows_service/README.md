# Windows service deployment

This folder contains helper scripts for running the project as a Windows service through NSSM.

## Files

- `install_service.bat`: install or update the `VisualDashboard` service.
- `start_service.bat`: start the service.
- `stop_service.bat`: stop the service.
- `status_service.bat`: show service status.
- `uninstall_service.bat`: remove the service.

## Server steps

1. Copy the project to the server.
2. Install Python and project dependencies.
3. Test manually first:

   ```powershell
   cd D:\visual_dashboard
   python main.py
   ```

4. Download NSSM and put `nssm.exe` in one of these locations:

   ```text
   <project>\tools\nssm\nssm.exe
   <project>\deploy\windows_service\nssm.exe
   ```

5. Right-click `install_service.bat` and choose "Run as administrator".
6. Use `start_service.bat`, `stop_service.bat`, and `status_service.bat` to manage the service.

Logs are written to:

```text
<project>\logs\server.log
<project>\logs\error.log
```

## Note

`main.py` currently listens on `127.0.0.1:8000`. That is fine for same-machine access or a reverse proxy on the same server. If other machines need to access it directly, update the server binding to `0.0.0.0`.
