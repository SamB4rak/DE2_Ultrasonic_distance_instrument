Ultrasonic distance instrument
==============================

A Raspberry Pi Pico W measures distance with two HC-SR04 ultrasonic sensors.
The nearer valid distance sets the colour of an RGB LED (the zone) and how
fast it flashes, and a relay clicks once per flash; an SH1106 OLED shows both
distances in metres. The device logs distance events (zone changes, visits
and a sample every minute) with times from NTP and uploads them to ThingSpeak
over Wi-Fi; a button switches it between RUN and OFF.

.. image:: img/ultrasonic_block_diagram.svg
   :alt: Block diagram: the Pico W with both sensors (5 V, Echo through a divider), the button, the RGB LED, the relay, the OLED and the Wi-Fi link to ThingSpeak and NTP
   :width: 100%

The program runs on MicroPython. This documentation is generated from the
docstrings of the modules in ``src/``.

.. toctree::
   :maxdepth: 1
   :caption: Program

   api/main
   api/tasks
   api/state

.. toctree::
   :maxdepth: 1
   :caption: Measuring and logic

   api/hcsr04
   api/logic

.. toctree::
   :maxdepth: 1
   :caption: LED, relay, display and button

   api/rgb_led
   api/relay
   api/display
   api/button

.. toctree::
   :maxdepth: 1
   :caption: Wi-Fi, clock and upload

   api/wifi
   api/timesync
   api/thingspeak

.. toctree::
   :maxdepth: 1
   :caption: Pins and settings

   api/board
   api/settings

Third-party code
----------------

``src/lib/sh1106.py`` is the MicroPython SH1106 OLED driver by Radomir
Dopieralski, Robert Hammelrath and Tim Weber
(https://github.com/robert-hh/SH1106, MIT licence). It is used unchanged and
is not documented here; ``display`` builds on it.

``config.py`` (Wi-Fi and ThingSpeak settings, written by each user from
``config_example.py``) is not part of the documentation.
