# Security policy

## Report a vulnerability

Use [GitHub private vulnerability reporting](https://github.com/LightningPiggy/lightning-piggy-clock/security/advisories/new). Please keep security details out of public issues and pull requests while maintainers investigate.

Include the app version, MicroPythonOS version, board model, impact and steps to reproduce with synthetic data. Remove credentials, wallet connection strings, QR codes, network names, device identifiers, private links and personal details from attachments and logs.

Maintainers can follow up in the private advisory to confirm the issue, test a fix and coordinate disclosure. Please check the [latest release](https://github.com/LightningPiggy/lightning-piggy-clock/releases/latest) when reporting the affected versions.

## Data on the device

The clock saves display preferences, alarm settings and the last alarm event in MicroPythonOS preferences. Wi-Fi time zones optionally save a hash of the network name. Common names can be guessed from hashes, so treat preference files as private. Save **System** or a fixed city to clear the saved link.

The clock uses the system time. It does not send network names to a location service. Its wallet shortcut launches a separate app. The clock requires no wallet credentials and reads only the selected sound file for audio playback.

## Optional Bitcoin data

Classic is the default. Selecting Blockclock starts a TLS connection to mempool.space for public block heights and projected block summaries. The service can see your IP address. The requests contain no wallet addresses, account identifiers or Wi-Fi names. The client verifies the server certificate using the bundled Sectigo R46 root. A change to the server’s certificate chain may require an app update.

Switch back to Classic or leave the clock to stop the feed. The figures are third-party estimates for display. Verify payments independently in your wallet.

## Downloads

Use the release linked from this repository. Compare the package against the published SHA-256 checksum before installing. The checksum helps detect an incomplete or changed download. Only install software from a source you trust.
