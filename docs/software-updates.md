# SyncPlayer software updates

Windows and Android poll the official web server at startup and from Settings. The web player checks whether a newer build has already been deployed before offering to reload. The automatic-notification setting suppresses optional prompts. Mandatory updates are evaluated when the service is reachable, even when optional notifications are disabled.

## Configure the administrator

Run this on the Ubuntu server from an interactive terminal after deploying the update service. The email and password are entered locally. The password is stored as a salted scrypt hash. Running the command again replaces the single administrator.

```bash
sudo bash -c 'cd /opt/syncplayer-updates && umask 077 && /usr/bin/python3 -B -m syncplayer.update_service --state /var/lib/syncplayer-updates --set-admin'
sudo systemctl restart syncplayer-updates
```

The state directory uses a dynamic systemd user. Run the command while the service is up so the state directory is available. The installer's state directory is persistent. Back up `updates.sqlite3` along with other application state.

Open [Release management](https://web.sync.sculkmc.ir/admin/updates/) on the official site. The panel supports saving a draft, publishing an update, and unpublishing it independently for Windows, Android, and Web.

## Publish a release

1. Build and verify the client packages. Upload signed Android packages and the two Windows variants to GitHub Releases or the official downloads directory.
2. Enter the target version in `X.Y.Z` format, the download link and SHA-256 for each native package, and the release notes in English and Persian. Windows uses the installer or portable asset according to which application the user launched. Android uses its package installer and verifies that the APK is an upgrade for the running app.
3. Leave the minimum version blank for an optional update. Set the minimum to the target version to require the update for every older participating client. The security label is independent of the minimum version.
4. Save as a draft to review it, then publish. For Web, deploy the target version before publishing its policy. Unpublish if the release needs to be withdrawn.

Clients older than 1.11.0 do not contain this updater. The update service does not restart the app automatically. After a verified download, Windows opens the selected file's folder and Android offers the operating system's installer.
