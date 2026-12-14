# ⚡ CF-TG ENGINE
### Engineered for Connectivity. Designed for Control.

<p align="center">
  <strong>MTProto Connectivity Engine</strong>
  <br/>
  A modular connectivity engine powered by Cloudflare infrastructure.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-0.1.0-00AEEF?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Platform-Windows-0078D6?style=for-the-badge&logo=windows" />
  <img src="https://img.shields.io/badge/Protocol-MTProto-26A5E4?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Infrastructure-Cloudflare-F38020?style=for-the-badge&logo=cloudflare" />
</p>

---

## 🚀 About

**CF-TG Engine** is an independent MTProto connectivity engine designed to integrate Telegram communication with Cloudflare infrastructure.

Built with a modular architecture, flexible runtime controls and real-time monitoring capabilities.

The project brings traffic management, connection diagnostics and operational visibility together in one environment.

## ✨ Features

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

## 🖥️ Engine Dashboard

Designed to provide visibility and control over the engine's operation.

| Monitor | Description |
|---|---|
| Traffic Monitor | Upload and Download statistics |
| Connection Monitor | Active connection status |
| Lane Pool | Hit / Miss and pool status |
| Decoy Monitor | Decoy request statistics |
| Runtime Logs | Recent execution logs |
| Self Check | Component diagnostics |

## 📥 Download

Get the latest source code directly from GitHub.

1. Open the [CF-TG Engine Repository](https://github.com/mado3ein/CF-TG-Engine).
2. Click the green **Code** button.
3. Select **Download ZIP**.
4. Extract the downloaded archive.
5. Open the extracted project folder.

No Git installation or repository cloning is required.

## ⚙️ Installation

### Requirements

- Windows
- Python runtime
- Required Python packages
- Deployed Cloudflare Worker
- Telegram client

### Install Dependencies

Open a terminal inside the extracted project directory:

```bash
pip install -r requirements.txt
```

### Configuration

1. Prepare your configuration using `config.example.json`.
2. Enter the required connection settings.
3. Configure your Cloudflare Worker.
4. Make sure the Engine and Worker credentials match.

### Launch

Run the engine:

```bash
python run.py
```

## ☁️ Cloudflare Worker

Cloudflare Worker deployment has a dedicated setup guide covering:

- Worker creation
- BOOT generation
- SECRET generation
- Variables and Secrets configuration
- Deployment and troubleshooting

Read the complete guide:

**[Cloudflare Worker Setup Guide](worker/README.md)**

## 🔐 Security

- Never publish private credentials.
- Keep SECRET values outside public repositories.
- Do not upload personal configuration files.
- Use unique credentials for each deployment.
- Rotate exposed credentials immediately.

## 📌 Project Information

| Detail | Value |
|---|---|
| Project | CF-TG Engine |
| Version | 0.1.0 |
| Platform | Windows |
| Protocol | MTProto |
| Infrastructure | Cloudflare |

## 👨‍💻 Developer

**Developer:** [@iMoh4mm4D](https://github.com/mado3ein)

**GitHub:** [CF-TG-Engine](https://github.com/mado3ein/CF-TG-Engine)

**Telegram Channel:** [@DevMado3ein](https://t.me/DevMado3ein)

---

<p align="center">
  <strong>CF-TG ENGINE</strong>
  <br/>
  <i>Beyond Connectivity.</i>
</p>
