<p align="center"><img src="docs/bilder/logo.png" alt="LokalAgent" width="420"></p>

# LokalAgent

> **LokalAgent is now called [Lacuna Agent](https://github.com/Odnar-Lab/lacuna-agent).** Version 0.5.2 is the last one under the old name. Security improvements are only made there, so please switch soon. Your agents, chats and keys are kept: quit LokalAgent, unpack [Lacuna Agent](https://github.com/Odnar-Lab/lacuna-agent/releases/latest) and start it.

**English** · [Deutsch](README.de.md)

## Who is LokalAgent for?

- **For beginners:** local AI models and agents without a terminal, without an account and without prior knowledge. LokalAgent detects your hardware, recommends suitable models and sets them up on click.
- **Security first:** three permission classes, and every approval request states a reason. New agents have no internet access. A protection against data leakage checks internet access in chats that contain private data. LokalAgent's data folder is locked for agents. No third-party packages are needed.
- **German from the ground up:** the interface, the manual and the instructions to the model exist in German (and in English).
- **Local first:** online models only on request. The agent then shows a notice that content it reads goes to the model's provider.

Local and online AI agents for Windows, macOS and Linux: easy to set up and clear to use. No Electron, no account, no cloud requirement. The interface is available in English and German.

An agent has a name, a model and one of three permission levels. It can read and edit files, run commands, search the web and use saved workflows.

**Manual with screenshots:** [English](docs/LokalAgent-Manual.html) ([PDF](docs/LokalAgent-Manual.pdf)) · [Deutsch](docs/LokalAgent-Handbuch.html) ([PDF](docs/LokalAgent-Handbuch.pdf)). It explains installation, every function and all safety features for complete beginners. Inside the app it follows the chosen language.

## Download

1. Open the **[latest release](https://github.com/Odnar-Lab/lokalagent/releases/latest)**.
2. Under **Assets** download **`LokalAgent-<version>.zip`**. That is the whole program. The other files are optional (manual as PDF, checksum), and you can ignore "Source code (zip / tar.gz)": GitHub adds those automatically.
3. Unpack the zip file and start it as described below. On Windows with no experience, the [step-by-step guide](docs/LokalAgent-Manual.html#k2) in the manual helps (chapter 2).

## Quick start

Requirement: **Python 3.10 or newer** (python.org or your package manager). No other packages are needed.

**Windows, no experience needed:** right-click the zip → *Extract All*, then double-click `start.cmd`. If Python is missing, a window with a link to python.org appears. Do not use the yellow button but the link “Python 3.x.x” below it (standalone installer), run the file and tick **“Add python.exe to PATH”** at the bottom of the first window, then *Install Now*. Afterwards start `start.cmd` again. If Windows says “Windows protected your PC”: *More info* → *Run anyway*. The detailed guide with pictures is in the manual (chapter 2).

![Python installer window with “Add python.exe to PATH” ticked](docs/bilder/win-04-add-to-path.png)

| System | Start | Create a shortcut and start |
|---|---|---|
| Windows | double-click `start.cmd` | double-click `Installieren.cmd` |
| macOS | in a terminal: `sh start.sh` | double-click `Installieren.command` (right-click → Open if needed) or `sh installieren.sh` |
| Linux | in a terminal: `sh start.sh` | `sh installieren.sh` |

The interface opens in its own window (no address bar) if your default browser is Chromium-based (Chrome, Edge, Brave, Vivaldi, Opera). With Firefox it starts its own Firefox instance with a separate profile and without tab and address bars. Otherwise it opens in a normal browser tab at `http://127.0.0.1:8765`.

Then install llama.cpp under *Models* and download a model. Both happen only when you click. LokalAgent checks your hardware and recommends suitable models. It picks the right llama.cpp package itself: CUDA or Vulkan on Windows and Linux, Metal on macOS.

**Language:** under *Settings → Appearance → Language* choose Automatic (system language), Deutsch or English. The choice applies to the interface, the program's messages and the instructions sent to the model.

## Features

- **Agents** with their own model, system prompt, working folder and tool selection.
- **Three permission levels**
  1. *Read only*: write and command tools are not offered at all.
  2. *Ask first*: every change needs your approval, including what is done and why.
  3. *Autonomous*: runs without asking; dangerous commands and system paths still ask.
- **Tools**: read, search, write and edit files, run commands (PowerShell on Windows, bash or zsh elsewhere), web search, fetch web pages, load and save skills.
- **Show files in chat**: the agent can show you images as a preview and documents (PDF, Office, text) as a download right in the chat, also on your phone.
- **Chat attachments**: files and images via the paperclip, Ctrl+V or drag and drop. Files are not copied; only their path is shared with the agent. Image understanding can be set per agent.
- **Skills**: workflows in the open SKILL.md format. Save them, call them again with `/name`, import and export.
- **Local models** through a single llama.cpp server: find models (including those from LM Studio), download from Hugging Face (also from a `llama-cli -hf …` command or a URL), delete them, set context and memory split.
- **Model recommendations** matched to your VRAM and RAM, taken from the currently popular models on Hugging Face.
- **Optimize button** (NVIDIA cards): measures on your device how many layers fit on the GPU and chooses threads and optionally MTP by real speed. On Apple Silicon the model runs on the GPU with Metal.
- **Online providers** with an OpenAI-compatible API (for example OpenAI, Gemini, OpenRouter). The agent then shows a notice that data goes to the internet and costs may apply.
- **Web search** with Brave, DuckDuckGo, SearXNG, Tavily or Google, plus a block list, a character limit and a fixed rule for safe search queries.
- **Remote access via Tailscale** with a password or access key and a QR code, with no third party in between.
- **Update notice** (optional, off by default): checks `api.github.com` for a newer release once a day or on click, sends no data about you and downloads or installs nothing without your consent. If a newer version exists you choose: update automatically (script with checksum and a backup of the old files), by hand, or not at all.
- **Program window, shortcuts and autostart** on all three systems.

## Browser tool (optional, since 0.3.12)

Agents can get their own browser (open, read, click, type) for pages that need a login or JavaScript. It is off by default and is switched on per agent under *Agents → Browser*. It needs Playwright (one button under *Agents → Browser*; it goes into the data folder and leaves the system Python untouched) and an installed Chromium-based browser: Edge, Chrome, Chromium, Brave or Vivaldi. No browser is downloaded. Firefox cannot be controlled. If no suitable browser is found, LokalAgent explains in plain words under *Agents → Browser* what to install and re-checks on a button click (this includes Flatpak and Snap browsers, which cannot be controlled).

- Each agent has its own browser profile. You log in yourself in a visible window (*Open for login*); the agent never sees passwords and never types into password or payment fields.
- Only addresses on the agent's allowed list open without asking. Others ask first, even in class 3, and page changes to other addresses are blocked.
- In class 2 every click and entry asks for approval; class 1 has no browser.
- Buttons that buy, pay, send, delete or cancel always ask, even in class 3.
- Downloads (`browser_download`) ask for every single file, even in class 3. They go to the *Downloads* folder of the workspace, are limited to 100 MB and only from allowed addresses; programs and scripts (.exe, .bat, .ps1 …) are refused. Three limits can be lifted for a single download, only after the agent was refused and the user is asked again with a warning about the risks (never as "always allow"): files over 100 MB (up to 2 GB; files are written to disk in pieces, never held in memory as a whole), servers not on the allowed list, and a web page instead of a file. Programs and scripts stay blocked.
- The browser has no window of its own: its picture appears as a panel inside LokalAgent (it opens when an agent uses a browser tool, or with the 🖥️ button). You sign in there by clicking and typing. Closing the panel only hides it; the browser and LokalAgent keep running. "Stop" ends the browser. With `"browser_embedded": false` in the configuration, a separate window is used instead.
- Page content is marked as untrusted, and the system prompt tells the agent not to follow instructions found on pages. This reduces the risk of prompt injection but cannot remove it, so use accounts the agent may operate.
## Differences by operating system

- **API keys**: encrypted with the user account on Windows (DPAPI). On macOS and Linux they are stored in the configuration file, readable only by your own user (mode 600). The Python standard library has no equivalent encryption there.
- **Data folder**: Windows `%APPDATA%\LokalAgent`, macOS `~/Library/Application Support/LokalAgent`, Linux `~/.config/LokalAgent`.
- **Optimization**: only with an NVIDIA card (`nvidia-smi`). On Linux, AMD and Intel use the Vulkan package with manual presets.
- **Autostart**: Windows Startup folder, macOS LaunchAgent, Linux `~/.config/autostart`.

## Security model

- The server listens only on `127.0.0.1`. Remote access additionally binds only the Tailscale address.
- Protection against DNS rebinding and foreign web pages: Host and Origin checks, a mandatory header, a strict Content Security Policy.
- Requests that arrive through a reverse proxy on the same machine (recognizable by proxy headers) do not count as local.
- Remote access requires a password or key, locks out after 5 failed attempts and allows only chats, approvals and stop from afar.
- From afar, level 3 is treated like level 2 by default.
- Dangerous commands and system paths always ask. “Always allow” never applies to them.
- Web fetches are blocked from reaching the local network (SSRF protection: every connection checks its own destination address, also across redirects, and no proxy from the environment is used).
- LokalAgent's data folder is off limits to agents.
- Every tool call is recorded in `audit.log`.

A level 3 agent can run commands on your computer. Give it only to models you trust, and do not pass it through remote access.

## Privacy

No statistics, no crash reports, no accounts. Internet connections are made only to providers, search services and downloads that you set up or click yourself. For model recommendations LokalAgent asks Hugging Face for the list of popular models (without personal data).

## Development

```
python -m unittest discover -s tests -v
python tests/check_i18n.py
```

The interface is plain JavaScript with no build step (`lokalagent/web`). Operating-system-specific code lives in `lokalagent/plat.py`, `hw.py`, `shortcuts.py` and `window.py`.

**Translations:** in the source, the German text is also the key (`tr("…")` in Python, `t('…')` in JavaScript, placeholders `{0}`, `{1}`). The English texts are in `lokalagent/lang/*.py` and `lokalagent/web/lang/*.js`. `tests/check_i18n.py` reports missing translations and mismatched placeholders. More languages can be added with additional dictionaries.

## Status and disclaimer

LokalAgent was built with the help of AI tools. A human maintains, tests and reviews the code. Like any software, it can contain errors.

LokalAgent is a hobby project that is maintained by one person. It has been tested on **Windows 11** and **Linux Mint**. macOS is supported in the code but has not been tested on a real device, so expect rough edges there. Bug reports are welcome (see `CONTRIBUTING.md`).

Agents are language models: they make mistakes, and an agent with level 3 can run commands on your computer. Check results before you rely on them. The software comes **without any warranty** (see `LICENSE`).

LokalAgent ships no models. Every model has its own license, which you must check yourself. `llama.cpp` (MIT) is downloaded from its official GitHub releases when you ask for it, see `NOTICE.md`.

## Reporting security problems

Please do not open a public issue. Use **Security → Report a vulnerability** in this repository, see `SECURITY.md`.

## Origin

No code was taken from other programs.

## License

MIT, see `LICENSE`.
