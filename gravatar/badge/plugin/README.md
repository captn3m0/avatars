# Badge mode

Open badge.epub and the badge takes over the screen:

- the first page for 10 seconds, then another page for 5 seconds, and back
- a new brightness (50 to 100%) and warmth every 3 seconds
- inverted colours every 10 seconds

Press Home to stop. No other book starts it.

If you see this text after opening the plugin, the firmware cannot run apps.
It needs a CrossPoint build newer than 2.1.0.

Set Settings > Sleep timeout to Never, or the reader sleeps mid-show.
Turn the front light on first; the plugin does not switch it on.
The light returns to your saved level when the reader next wakes.

## Build

    ./build.py ../../badge.epub -o /run/media/nemo/disk

This needs git, clang, lld and llvm. Without -o, it only fills dist/.
pages.bin holds your badge pages, phone numbers included. Do not commit it.
