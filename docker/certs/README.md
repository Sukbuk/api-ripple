# Corporate TLS roots for Docker builds

If `pip install` fails inside the image with `CERTIFICATE_VERIFY_FAILED`, your network likely uses SSL inspection. The Linux build container does not trust your Windows root CAs by default.

## Quick fix (Windows)

From the repo root:

```powershell
.\docker\export-corporate-ca.ps1
docker compose --env-file .env -f docker/docker-compose.yml build
```

Or drop PEM/CRT files here manually (any `*.crt`, `*.pem`, or DER `*.cer`), then rebuild.

These files are gitignored; do not commit org roots.

### Autodesk SSL inspection (47356)

`export-corporate-ca.ps1` exports the **Forward Trust** CA. OpenSSL 3 in Linux also needs **`AutoDesk WW HQ-47356Root CA`** for full chain validation on outbound HTTPS (sync inside the container). If IT provides that root, save it as `docker/certs/adsk-47356-root.crt` and rebuild.

Image **build** uses `pip --trusted-host` for PyPI when offline wheels are unavailable; runtime APS traffic still uses the installed CA bundle.

**Docker cannot reach `files.pythonhosted.org`?** Some corporate networks allow `pypi.org` from containers but reset connections to `files.pythonhosted.org`. Use `.\docker\prepare-wheelhouse.ps1` from a network that can reach PyPI (or ask IT to allow that host for Docker Desktop), then rebuild. The script writes `docker/wheelhouse/.offline-ready` when the Linux wheel set is complete.
