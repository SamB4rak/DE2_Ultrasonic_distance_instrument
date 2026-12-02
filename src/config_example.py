"""Template for config.py, the file with your Wi-Fi and ThingSpeak details.

Copy it to src/config.py and fill in your own values. config.py stays out of
git; tools/deploy.py copies it to the Pico.

Part of the BPC-DE2 ultrasonic distance instrument (S. Barák, D. Blumaier, S. Breza, D. Bureš), 2026.
"""

WIFI_SSID = "your-2.4GHz-hotspot"
WIFI_PASSWORD = "your-hotspot-password"
THINGSPEAK_WRITE_KEY = "your-write-api-key"
THINGSPEAK_CHANNEL_ID = "your-channel-id"   # not secret, but everyone has their own
