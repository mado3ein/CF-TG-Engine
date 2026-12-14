# ☁️ CF-TG ENGINE — CLOUDFLARE WORKER

### Deployment & Configuration Guide

The Cloudflare Worker is a required component of CF-TG Engine.

Each user must deploy their own Worker, generate unique credentials and configure the Engine to connect to their deployment.

This guide covers the complete setup process, from Worker creation to Engine configuration.

---

## ◈ 01 — Create Your Cloudflare Worker

1. Open the [Cloudflare Dashboard](https://dash.cloudflare.com/).
2. Navigate to **Workers & Pages**.
3. Select **Create Application**.
4. Create a new **Worker**.
5. Choose a name for your Worker.
6. Open **Edit Code**.

### Get the Worker Source Code

Open this file in the CF-TG Engine repository:

`worker/telegram_webproxy.upstream.js`

1. Open the file on GitHub.
2. Copy its entire contents.
3. Return to the Cloudflare Worker code editor.
4. Replace the existing editor content with the copied source code.
5. Select **Save and Deploy**.

**Important:** Copy the complete JavaScript source code, not this README file.

---

## ◈ 02 — Generate BOOT & SECRET

You can generate both credentials using a single PowerShell command.

### Open PowerShell

1. Press `Win + X`.
2. Select **Terminal** or **Windows PowerShell**.
3. Copy and execute the following command:

```powershell
$r=[Security.Cryptography.RandomNumberGenerator]::Create();$b=New-Object byte[] 24;$r.GetBytes($b);$BOOT=([BitConverter]::ToString($b)).Replace('-','').ToLower();$s=New-Object byte[] 16;$r.GetBytes($s);$SECRET=([BitConverter]::ToString($s)).Replace('-','').ToLower();$r.Dispose();Write-Host "BOOT=$BOOT";Write-Host "SECRET=$SECRET"
```

The command automatically generates two random credentials:

| Credential | Format |
|---|---|
| `BOOT` | 48-character hexadecimal value |
| `SECRET` | 32-character hexadecimal value |

PowerShell will display both values:

```text
BOOT=YOUR_GENERATED_BOOT
SECRET=YOUR_GENERATED_SECRET
```

Copy both generated values and keep them available for the next steps.

**Important:** Generate your own credentials. Never use someone else's BOOT or SECRET.

---

## ◈ 03 — Configure Cloudflare Variables & Secrets

Open your deployed Worker in the Cloudflare Dashboard.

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
- Both values match the credentials generated in the previous step.
- Do not add quotation marks around the values.
- Keep `SECRET` private.

Save your changes and deploy the Worker if Cloudflare requests it.

---

## ◈ 04 — Get Your Worker URL

After successful deployment:

1. Open your Worker overview page.
2. Find the assigned Worker domain.
3. Copy its public URL.

A Worker URL generally looks like this:

`https://your-worker.your-account.workers.dev`

You will need this address when configuring CF-TG Engine.

**Important:** The Engine configuration uses the Worker hostname, not the complete URL.

For example:

- Correct: `your-worker.your-account.workers.dev`
- Incorrect: `https://your-worker.your-account.workers.dev`

Do not include `https://`, URL paths or a trailing slash in `worker_host`.

---

## ◈ 05 — Configure CF-TG Engine

Open the extracted CF-TG Engine project folder.

Locate:

`config.example.json`

Create a copy and rename the copy to:

`config.json`

Open `config.json` using a text editor.

Find the following configuration settings:

| Configuration Key | Value |
|---|---|
| `worker_host` | Your Cloudflare Worker hostname |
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

The example only demonstrates the Worker-related settings.

**Keep all other settings from your original `config.example.json`.**

### Configuration Checklist

- Replace `worker_host` with your own Worker hostname.
- Set `worker_port` to `443`.
- Replace `worker_boot` with your generated BOOT.
- Replace `worker_secret` with your generated SECRET.
- Make sure the credentials match the values configured in Cloudflare.
- Save the file as `config.json`.

All credentials must belong to the same Worker deployment.

---

## ◈ 06 — Deploy and Verify

After configuring your Worker:

1. Return to Cloudflare Dashboard.
2. Open your Worker.
3. Check its deployment status.
4. Review the Worker logs if deployment or requests fail.

If your Worker source provides a health endpoint, you can test it using:

`https://YOUR-WORKER-HOST/health`

Replace `YOUR-WORKER-HOST` with your actual Worker hostname.

---

## ◈ 07 — Launch CF-TG Engine

After completing the Worker and Engine configuration:

1. Open the extracted CF-TG Engine folder.
2. Make sure `config.json` is saved.
3. Locate `run-admin.cmd`.
4. Right-click the file.
5. Select **Run as administrator**.
6. Approve the Windows UAC prompt.

The Engine will start using your personal Cloudflare Worker configuration.

**Important:** Always launch the Engine through `run-admin.cmd` with Administrator privileges.

---

## ◈ 08 — Troubleshooting

| Problem | What to Check |
|---|---|
| Worker deployment fails | Review Cloudflare deployment errors |
| Engine cannot connect | Check `worker_host` and `worker_port` |
| Authentication fails | Verify BOOT and SECRET values |
| Invalid configuration | Check JSON syntax and configuration keys |
| Worker returns an error | Review Cloudflare Worker logs |
| Connection is unavailable | Verify Worker deployment and credentials |

---

## ◈ Security Guidelines

Protect your deployment credentials.

- Never publish your `SECRET` value.
- Never share your private BOOT value.
- Never upload your personal `config.json` to GitHub.
- Generate unique credentials for your own deployment.
- Keep your Cloudflare account secure.
- Rotate credentials immediately if they become exposed.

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
