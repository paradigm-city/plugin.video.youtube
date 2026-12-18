<img src="resources/media/icon.png" alt="" width="128">

# YouTube-P

A modified version of the [YouTube add-on for Kodi](https://github.com/anxdpanic/plugin.video.youtube). It installs next to the original as a separate add-on, so you can try it without giving anything up.

[![Add-on Validations](https://github.com/paradigm-city/plugin.video.youtube/actions/workflows/addon-validations.yml/badge.svg?branch=master)](https://github.com/paradigm-city/plugin.video.youtube/actions/workflows/addon-validations.yml)
![License](https://img.shields.io/badge/license-GPL--2.0--only-success.svg)
![Kodi version](https://img.shields.io/badge/kodi-nexus%2B-success.svg)

This is an unofficial version. It is not supported by the developers of the original add-on, so please don't report problems with it to them. Use this project's [issues page](https://github.com/paradigm-city/plugin.video.youtube/issues) instead.

## What is different

It is based on version 7.4.4 of the original and adds:

- **Easier sign-in:** scan a QR code with your phone, or let Kodi open a guided sign-in page in the web browser on the same device.
- **More reliable watch history:** videos are also added to your YouTube history when YouTube refuses the usual requests for them, and after you sign in again without restarting Kodi.
- **Better artwork:** landscape (16:9) images in lists, and no more missing pictures when a high resolution thumbnail doesn't exist.
- **Reworked context menus:** including the menus of search results, and the correct subscription status of channels.
- **Fewer API requests:** less quota used to find out which channels you are subscribed to.

The [changelog](changelog.txt) has the full list. Version 8 of the original is a complete rewrite, and its new features are not part of this version.

## Install

You need Kodi 20 (Nexus) or newer.

1. In Kodi, open **Settings > File manager > Add source** and enter `https://paradigm-city.github.io/repository.paradigm_city/`
2. Open **Add-ons > Install from zip file**, choose that source and select `repository.paradigm_city-<version>.zip`. Kodi may first ask you to allow add-ons from unknown sources.
3. Open **Add-ons > Install from repository > paradigm_city Repository > Video add-ons > YouTube-P** and select **Install**.

Kodi then finds new versions through the repository.

### Moving from the original add-on

If the original add-on is installed, this one offers to import its data the first time it starts: settings, sign-in, API keys, history, bookmarks, Watch Later list and search history. The original isn't changed. Afterwards you can choose to disable it, or keep using both.

Kodi favourites, skin shortcuts and other add-ons that open the original keep doing so. To use this version instead, create them again from here.

## Sign in

Select **Sign In** in the add-on and follow the steps on the screen. You will be asked to allow access more than once, because the add-on uses several YouTube applications. Allow all of them, otherwise some features won't work.

To use your own API keys, follow the original add-on's [guide to personal API keys](https://github.com/anxdpanic/plugin.video.youtube/wiki/Personal-API-Keys).

## Troubleshooting

**Videos only play in low resolution, such as 360p.** Turn off your VPN and try again. YouTube often asks VPN users to confirm they're "not a bot", and then only offers low quality. If that doesn't help, check that **Use InputStream.Adaptive** and **Use MPEG-DASH for videos** are enabled in the add-on's settings.

**Something else doesn't work.** Turn on **Settings > System > Logging > Enable debug logging** in Kodi, repeat the problem and [open an issue](https://github.com/paradigm-city/plugin.video.youtube/issues/new/choose) with your Kodi version, what you did and the complete `kodi.log`. Issues are public, so check the log for personal details first.

## Development

The `master` branch holds the current version. To run the tests, which don't need Kodi:

```sh
python -m pip install -r requirements-dev.txt
python -m pytest
```

Tests marked `live` send real requests to YouTube and only run with `python -m pytest -m live`. The add-on has to work with Python 3.8, which Kodi 21 uses on Windows.

To try your changes in Kodi, the add-on's folder has to be named `plugin.video.youtube-paradigm`.

Releases are built by the [paradigm_city Kodi repository](https://github.com/paradigm-city/repository.paradigm_city).

## Credits and license

The original add-on was created by bromix and is developed by [anxdpanic](https://github.com/anxdpanic), [MoojMidge](https://github.com/MoojMidge) and [many others](https://github.com/anxdpanic/plugin.video.youtube/graphs/contributors). This version is maintained by [paradigm_city](https://github.com/paradigm-city).

Licensed under [GPL-2.0-only](LICENSES/GPL-2.0-only). Not affiliated with or endorsed by YouTube, Google or Kodi.
