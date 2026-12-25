<p align="center">
  <img src="docs/images/logo.svg" alt="Lightning Piggy Clock" width="100%">
</p>

A bedside alarm clock for **MicroPythonOS**, designed for the Waveshare ESP32-P4 touchscreen. Pink seven-segment digits light up a black screen. Tap the eye at bedtime, then wake up to three oinks.

<p align="center">
  <img src="docs/images/daddy-clock.png" alt="3D render of Daddy Piggy with the pink clock face on its 4.3-inch touchscreen" width="100%">
</p>

**Leave Piggy Clock open and the board powered for the alarm to ring.** The alarm works on the clock face and in its settings. Going Home or opening another app stops the sound and cancels any current snooze.

## Install

**New in 1.3.0** — Tap the cube to switch from Classic to Blockclock. The clock now adapts to round screens and larger landscape displays.

1. Download [Piggy-Clock.mpk](https://github.com/LightningPiggy/lightning-piggy-clock/releases/latest/download/Piggy-Clock.mpk) from the [latest release](https://github.com/LightningPiggy/lightning-piggy-clock/releases/latest). The package targets MicroPythonOS 0.25.0.
2. For sound, install the [Lightning Piggy wallet app](https://github.com/LightningPiggy/LightningPiggyApp) and connect a speaker. The clock uses four sound files from that app. You can use the clock without connecting a wallet.
3. Connect the board over USB, close any serial monitor and run the following commands in the download folder with [mpremote](https://docs.micropython.org/en/latest/reference/mpremote.html) installed. This replaces any previous installation under `com.lightningpiggy.clock` and restarts the board.

```sh
mpremote resume fs cp Piggy-Clock.mpk :Piggy-Clock.mpk
mpremote resume exec "from mpos import AppManager; AppManager.install_mpk('Piggy-Clock.mpk', 'apps/com.lightningpiggy.clock')" + reset
```

Open **Piggy Clock** from the launcher. Dashes mean the OS is waiting for its clock to sync. Check **Settings → Timezone** in MicroPythonOS if the hour is wrong.

## Switch between Classic and Blockclock

Tap the **cube** at the bottom left to show Bitcoin block height. Tap the **clock** in the same position to return to Classic. The app remembers the face you choose. Both faces share the alarm, time zone, colours and dimmer. Swipe down from the top of the screen and tap **Home** to leave the app.

![Blockclock with local time at the top left, alarm at the top right and a pink projected block](docs/images/blockclock.png)

The large digits show the latest confirmed Bitcoin height. **Next #** identifies the projected block. The tiles illustrate how full that block might be. They rearrange as the estimate changes. A tile can represent many transactions, and a full grid gives no indication of when the block will be mined. The figures below the height are the estimated transaction count and median fee rate.

Blockclock subscribes to the [mempool.space public stream](https://mempool.space/docs/api/websocket). A gently pulsing pink dot beside **LIVE** means the stream is active. The dot disappears for snapshots and while reconnecting. Switching to Classic stops the feed. If you switch back, **Updating** shows the last estimate for up to 30 seconds from when it arrived. A change in height clears the previous estimate immediately. If the stream drops, the clock tries an [HTTPS snapshot](https://mempool.space/docs/api/rest). **Last known** marks a cached height when the estimate is unavailable. The clock retries after 5 seconds and gradually increases the interval to 30 seconds. A successful snapshot restores the 30-second interval. If an alarm rings, the large time and alarm controls take priority.

## Set a morning alarm

<p align="center">
  <img src="docs/images/face.png" alt="Clock face showing a daily alarm set for 07:30" width="65%">
</p>

| Choose a time and sound | When the alarm rings |
| --- | --- |
| ![Settings with alarm volume, time zone, LED colours and four sounds](docs/images/settings.png) | ![Ringing alarm with Snooze 5 min and Dismiss buttons](docs/images/alarm.png) |

1. Tap the **cog** or **Alarm off**. Tap **Off** to turn the daily alarm on. Hold the hour or minute buttons to adjust quickly.
2. Set the volume and tap **Oink**, **Squeal**, **Hungry pig** or **Bitcoin!** to preview. Check that you can hear the preview. Zero volume, missing audio files or an unavailable speaker leave you with a visual alarm.
3. Choose 12-hour or 24-hour time and a colour. Tap **Save**. **Cancel** discards your changes.

The alarm repeats every five seconds for up to two minutes. Oink plays three times per cycle. Each other sound plays once. The initial volume is 60%.

- **Snooze 5 min** pauses the alarm for five minutes. **Cancel snooze** skips that repeat.
- **Dismiss** stops the alarm for today. It stays enabled for tomorrow.
- The **eye** softens the digits and controls. The hardware backlight keeps its system setting.
- The **pig** closes the clock and opens the wallet app.

## Travel and daylight saving

Tap **Zone** in the clock settings to cycle through the options, then tap **Save**.

| Zone | How it works |
| --- | --- |
| System | Follows the MicroPythonOS time zone. This is the default. |
| Budapest or London | Uses the city's daylight saving rules for the display and alarm. |
| Wi-Fi Budapest or Wi-Fi London | Links the connected Wi-Fi name to the selected city. Other networks use system time. |

The Wi-Fi option remembers one network using a hash stored on the device. It checks the connected network every 15 seconds. Networks with identical names will match. A brief disconnection preserves the last zone. After startup, the system zone applies until the first connection. Save **System** or a fixed city to forget the link.

A daily alarm in a skipped hour will miss that day. A repeated hour will only trigger it once.

## Round and larger displays

The app chooses a layout from the resolution that MicroPythonOS reports at launch. On a landscape display at least 800 × 480, the clock scales evenly and stays centred. At 1024 × 600 the clock fills the height with a 12-pixel margin on each side.

The app treats 720 × 720 and 800 × 800 displays as round. The widest part of the screen holds the large digits. The shortcuts, Save, Cancel, Snooze and Dismiss sit inside the circular edge. Square panels with these resolutions use the same layout.

![Classic, Blockclock and Settings on a 720 × 720 round display and a 1024 × 600 landscape display](docs/images/display-layouts.png)

These previews use sample block data. We tested layouts and simulated taps in the desktop emulator. Check that MicroPythonOS supports your specific board before installing.

### Emulator screenshots

Expand a display size and select a screenshot to open the full-resolution PNG. The black corners in the round captures fall outside the visible screen.

<details>
<summary>4-inch round · 720 × 720</summary>

| Classic | Blockclock |
| --- | --- |
| [![4-inch round · 720 × 720 showing Classic](docs/images/screens/720x720-classic.png)](docs/images/screens/720x720-classic.png) | [![4-inch round · 720 × 720 showing Blockclock](docs/images/screens/720x720-blockclock.png)](docs/images/screens/720x720-blockclock.png) |
| **Settings** | **Alarm** |
| [![4-inch round · 720 × 720 showing Settings](docs/images/screens/720x720-settings.png)](docs/images/screens/720x720-settings.png) | [![4-inch round · 720 × 720 showing Alarm](docs/images/screens/720x720-alarm.png)](docs/images/screens/720x720-alarm.png) |

</details>

<details>
<summary>3.4-inch round · 800 × 800</summary>

| Classic | Blockclock |
| --- | --- |
| [![3.4-inch round · 800 × 800 showing Classic](docs/images/screens/800x800-classic.png)](docs/images/screens/800x800-classic.png) | [![3.4-inch round · 800 × 800 showing Blockclock](docs/images/screens/800x800-blockclock.png)](docs/images/screens/800x800-blockclock.png) |
| **Settings** | **Alarm** |
| [![3.4-inch round · 800 × 800 showing Settings](docs/images/screens/800x800-settings.png)](docs/images/screens/800x800-settings.png) | [![3.4-inch round · 800 × 800 showing Alarm](docs/images/screens/800x800-alarm.png)](docs/images/screens/800x800-alarm.png) |

</details>

<details>
<summary>4.3-inch landscape · 800 × 480</summary>

| Classic | Blockclock |
| --- | --- |
| [![4.3-inch landscape · 800 × 480 showing Classic](docs/images/screens/800x480-classic.png)](docs/images/screens/800x480-classic.png) | [![4.3-inch landscape · 800 × 480 showing Blockclock](docs/images/screens/800x480-blockclock.png)](docs/images/screens/800x480-blockclock.png) |
| **Settings** | **Alarm** |
| [![4.3-inch landscape · 800 × 480 showing Settings](docs/images/screens/800x480-settings.png)](docs/images/screens/800x480-settings.png) | [![4.3-inch landscape · 800 × 480 showing Alarm](docs/images/screens/800x480-alarm.png)](docs/images/screens/800x480-alarm.png) |

</details>

<details>
<summary>7-inch landscape · 1024 × 600</summary>

| Classic | Blockclock |
| --- | --- |
| [![7-inch landscape · 1024 × 600 showing Classic](docs/images/screens/1024x600-classic.png)](docs/images/screens/1024x600-classic.png) | [![7-inch landscape · 1024 × 600 showing Blockclock](docs/images/screens/1024x600-blockclock.png)](docs/images/screens/1024x600-blockclock.png) |
| **Settings** | **Alarm** |
| [![7-inch landscape · 1024 × 600 showing Settings](docs/images/screens/1024x600-settings.png)](docs/images/screens/1024x600-settings.png) | [![7-inch landscape · 1024 × 600 showing Alarm](docs/images/screens/1024x600-alarm.png)](docs/images/screens/1024x600-alarm.png) |

</details>

<details>
<summary>Landscape · 1280 × 720</summary>

| Classic | Blockclock |
| --- | --- |
| [![Landscape · 1280 × 720 showing Classic](docs/images/screens/1280x720-classic.png)](docs/images/screens/1280x720-classic.png) | [![Landscape · 1280 × 720 showing Blockclock](docs/images/screens/1280x720-blockclock.png)](docs/images/screens/1280x720-blockclock.png) |
| **Settings** | **Alarm** |
| [![Landscape · 1280 × 720 showing Settings](docs/images/screens/1280x720-settings.png)](docs/images/screens/1280x720-settings.png) | [![Landscape · 1280 × 720 showing Alarm](docs/images/screens/1280x720-alarm.png)](docs/images/screens/1280x720-alarm.png) |

</details>

<details>
<summary>Landscape · 1280 × 800</summary>

| Classic | Blockclock |
| --- | --- |
| [![Landscape · 1280 × 800 showing Classic](docs/images/screens/1280x800-classic.png)](docs/images/screens/1280x800-classic.png) | [![Landscape · 1280 × 800 showing Blockclock](docs/images/screens/1280x800-blockclock.png)](docs/images/screens/1280x800-blockclock.png) |
| **Settings** | **Alarm** |
| [![Landscape · 1280 × 800 showing Settings](docs/images/screens/1280x800-settings.png)](docs/images/screens/1280x800-settings.png) | [![Landscape · 1280 × 800 showing Alarm](docs/images/screens/1280x800-alarm.png)](docs/images/screens/1280x800-alarm.png) |

</details>

<details>
<summary>Landscape · 1920 × 1080</summary>

| Classic | Blockclock |
| --- | --- |
| [![Landscape · 1920 × 1080 showing Classic](docs/images/screens/1920x1080-classic.png)](docs/images/screens/1920x1080-classic.png) | [![Landscape · 1920 × 1080 showing Blockclock](docs/images/screens/1920x1080-blockclock.png)](docs/images/screens/1920x1080-blockclock.png) |
| **Settings** | **Alarm** |
| [![Landscape · 1920 × 1080 showing Settings](docs/images/screens/1920x1080-settings.png)](docs/images/screens/1920x1080-settings.png) | [![Landscape · 1920 × 1080 showing Alarm](docs/images/screens/1920x1080-alarm.png)](docs/images/screens/1920x1080-alarm.png) |

</details>

## Piggy Clock on Nodie Orb

These renders show the 720 × 720 emulator screenshots on the 4-inch round display in the Nodie Orb ESP32-P4 enclosure. We haven’t tested the app on a physical Orb.

| Classic | Blockclock |
| --- | --- |
| [![Nodie Orb showing Classic](docs/images/nodie-orb/classic.png)](docs/images/nodie-orb/classic.png) | [![Nodie Orb showing Blockclock](docs/images/nodie-orb/blockclock.png)](docs/images/nodie-orb/blockclock.png) |
| **Settings** | **Alarm** |
| [![Nodie Orb showing Settings](docs/images/nodie-orb/settings.png)](docs/images/nodie-orb/settings.png) | [![Nodie Orb showing Alarm](docs/images/nodie-orb/alarm.png)](docs/images/nodie-orb/alarm.png) |

## Piglet preview

Daddy uses a 4.3-inch display. This preview shows how the clock could fit Piglet’s 2-inch display beside it. The compact 320 × 240 layout is a separate emulator prototype. It is not included in the MPK.

![Daddy and Piglet side by side with pink seven-segment clocks](docs/images/clock-family.png)

### Two faces on the 2-inch screen

Piglet keeps the alarm in the top right and the same four shortcuts along the bottom. The smaller clock omits seconds to leave room for the height and a 126 × 126 pixel grid. The live indicator sits between the height label and the next block number.

| Classic | Blockclock |
| --- | --- |
| ![Piglet Classic with pink hours and minutes](docs/images/piglet-classic.png) | ![Piglet Blockclock with a live indicator under the date](docs/images/piglet-blockclock.png) |
| **Dim mode** | **Seven-digit height test** |
| ![Dimmed Blockclock on the small screen](docs/images/piglet-dim.png) | ![Simulated height of one million with the next height aligned at the right](docs/images/piglet-million.png) |

![Daddy and Piglet showing Blockclock at the same scale](docs/images/blockclock-family.png)

<details>
<summary>See the 2-inch screen in the Piglet enclosure</summary>

| Classic | Blockclock | Setting the alarm |
| --- | --- | --- |
| ![Compact clock face](docs/images/piglet-clock.png) | ![Compact Blockclock](docs/images/piglet-block-render.png) | ![Alarm controls](docs/images/piglet-settings.png) |

</details>

**Alarm**, **Sound** and **Display** each have their own tab. Save and Cancel stay in the same place on all three.

![Piglet settings tabs for alarm time, sounds and volume, and display options](docs/images/piglet-tabs.png)

## Development

See [CONTRIBUTE.md](CONTRIBUTE.md) for builds and tests. Please follow [SECURITY.md](SECURITY.md) for private vulnerability reports.

The banner and wallet shortcut follow the design of [Lightning Piggy Mobile](https://github.com/LightningPiggy/lightning-piggy-mobile). The [wallet shortcut](docs/images/wallet.svg) uses the same [Lucide PiggyBank and Zap paths](https://github.com/LightningPiggy/lightning-piggy-mobile/blob/3bd210fc9cf70ff4372f88ad0777d79b4c739276/scripts/generate-app-icons.sh) as the mobile app, rendered in pink on a transparent background. The Daddy and Piglet renders use the enclosures from [Lightning Piggy Model](https://github.com/BenGWeeks/lightning-piggy-model) with emulator captures mapped onto the displays. See the [asset licence](docs/asset-licence.txt). The [Nodie Orb enclosure](docs/images/nodie-orb/LICENSE.txt) is © 2026 Ben Weeks, licensed under MIT. Screenshots show the app in the MicroPythonOS desktop emulator.
