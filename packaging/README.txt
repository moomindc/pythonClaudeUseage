ClaudeUsageBar
==============

Shows your Claude.ai 5-hour session usage as a slim progress bar with a live countdown
to the next reset. The bar can float on screen, sit on the taskbar, or dock into the
title bar of your Claude windows.

INSTALL
-------

The easiest way is the installer, ClaudeUsageBar-<version>-setup.exe: it needs no admin
rights, adds a Start menu entry and an uninstaller, and can start the bar with Windows.

From the zip instead:

1. Extract it into a folder you will keep, for example  %LOCALAPPDATA%\Programs
   (paste that into the Explorer address bar). Keep the whole folder together.

2. Double-click ClaudeUsageBar.exe.
   Windows may say it "protected your PC" because the program isn't signed.
   Click "More info", then "Run anyway".

FIRST RUN
---------

A setup window asks for your claude.ai session key (the sessionKey cookie from your
browser while signed in to claude.ai). It is stored only on this PC, in
%APPDATA%\ClaudeUsageBar\config.json, and sent only to claude.ai.

Right-click the bar or the tray icon for Settings.

UNINSTALL
---------

Use "Uninstall ClaudeUsageBar" in the Start menu (installer), or quit the bar and delete
its folder (zip). Settings and logs are in %APPDATA%\ClaudeUsageBar.
