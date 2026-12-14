# ⚡ CF-TG ENGINE

### Engineered for Connectivity. Designed for Control.

<p align="center">
  <strong>MTProto Connectivity Engine</strong><br/>
  A modular connectivity engine powered by Cloudflare infrastructure.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-0.1.0-00AEEF?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Platform-Windows-0078D6?style=for-the-badge&logo=windows" />
  <img src="https://img.shields.io/badge/Protocol-MTProto-26A5E4?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Infrastructure-Cloudflare-F38020?style=for-the-badge&logo=cloudflare" />
</p>

---

## ◈ About

**CF-TG Engine** is an independent MTProto connectivity engine designed to integrate Telegram communication with Cloudflare infrastructure.

Built with a modular architecture, flexible runtime controls and real-time monitoring capabilities, it brings traffic management, connection diagnostics and operational visibility together in one environment.

The engine is designed to work with your own Cloudflare Worker deployment and configuration.

## ◈ Features

### Network & Connectivity
- MTProto integration
- Cloudflare Worker connectivity
- WebSocket Secure (WSS) transport
- Telegram proxy integration

### Traffic Management
- Lane Pool management
- Wrong Sequence Decoy mechanism
- Hit / Miss statistics
- Connection and traffic monitoring

### Runtime Control
- Live execution mode
- Background execution mode
- Start / Stop controls
- Runtime status monitoring

### Monitoring & Diagnostics
- Real-time Upload / Download statistics
- Active connection tracking
- Retry and error monitoring
- Built-in Self Check
- Live runtime logs
- Worker diagnostics

## ◈ Engine Dashboard

Designed to provide visibility and control over the engine's operation.

| Monitor | Description |
|---|---|
| Traffic Monitor | Upload and Download statistics |
| Connection Monitor | Active connection status |
| Lane Pool | Hit / Miss and pool status |
| Decoy Monitor | Decoy request statistics |
| Runtime Logs | Recent execution logs |
| Self Check | Component diagnostics |

## ◈ Download

Get the latest source code directly from GitHub.

1. Open the [CF-TG Engine Repository](https://github.com/mado3ein/CF-TG-Engine).
2. Click the green **Code** button.
3. Select **Download ZIP**.
4. Extract the downloaded archive.
5. Open the extracted project folder.

No Git installation or repository cloning is required.

## ◈ Requirements

Before running the engine, make sure you have:

- Windows
- Python installed
- Required Python packages
- A deployed Cloudflare Worker
- Your own Worker URL, BOOT and SECRET credentials
- A Telegram client

## ◈ Installation

### 1. Install Dependencies

Open CMD or PowerShell inside the extracted project directory and run:

```bash
pip install -r requirements.txt
```

### 2. Prepare Configuration

Locate the following file:

```text
config.example.json
```

Create a copy of it and rename the copy to:

```text
config.json
```

You must edit your own `config.json` file before launching the engine.

### 3. Configure Your Cloudflare Worker

Open `config.json` using a text editor.

Enter your own Cloudflare Worker information in the corresponding configuration fields.

| Setting | What to Enter |
|---|---|
| `WORKER` | Your deployed Cloudflare Worker URL |
| `BOOT` | Your generated BOOT value |
| `SECRET` | Your generated SECRET value |

**Important:**

- Replace the Worker URL with the URL of your own deployed Cloudflare Worker.
- Replace the BOOT value with the BOOT generated for your Worker.
- Replace the SECRET value with the SECRET configured in Cloudflare.
- Make sure all three values belong to the same Worker deployment.

The configuration key names must match the fields defined in `config.example.json`. If your sample configuration uses a different name for the Worker URL, use that exact key.

### 4. Save Your Configuration

Save `config.json` after entering all required values.

Keep this file private. Do not upload it to GitHub or share your SECRET credentials.

## ◈ Cloudflare Worker Setup

CF-TG Engine requires a deployed Cloudflare Worker configured with matching credentials.

The dedicated Worker guide explains:

- Creating a Cloudflare Worker
- Generating BOOT
- Generating SECRET
- Adding Variables and Secrets
- Deploying your Worker
- Getting your Worker URL
- Connecting the Worker to CF-TG Engine
- Troubleshooting common issues

Read the complete guide:

**[Cloudflare Worker Setup Guide](worker/README.md)**

## ◈ Launch

CF-TG Engine must be launched with **Administrator privileges**.

1. Open the extracted project folder.
2. Locate `run-admin.cmd`.
3. Right-click the file.
4. Select **Run as administrator**.
5. Approve the Windows UAC prompt.

The launcher will start CF-TG Engine with the required privileges.

**Important:** Make sure `config.json` is configured before launching the engine.

## ◈ Security

Protect your deployment credentials.

- Never publish your personal `config.json`.
- Never expose your SECRET value.
- Keep your Worker credentials private.
- Do not reuse exposed credentials.
- Rotate credentials immediately if they become public.
- Do not commit private configuration files to GitHub.

## ◈ Project Information

| Detail | Value |
|---|---|
| Project | CF-TG Engine |
| Version | 0.1.0 |
| Platform | Windows |
| Protocol | MTProto |
| Transport | WSS |
| Infrastructure | Cloudflare |

## ◈ Developer

**Developer:** [@iMoh4mm4D](https://github.com/mado3ein)

**GitHub Repository:** [CF-TG Engine](https://github.com/mado3ein/CF-TG-Engine)

**Telegram Channel:** [@DevMado3ein](https://t.me/DevMado3ein)

---

<p align="center">
  <strong>CF-TG ENGINE</strong><br/>
  <i>Beyond Connectivity.</i>
</p>
