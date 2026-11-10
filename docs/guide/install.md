# Install APIRipple

APIRipple is a desktop app. You don't need Python, Git or a terminal.

## 1. Download

1. Open the [APIRipple releases page](https://github.com/Sukbuk/api-ripple/releases). If GitHub shows "404", ask the owner to give your GitHub account access.
2. Under the newest release, open **Assets** and download the file for your computer:

| Computer | File |
|----------|------|
| Windows 10 or 11 | `APIRipple_<version>_x64-setup.exe` |
| Mac with Apple silicon (M1 or later) | `APIRipple_<version>_aarch64.dmg` |

Macs with Intel processors are not supported in the alpha.

## 2. Install

### Windows

1. Double-click `APIRipple_<version>_x64-setup.exe`. It installs for your user account only, so it doesn't need admin rights.
2. If Windows shows **Windows protected your PC**, select **More info**, then **Run anyway**. You see this because alpha builds are not code-signed yet.
3. When setup finishes, open **APIRipple** from the Start menu.

### macOS

1. Open the `.dmg` file and drag **APIRipple** into **Applications**.
2. Open **APIRipple** from Applications. macOS blocks it the first time, because alpha builds are not notarized yet.
3. Open **System Settings**, then **Privacy & Security**. Scroll down to the message about APIRipple and select **Open Anyway**, then confirm.

If there is no **Open Anyway** button, open **Terminal** and run this command once, then open the app again:

```text
xattr -dr com.apple.quarantine /Applications/APIRipple.app
```

## 3. First run

1. The app shows a splash screen for a few seconds while it starts its local service. Everything runs on your computer. The app only goes online to download the documentation pages you choose to watch.
2. Open **Sources** and turn off the API families you don't follow. A first sync of every source takes a long time.
3. Select **Sync now** on a source, or **Sync all**. The first sync records the current state of the docs. Changes show on **Today** from the second sync on.
4. To keep it up to date automatically, open **Sources**, then the **Schedule** tab, and set a weekly schedule.

APIRipple keeps running in the system tray when you close the window. Quit it from the tray icon.

## Where your data lives

| Computer | Folder |
|----------|--------|
| Windows | `%LOCALAPPDATA%\apiripple` |
| macOS | `~/Library/Application Support/apiripple` |

The folder holds `config/` (settings and sources), `data/` (the database and logs) and `vault/` (Markdown notes you can open in Obsidian).

## Update

Download the newer installer from the releases page and run it. It replaces the app and keeps your data folder.

## Uninstall

- **Windows:** **Settings**, then **Apps**, then **Installed apps**, then **APIRipple**, then **Uninstall**.
- **macOS:** quit APIRipple from the menu bar, then move it from **Applications** to the Bin.

Uninstalling doesn't delete your data folder. Delete it yourself if you want to remove everything.

## Report a problem

1. In the app, press **Ctrl+Shift+J** (**Cmd+Shift+J** on a Mac) or choose **Help**, then **Open diagnostics log**.
2. Copy the last lines of the log and send them to the owner, with what you were doing when it went wrong.

The full log file is `data/logs/apiripple.log` in your data folder.
