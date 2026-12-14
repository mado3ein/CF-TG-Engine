# ☁️ CF-TG ENGINE — WORKER
### Deployment & Configuration Guide

The Cloudflare Worker is a required component of CF-TG Engine, providing the Worker-side infrastructure for the engine.

This guide covers Worker creation, credential generation, configuration and deployment.

---

## ◈ 01 — Create a Worker

1. Open [Cloudflare Dashboard](https://dash.cloudflare.com/).
2. Navigate to **Workers & Pages**.
3. Select **Create Application**.
4. Create a new Worker.
5. Choose a name for your Worker.
6. Open **Edit Code**.
7. Replace the editor content with the provided Worker source code.
8. Save and Deploy.

---

## ◈ 02 — Generate BOOT

BOOT is a randomly generated 48-character hexadecimal value.

Open PowerShell and execute:

```powershell
$bytes = New-Object byte[] 24
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
$rng.GetBytes($bytes)
$rng.Dispose()
$BOOT = -join ($bytes | ForEach-Object { $_.ToString('x2') })
$BOOT
```

Copy the generated value and keep it available for configuration.

---

## ◈ 03 — Generate SECRET

SECRET is a randomly generated 32-character hexadecimal value.

Execute in PowerShell:

```powershell
$bytes = New-Object byte[] 16
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
$rng.GetBytes($bytes)
$rng.Dispose()
$SECRET = -join ($bytes | ForEach-Object { $_.ToString('x2') })
$SECRET
```

Keep the generated value private.

---

## ◈ 04 — Configure Variables & Secrets

Navigate to:

**Workers & Pages → Your Worker → Settings → Variables and Secrets**

Create the following entries:

| Name | Type | Length |
|:--|:--|:--|
| `BOOT` | Variable | 48 characters |
| `SECRET` | Secret | 32 characters |

Paste the generated values into their corresponding fields.

Make sure the Engine and Worker use matching configuration values.

---

## ◈ 05 — Deploy

After completing the configuration:

1. Save your variables and secrets.
2. Deploy the Worker.
3. Verify that deployment completes successfully.
4. Copy your deployed Worker URL.
5. Enter the required connection details in CF-TG Engine.

---

## ◈ 06 — Troubleshooting

If the Worker does not operate as expected:

- Verify the BOOT value.
- Verify that SECRET matches the Engine configuration.
- Check the deployment status.
- Review Cloudflare runtime logs.
- Run the Engine Self-Check.

---

## ◈ Security Guidelines

- Never publish SECRET values.
- Never commit private credentials to GitHub.
- Generate unique credentials for your deployment.
- Rotate credentials immediately if exposed.
- Keep local configuration files private.

---

<p align="center">

**CF-TG ENGINE**

*Engineered for Connectivity.*

Developer: [@iMoh4mm4D](https://github.com/mado3ein)

Telegram: [@DevMado3ein](https://t.me/DevMado3ein)

</p>
