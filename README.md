# ⚡ CF-TG ENGINE
### A Different Approach to Connectivity.

<p align="center">
  <strong>MTProto Connectivity Engine</strong>
  <br>
  Built around Cloudflare infrastructure.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-0.1.0-00AEEF?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Platform-Windows-0078D6?style=for-the-badge&logo=windows" />
  <img src="https://img.shields.io/badge/Protocol-MTProto-26A5E4?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Infrastructure-Cloudflare-F38020?style=for-the-badge&logo=cloudflare" />
</p>

---

## ◈ Overview

**CF-TG Engine** is a dedicated connectivity engine built to combine MTProto, Cloudflare Workers and intelligent traffic-handling mechanisms in one manageable environment.

Designed with a focus on modular architecture, runtime visibility and operational control.

Not just another configuration generator — a complete engine environment.

## ◈ Core Architecture

| Component | Purpose |
|:--|:--|
| MTProto Core | Telegram connectivity layer |
| Cloudflare Worker | Cloudflare-based transport infrastructure |
| WSS Transport | WebSocket Secure communication |
| Lane Pool | Multi-lane management |
| Decoy Engine | Wrong Sequence Decoy handling |
| Session Manager | Connection and session management |

## ◈ Engine Capabilities

**01 — Traffic Intelligence**
- Live traffic statistics
- Upload / Download monitoring
- Active connection tracking
- Retry and error statistics

**02 — Lane Pool Management**
- Pool status monitoring
- Hit / Miss statistics
- Multi-lane management

**03 — Decoy Management**
- Wrong Sequence Decoy mechanism
- Decoy request monitoring
- Success and rejection statistics

**04 — Runtime Control**
- Live execution mode
- Background execution mode
- Start / Stop controls
- Runtime status monitoring

**05 — Diagnostics & Logs**
- Built-in Self Check
- Worker diagnostics
- Live runtime logs
- Recent log inspection

**06 — Telegram Integration**
- Direct Telegram proxy integration
- Proxy link handling

## ◈ Getting Started

### Requirements

- Windows environment
- Python runtime
- Required packages
- Cloudflare Worker deployment
- Telegram client

### Installation

Clone the repository:

```bash
git clone https://github.com/mado3ein/CF-TG-Engine.git
```

Enter the project directory:

```bash
cd CF-TG-Engine
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Prepare your configuration using:

```text
config.example.json
```

Configure the required Worker connection details, then launch:

```bash
python run.py
```

### Cloudflare Setup

The Worker has its own deployment and configuration process.

See the dedicated guide:

**[Worker Deployment Guide](worker/README.md)**

## ◈ Security

- Keep private configuration files out of public repositories.
- Never expose Worker secrets or credentials.
- Use unique credentials for each deployment.
- Review your configuration before publishing.

## ◈ Project Status

**Current Version:** `v0.1.0`

This project is under active development. Features and implementation details may evolve between releases.

## ◈ Credits

**Developed by:** [@iMoh4mm4D](https://github.com/mado3ein)

**Telegram Channel:** [@DevMado3ein](https://t.me/DevMado3ein)

**Repository:** [CF-TG-Engine](https://github.com/mado3ein/CF-TG-Engine)

---

<p align="center">
  <strong>CF-TG ENGINE</strong>
  <br>
  <i>Engineered for Connectivity. Designed for Control.</i>
</p>
