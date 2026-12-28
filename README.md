# Learn-and-Code-2026

This repository contains the Clean Code chapter guides and SafeRestore.

`Guide_for_Clean_Code_Tanishka_Borade` holds the Clean Code notes.
`SafeRestore` holds the backup application.

# SafeRestore

SafeRestore backs up folders or files, keeps file versions, checks SHA-256 integrity, restores files, and can watch sources for later changes.

## Setup

Python 3 is required. The application uses only the Python standard library, including `tkinter` for the window.

## Run

From the `SafeRestore` folder:

```powershell
python main.py
```

This opens the SafeRestore window. Use the buttons and folder pickers. Choose **manual** or **live** from the radio buttons when you set backup mode.

The text menu is available with:

```powershell
python main.py --console
```

Application data is stored in `%LOCALAPPDATA%\SafeRestore` on Windows and `~/.saferestore` on Linux.

A scheduled backup can be launched with:

```powershell
python main.py --backup-source 1
```

## Tests

From the `SafeRestore` folder:

```powershell
python -m unittest discover -s tests -v
```

Tests use temporary folders and a fake notifier. They do not send email.

## Demo

1. Click **Add destination** and choose a folder. Pick local, external, or onedrive.
2. Click **Register source** and choose a folder or file. Optional preferences can set retention and manual or live mode.
3. Click **Create backup** and confirm a version file appears under the destination.
4. For a fast live demo, click **Edit retention** and set the minimum version gap to 0. Click **Start live protection** and edit a file. Watch the live status panel until the file becomes synced.
5. Click **Verify backup**, then **Restore files** into a separate folder.
6. Click **Show versions** and restore an older version number.
7. Click **Save schedule** for a daily or weekly time and copy the printed Task Scheduler or cron command. Weekly schedules ask for a weekday.
8. Default email mode is `digest`. Email is sent only when SMTP settings and `SAFERESTORE_SMTP_PASSWORD` are set. Console and log notices still work when email mode is `off`.

## Class diagram

```text
DesktopApp or ConsoleMenu
  -> Desktop dialogs, or ConsoleUI
  -> SourceCatalog -> Database
  -> DestinationCatalog -> Database
  -> BackupService -> FileScanner, ChecksumCalculator, FileCopier, VersionStore
  -> IntegrityVerifier
  -> FileRestorer
  -> BackupSynchronizer
  -> LiveWatcher
       -> FileScanner
       -> ChangeDetector
       -> Debouncer
       -> BackupService
       -> RetentionPolicy
       -> EventJournal
       -> NotificationDispatcher
  -> OperationNotifier -> EventJournal, NotificationDispatcher
  -> ScheduleFormatter
  -> ReportBuilder

Notifier
  <- ConsoleNotifier
  <- LogNotifier
  <- EmailNotifier

NotificationDispatcher -> Notifier
Database  (only class that runs SQL)
```
