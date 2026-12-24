# sc-mp3

sc-mp3 saves songs from SoundCloud and YouTube as MP3 files that Spotify can play as local files. You paste a link, check the title, artist and cover it suggests, and save. The songs go into a folder on your computer, which you add to Spotify once.

sc-mp3 runs on 64-bit Windows, on Macs with macOS 12 or later, and on Linux.

![The sc-mp3 window, reviewing a track before saving it](docs/screenshots/main-window.png)

## Install on Windows

1. Download `sc-mp3-<version>-windows-x64.zip` from the [latest release](../../releases/latest). It's about 35 MB.
2. Extract the zip: right-click it, choose Extract All, then Extract. sc-mp3 doesn't run from inside the zip. Extracted, it takes about 61 MB.
3. Open the extracted `sc-mp3` folder and double-click `sc-mp3.exe`.

sc-mp3 isn't signed, so the first time you open it Windows shows "Windows protected your PC". Select More info, then Run anyway.

If Smart App Control is on, Windows blocks sc-mp3 with no option to run it. Smart App Control can't make an exception for one app. You can turn it off in Windows Security › App & browser control › Smart App Control settings. On some versions of Windows you can't turn it back on without reinstalling Windows, so decide before you do.

If sc-mp3 says it needs WebView2, select Yes to open Microsoft's download page, install it, then open sc-mp3 again.

To update, quit sc-mp3, download the new zip, extract it, and replace the old `sc-mp3` folder with the new one. Your songs, settings and queue stay, since sc-mp3 keeps them outside that folder.

## Install on a Mac

1. Check which kind of Mac you have: open the Apple menu, then About This Mac. If it shows a Chip such as Apple M1 or later, you need `sc-mp3-<version>-macos-arm64.zip`, about 32 MB. If it shows a Processor from Intel, you need `sc-mp3-<version>-macos-x64.zip`, about 33 MB.
2. Download that zip from the [latest release](../../releases/latest).
3. Open your Downloads folder. If Safari didn't unzip the file already, double-click it. You get a folder named `sc-mp3`.
4. Drag `sc-mp3` (sc-mp3.app) from that folder into Applications. It takes about 60 MB.
5. Open sc-mp3 from Applications.

sc-mp3 isn't notarized by Apple, so macOS stops it the first time. On macOS 15 and later:

1. macOS says "sc-mp3" Not Opened, because Apple could not verify it is free of malware. Select Done.
2. Open System Settings, then Privacy & Security. Scroll down to Security, where it says "sc-mp3" was blocked. Select Open Anyway. The button stays there for about an hour after you tried to open sc-mp3.
3. macOS asks you to confirm with Open Anyway, and for your password or Touch ID. Answer both.

On macOS 12 to 14, Control-click sc-mp3 in Applications, choose Open, then select Open in the message.

After that, sc-mp3 opens like any other app.

To update, quit sc-mp3, download the new zip, and drag the new sc-mp3 into Applications to replace the old one. macOS asks again the first time you open each new version. Your songs, settings and queue stay, since sc-mp3 keeps them outside the app.

## Install on Linux

On Linux you install sc-mp3 from GitHub with [uv](https://docs.astral.sh/uv/), and it uses your distro's ffmpeg. These steps were checked on Ubuntu 24.04, Fedora 44 and Arch Linux.

1. Install ffmpeg, git, curl and the libraries Qt needs. A desktop install has most of them already.

   Ubuntu:

   ```
   sudo apt install ffmpeg git curl libegl1 libnss3 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxcb-xkb1 libxkbcommon-x11-0
   ```

   Fedora:

   ```
   sudo dnf install ffmpeg-free git curl xcb-util-cursor xcb-util-wm xcb-util-image xcb-util-keysyms xcb-util-renderutil libxkbcommon-x11 nss mesa-libEGL
   ```

   Arch:

   ```
   sudo pacman -S --needed ffmpeg git curl xcb-util-cursor xcb-util-wm xcb-util-image xcb-util-keysyms xcb-util-renderutil libxkbcommon-x11 libxcomposite libxdamage libxtst nss libglvnd
   ```

2. Install uv, then open a new terminal so it's on your PATH:

   ```
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

3. Install sc-mp3:

   ```
   uv tool install --python 3.13 "sc-mp3[qt] @ git+https://github.com/rajansavani/sc-mp3"
   ```

   sc-mp3 needs Python 3.13. If your system has another version, uv downloads 3.13 for sc-mp3 alone. With Qt, sc-mp3 takes about 780 MB.

4. Run `scmp3` to open the window. `scmp3 --help` lists the commands you can run in a terminal instead.

5. To open sc-mp3 from your app menu as well, run:

   ```
   scmp3 app-menu
   ```

   This adds `sc-mp3.desktop` to `~/.local/share/applications` and the icon to `~/.local/share/icons`.

If your shell says `scmp3` isn't found, run `uv tool update-shell` and open a new terminal.

To update, run `uv tool upgrade sc-mp3`. To remove sc-mp3, run `scmp3 app-menu --remove` and then `uv tool uninstall sc-mp3`. Your songs and settings stay.

If ffmpeg is missing, sc-mp3 says so before it downloads a track, with the command to install it.

### GTK instead of Qt

sc-mp3 can use your desktop's GTK and WebKitGTK in place of Qt, which takes about 240 MB instead of 780 MB. uv builds PyGObject for it, so in place of step 1 you need these packages.

Ubuntu:

```
sudo apt install ffmpeg git curl gir1.2-webkit2-4.1 libgirepository1.0-dev libcairo2-dev pkg-config gcc
```

Fedora:

```
sudo dnf install ffmpeg-free git curl webkit2gtk4.1 gobject-introspection-devel cairo-gobject-devel cairo-devel pkgconf-pkg-config gcc
```

Arch:

```
sudo pacman -S --needed ffmpeg git curl webkit2gtk-4.1 gobject-introspection cairo pkgconf gcc
```

Then install uv as in step 2, and install sc-mp3 without the Qt extra:

```
uv tool install --python 3.13 "sc-mp3 @ git+https://github.com/rajansavani/sc-mp3" --with "pywebview[gtk]"
```

## First run

Setup has four steps:

1. Where your songs go. The default is Music › sc-mp3, and each artist gets a folder inside it.
2. How titles look. Pick where featured artists go. You can change this later.
3. SoundCloud account, optional. Signing in gets you the artist's original file when they allow downloads, and AAC 256 kbps with Go+. Select Sign in to SoundCloud. On Windows, select Continue in your browser. SoundCloud's sign-in page opens in a new window of your default browser when it's Edge, Brave, Chrome, Vivaldi or Chromium, and in Edge otherwise. Sign in there with Google, Apple or your email, and the window closes by itself. It has a profile of its own, which sc-mp3 keeps so Google remembers you next time, and deletes when you sign out. To use another of those browsers, pick it in Settings › SoundCloud account. On macOS and Linux, and as a backup on Windows, the dialog shows how to copy the sign-in from a browser yourself. Its steps name Windows keys, so on a Mac press Command-Shift-N instead of Ctrl+Shift+N, and Command-Option-I instead of F12. You can also select Skip for now and sign in later from the top bar.
4. Add the folder to Spotify. In Spotify on your computer, select your profile picture at the top right, then Settings. Under Your Library, turn on Show Local Files. Choose Add a source and pick the sc-mp3 folder. Your songs appear under Local Files in Your Library. Then select Finish in sc-mp3.

sc-mp3 checks GitHub once a day, and tells you when a new version is out. yt-dlp, the part that reads SoundCloud and YouTube, updates by itself. You can turn off either one in Settings › Engine and updates.

## Save a song

Copy a SoundCloud, YouTube or YouTube Music link, then press Ctrl+V in the sc-mp3 window (Command-V on a Mac), or paste it into the box at the top and select Add. sc-mp3 suggests a title, artist and cover. Fix anything that's wrong, then select Save to library or press Enter.

The suggestion comes from the uploader's own title. "Kaia - Paper Moon (feat. Lou V) [prod. Hazy] FREE DL" becomes Paper Moon by Kaia, featuring Lou V, whoever uploaded it. Each cleanup is listed under the fields, and a click undoes it. You can also move, add and remove artists yourself.

Songs save as MP3 320 kbps, with the tags, the cover and the source link in the file. A song that comes as an MP3 is copied as it is. Settings › Audio and cover art has other formats, but Spotify on phones plays only MP3.

You can paste several links at once, then select Save all. Or go through them one at a time: Enter saves a song and opens the next. Your first YouTube link asks to add YouTube support, about 40 MB, downloaded once. Select Download it.

A SoundCloud album or playlist link becomes one item in the queue, with a row for each track. A set that SoundCloud marks as an album, EP or single saves as an album, with one cover, the album name and track numbers. Other sets, such as playlists, save as separate songs. You can switch between the two, leave tracks out, and fix titles and artists in the table before you save. YouTube playlists can't be saved yet.

## Fix the tags of songs you already have

Drop MP3 or M4A files on the sc-mp3 window, or select Open audio files when the queue is empty. The same editor opens with the file's own title, artist and cover, cleaned up the same way, and nothing is downloaded. Select Save changes to the file, and sc-mp3 writes the new tags into it where it is. If you change the title, artist or album of a song that's in a Spotify playlist, Spotify treats it as a different song, so add it to the playlist again. If Spotify keeps showing the old tags, see [Spotify isn't showing my changes](#spotify-isnt-showing-my-changes).

## Songs on your phone

Spotify on a phone plays MP3 files stored on the phone itself. You don't need Premium.

1. In Spotify on the phone, go to Settings and privacy › Apps and devices and turn on Local audio files.
2. Copy the MP3 files to the phone.
   - iPhone: copy them into Files › On My iPhone › Spotify. From a Windows PC, connect the iPhone and use file sharing in the Apple Devices app or iTunes. From a Mac, connect the iPhone, select it in the Finder sidebar, open Files, and drag the songs onto Spotify. Copy the song files themselves, not the artist folders they're in.
   - Android: copy them into the phone's storage, for example the Music folder, over USB.

## Spotify isn't showing my changes

Spotify keeps its own list of local files and can be slow to notice new or edited songs. Try these in order:

1. In Spotify's settings, turn Show Local Files off, then on again.
2. Remove the sc-mp3 folder from Spotify's sources, then add it again.
3. Quit Spotify, delete the file `local-files.bnk`, then open Spotify again. To find the file, select the settings button at the top right of sc-mp3, then Spotify help › Songs not showing up › Open the folder with local-files.bnk.

## License

sc-mp3 is for personal use. Respect the artists and the terms of each service you download from. Tracks protected by DRM can't be saved.

sc-mp3 is licensed under GPL-3.0-or-later. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Developer setup

You need [uv](https://docs.astral.sh/uv/). It downloads Python 3.13 if you don't have it.

```
uv sync
uv run scmp3 --dev-ui               # the UI in your browser, with sample data
uv run scmp3                        # the app
uv run ruff check
uv run ruff format --check
uv run pytest
uv run python packaging/build.py
```

[docs/guides](docs/guides) explains each part of the code: which file to open first, how to add the usual things, and what has gone wrong before.

On Linux, run `uv sync --extra qt`, since the window needs Qt there. On Windows and macOS, `uv run python packaging/fetch_binaries.py` downloads the ffmpeg that saving needs. The app uses the same settings and sign-in as the one you installed. To keep them apart, set `SCMP3_HOME` to an empty folder and `PYTHON_KEYRING_BACKEND` to `keyring.backends.fail.Keyring`.

Some tests need a full ffmpeg on your PATH, and skip without one. `packaging/build.py` builds the zip for the computer it runs on into `dist/`: the Windows zip on Windows, and on a Mac the zip for that Mac's kind of processor. On a Mac, the build stops if the app would hold your home folder's path, and uv keeps its Python in your home folder. Set `UV_PYTHON_INSTALL_DIR` to a folder outside it, such as `/Users/Shared/uv-python`, before `uv sync`.
