# Pi setup

Sets up the Raspberry Pi 5 to run Kismet (WiFi/BLE) and rtl_433 (TPMS), plus the
`collector` script that ships normalized events to the ingest API.

## 1. Flash the OS

- Use **Raspberry Pi Imager** to flash **Raspberry Pi OS Lite (64-bit)** to the SD card.
  Lite is fine — there's no need for a desktop environment on a headless sensor.
- In the Imager's advanced options (gear icon / ctrl+shift+x) before writing:
  - Set hostname (e.g. `beacond`)
  - Enable SSH, set a password or paste your public key
  - Set locale/timezone
  - Optionally pre-configure WiFi if you need the Pi's onboard WiFi for management
    access (the Alfa adapter is dedicated to monitor-mode capture and shouldn't be
    used for the Pi's own network connection)
- Boot the Pi with the PoE+ HAT attached, connect the Ethernet cable, and SSH in:

  ```bash
  ssh jorda@beacond.local
  ```

## 2. Base system updates

```bash
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y git python3-pip python3-venv build-essential cmake libusb-1.0-0-dev
sudo reboot
```

## 3. Install Kismet

Kismet's apt repo is the recommended install path (building from source is slower
and not necessary on a Pi 5):

```bash
wget -O - https://www.kismetwireless.net/repos/kismet-release.gpg.key | sudo gpg --dearmor -o /usr/share/keyrings/kismet-archive-keyring.gpg
echo 'deb [signed-by=/usr/share/keyrings/kismet-archive-keyring.gpg] https://www.kismetwireless.net/repos/apt/release/bookworm bookworm main' | sudo tee /etc/apt/sources.list.d/kismet.list
sudo apt update
sudo apt install -y kismet
```

Add your user to the `kismet` group so it can run without full root:

```bash
sudo usermod -aG kismet $USER
newgrp kismet
```

### Configure Kismet

Edit `/etc/kismet/kismet_site.conf` (create it if it doesn't exist) and set a REST
API username/password — the collector script authenticates against this:

```ini
httpd_username=beacond
httpd_password=<generate a strong password>
```

Tell Kismet which interface to use for WiFi capture. Find the Alfa adapter's
interface name first:

```bash
ip link show
# look for something like wlan1 -- confirm it's the Alfa, not the Pi's onboard wlan0
```

Add to `/etc/kismet/kismet_site.conf`:

```ini
source=wlan1:name=alfa_wifi,type=linuxwifi
```

BLE capture uses the Pi's onboard Bluetooth radio via Kismet's `linuxbluetooth`
datasource — no extra hardware needed:

```ini
source=hci0:name=onboard_ble,type=linuxbluetooth
```

Start Kismet as a service so it survives reboots:

```bash
sudo systemctl enable kismet
sudo systemctl start kismet
sudo systemctl status kismet
```

Verify the REST API responds:

```bash
curl -u beacond:<password> http://localhost:2501/system/status.json
```

**Note:** the exact Kismet JSON field names used in `collector/normalize.py`
(`kismet.device.base.macaddr`, etc.) were written from Kismet's documented schema,
not verified against a live instance. Once Kismet is running, pull a sample and
diff it against what `normalize.py` expects:

```bash
curl -u beacond:<password> http://localhost:2501/devices/views/all/devices.json | python3 -m json.tool | less
```

Adjust `collector/normalize.py`'s field names if they've drifted.

## 4. Install rtl_433

```bash
sudo apt install -y rtl-433
```

The RTL-SDR dongle needs its default DVB-T kernel driver blacklisted so
`rtl_433` can claim the device:

```bash
echo 'blacklist dvb_usb_rtl28xxu' | sudo tee /etc/modprobe.d/blacklist-rtlsdr.conf
sudo reboot
```

After reboot, confirm the dongle is detected:

```bash
rtl_test -t
```

Test a TPMS capture (assumes a vehicle with TPMS is nearby broadcasting on
315MHz for North American vehicles, 433MHz for most European ones):

```bash
rtl_433 -f 315M -F json
```

Leave this running for a minute while a car with TPMS is within range/passing by
to confirm you see decoded JSON lines.

## 5. Set up the collector

```bash
cd ~
git clone https://github.com/jpol34/beacond.git
cd beacond/collector
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Create `.env` in `collector/`:

```
INGEST_API_URL=https://api.beacond.com
INGEST_COLLECTOR_KEY=<the write-only collector key set on the Railway ingest-api service -- NOT the admin INGEST_API_KEY, which can also read data back>
KISMET_URL=http://localhost:2501
KISMET_USER=beacond
KISMET_PASS=<same password set in kismet_site.conf>
```

Do a manual dry run first:

```bash
python3 main.py --live
```

Ctrl+C to stop once you've confirmed no errors and events are showing up via
`curl https://api.beacond.com/sightings -H "x-api-key: ..."`.

## 6. Run the collector as a systemd service

Create `/etc/systemd/system/beacond-collector.service`:

```ini
[Unit]
Description=beacond collector
After=network-online.target kismet.service
Wants=network-online.target

[Service]
Type=simple
User=jorda
WorkingDirectory=/home/jorda/beacond/collector
EnvironmentFile=/home/jorda/beacond/collector/.env
ExecStart=/home/jorda/beacond/collector/venv/bin/python3 main.py --live
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now beacond-collector
sudo systemctl status beacond-collector
journalctl -u beacond-collector -f
```

## 7. Mount and power

- Mount outdoors per the earlier plan (PoE-powered, ~15 yards from the street).
- Confirm the PoE injector is between the Pi's PoE+ HAT and your existing
  Ethernet run back to the router/switch.
- Once mounted, re-verify the Alfa adapter and RTL-SDR dongle are still seated
  and recognized (`ip link show`, `rtl_test -t`) before closing everything up.
