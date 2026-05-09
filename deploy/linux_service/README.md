# Linux service deployment

This folder contains helper scripts for running the project as a Linux service through `systemd`.

## Files

- `install.sh`: install or update the `visual-dashboard` service.
- `start.sh`: start the service.
- `stop.sh`: stop the service.
- `status.sh`: show service status.
- `uninstall.sh`: stop and remove the service.
- `visual-dashboard.service`: systemd service template.
- `visual-dashboard.env.example`: example environment configuration.

## Server steps

1. Copy the project to the server.
2. Install Python 3 and project dependencies.
3. Test manually first:

   ```bash
   cd /opt/visual_dashboard
   python3 main.py
   ```

4. Copy the example environment file and adjust it as needed:

   ```bash
   cp deploy/linux_service/visual-dashboard.env.example .env
   ```

5. Run the install script:

   ```bash
   cd deploy/linux_service
   sudo bash install.sh
   ```

6. Use `start.sh`, `stop.sh`, and `status.sh` to manage the service.

## Default behavior

- Service name: `visual-dashboard`
- Default bind address: `127.0.0.1`
- Default port: `8000`
- Working directory: project root
- Environment file: `<project>/.env`

If you want external access, set:

```bash
APP_HOST=0.0.0.0
```

Then restart the service.

## Logs

By default, service logs go to `journalctl`:

```bash
journalctl -u visual-dashboard -f
```

## Notes

- These scripts expect the project root to be two levels above this folder.
- The install script writes the service file to `/etc/systemd/system/visual-dashboard.service`, so it should be run with `sudo`.
