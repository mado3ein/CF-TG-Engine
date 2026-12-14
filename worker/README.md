# ☁️ CF-TG ENGINE — CLOUDFLARE WORKER

### Deployment & Configuration Guide

The Cloudflare Worker is a required component of CF-TG Engine.

Each user must deploy their own Worker, generate unique credentials and configure the Engine to connect to that deployment.

This guide covers the complete setup process.

---

## ◈ 01 — Create Your Cloudflare Worker

1. Open the [Cloudflare Dashboard](https://dash.cloudflare.com/).
2. Navigate to **Workers & Pages**.
3. Select **Create Application**.
4. Create a new **Worker**.
5. Choose a name for your Worker.
6. Open **Edit Code**.

### Get the Worker Source Code

Open the following file in the CF-TG Engine repository:

`worker/telegram_webproxy.upstream.js`

1. Open the file on GitHub.
2. Copy its entire contents.
3. Return to the Cloudflare Worker code editor.
4. Replace the existing editor content with the copied source code.
5. Save and Deploy.

**Important:** Copy the complete source code, not the contents of this README file.

---

## ◈ 02 — Generate BOOT

BOOT is a private credential used by the Worker and Engine.

It must be generated randomly.

Open **PowerShell** on Windows and execute:

```powershell
$bytes = New-Object byte[] 24
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
$rng.GetBytes($bytes)
$rng.Dispose()
$BOOT = -join ($bytes | ForEach-Object { $_.ToString('x2') })
$BOOT
```

This generates a 48-character hexadecimal value.

Copy the generated value and keep it available for the next steps.

---

## ◈ 03 — Generate SECRET

SECRET is another private credential shared between your Worker and Engine.

Execute the following command in PowerShell:

```powershell
$bytes = New-Object byte[] 16
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
$rng.GetBytes($bytes)
$rng.Dispose()
$SECRET = -join ($bytes | ForEach-Object { $_.ToString('x2') })
$SECRET
```

This generates a 32-character hexadecimal value.

Copy the generated value and keep it private.

---

## ◈ 04 — Configure Cloudflare Variables & Secrets

Open your deployed Worker in Cloudflare Dashboard.

Navigate to:

**Workers & Pages → Your Worker → Settings → Variables and Secrets**

Add the following entries:

| Name | Type | Value |
|---|---|---|
| `BOOT` | Variable | Your generated BOOT |
| `SECRET` | Secret | Your generated SECRET |

Make sure:

- The variable name is exactly `BOOT`.
- The secret name is exactly `SECRET`.
- Both values match the credentials generated in the previous steps.
- Do not add quotation marks around the values.

Save your changes and deploy the Worker if Cloudflare requests it.

---

## ◈ 05 — Get Your Worker URL

After successful deployment:

1. Open your Worker overview page.
2. Find the assigned Worker domain.
3. Copy the public Worker URL.

For example, a Worker URL has this general format:

`https://your-worker.your-account.workers.dev`

You will need this address when configuring CF-TG Engine.

**Important:** In the Engine configuration, enter only the hostname.

Do not include:

- `https://`
- `http://`
- URL paths
- A trailing slash

---

## ◈ 06 — Configure CF-TG Engine

Open the CF-TG Engine project folder.

Locate:

`config.example.json`

Create a copy and rename it to:

`config.json`

Open `config.json` using a text editor.

Find the following settings and replace their values:

| Configuration Key | Value |
|---|---|
| `worker_host` | Your Worker hostname |
| `worker_port` | `443` |
| `worker_boot` | Your generated BOOT |
| `worker_secret` | Your generated SECRET |

### Configuration Example

```json
{
  "worker_host": "your-worker.your-account.workers.dev",
  "worker_port": 443,
  "worker_boot": "YOUR_GENERATED_BOOT",
  "worker_secret": "YOUR_GENERATED_SECRET"
}
```

The example above only demonstrates the required fields. Keep the other settings from your original `config.example.json`.

**Important:**

- `worker_host` must contain only the hostname, without `https://`.
- `worker_boot` must match the Cloudflare `BOOT` value.
- `worker_secret` must match the Cloudflare `SECRET` value.
- All credentials must belong to the same Worker deployment.

---

## ◈ 07 — Verify Your Worker

After configuring the Worker, open this address in your browser:

`https://YOUR-WORKER-HOST/health`

Replace `YOUR-WORKER-HOST` with your actual Worker hostname.

A successful response should look like this:

```json
{"ok":true}
```

If the response is unsuccessful:

- Check that `BOOT` is configured.
- Check that `SECRET` is configured.
- Verify that both values are correct.
- Check the Worker deployment status.
- Review Cloudflare runtime logs.

---

## ◈ 08 — Launch CF-TG Engine

After completing the Worker and Engine configuration:

1. Open the extracted CF-TG Engine folder.
2. Make sure `config.json` is saved.
3. Locate `run-admin.cmd`.
4. Right-click the file.
5. Select **Run as administrator**.
6. Approve the Windows UAC prompt.

The Engine will start using your personal Cloudflare Worker configuration.

---

## ◈ Security Guidelines

Protect your Worker credentials.

- Never publish your SECRET value.
- Never share your private BOOT value.
- Never upload your personal `config.json` to GitHub.
- Generate unique credentials for your own deployment.
- Do not reuse credentials exposed publicly.
- Rotate credentials immediately if they become exposed.

---

## ◈ Troubleshooting

| Problem | What to Check |
|---|---|
| Worker returns HTTP 500 | Verify BOOT and SECRET configuration |
| Engine cannot connect | Check worker_host and worker_port |
| Authentication fails | Ensure BOOT and SECRET match |
| Invalid configuration | Check hostname format and credential values |
| Worker deployment fails | Review Cloudflare deployment logs |
| Health check fails | Verify Worker deployment and environment settings |

---

## ◈ Project Links

**GitHub Repository:**  
https://github.com/mado3ein/CF-TG-Engine

**Developer:** [@iMoh4mm4D](https://github.com/mado3ein)

**Telegram Channel:** [@DevMado3ein](https://t.me/DevMado3ein)

---

<p align="center">
  <strong>CF-TG ENGINE</strong><br/>
  <i>Engineered for Connectivity.</i>
</p>
