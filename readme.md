# EGBitTorrent

EGBitTorrent is a desktop BitTorrent client built with Python. It supports magnet links and `.torrent` files, with controls for managing downloads and viewing their progress.

## Features

- Add torrents from magnet links, `.torrent` files, or drag and drop
- Choose a save location, create a torrent folder, and assign torrents to groups
- Start, pause, force-start, and remove torrents; optionally delete downloaded files
- Set active download and transfer speed limits
- Search and filter torrents by name, status, or group
- View torrent details, file progress, peers, transfer rates, and traffic totals
- Review download history and export torrent metadata
- Choose a visual theme

## Requirements

- Python 3.10 or later
- A platform supported by the installed PyQt6 and libtorrent packages
- Network access for BitTorrent traffic

## Install and run

Run these commands from the project directory:

```shell
python -m venv .venv
```

Activate the virtual environment, then install the dependencies and start the application:

```shell
python -m pip install -r requirements.txt
python main.py
```

On Windows, activate the environment with:

```powershell
.\.venv\Scripts\Activate.ps1
```

On macOS or Linux, use:

```shell
source .venv/bin/activate
```

## Dependencies and libraries

The application directly uses:

- **libtorrent** - BitTorrent sessions, magnet links, torrent metadata, and transfers
- **PyQt6** - desktop interface and Qt application components
- **QtAwesome** - Font Awesome icons in the interface
- **SQLite** - local persistence through Python's standard-library `sqlite3` module

`requirements.txt` also installs `packaging` and `QtPy`, alongside the pinned PyQt6 components. The application source does not import these two packages directly.

## File and network access

No administrator or root privileges are normally required. The application needs:

- Read access to `.torrent` files selected by the user
- Write access to the chosen download folder
- Read and write access to `data/history.db` in the project working directory, where settings, active torrents, groups, traffic totals, and history are stored
- Network access to discover peers and transfer torrent data

The BitTorrent session listens on a high-numbered port and enables DHT, local peer discovery, UPnP, and NAT-PMP. A firewall may ask whether to allow network access. Blocking inbound connections can limit peer connectivity; outbound network access is still needed for normal use.

## Data and license

Run the application from the project directory so its relative `data/history.db` path resolves as expected. Downloaded files are saved to the configured destination, which defaults to the user's `Downloads` folder.

This project is distributed under the GNU General Public License v3.0. Use it only with content you are authorized to download or share.
