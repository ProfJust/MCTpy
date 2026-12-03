# Alvik Debug

## English

1. Use a standard Windows installation of Python 3.10 or later with Tcl/Tk. All desktop code runs with the Python standard library.
2. Switch on the Alvik, connect it with a USB data cable, and close Arduino Lab or other serial monitors. Keep attached servo horns clear. The Arduino Alvik library centers both servo outputs at 90° during initialization.
3. Keep the launcher beside the `app` folder. Double-click `Run-Alvik-Debug.cmd`, then click **Connect**. **Automatic** selects a single detected Arduino Nano ESP32. With multiple boards or a different USB ID, select or type the COM port. Choose **Deutsch** to switch languages.

The **Alvik** tab shows the battery level, onboard sensors, wheel encoders and odometry. The distance fan uses the sensor’s 60° horizontal field of view, with five rays representing the reported sectors. The outer arc shows the current distance scale in mm. The top-down acceleration gauge uses +X for a right tilt and +Y for a forward tilt, with the original Z reading on the vertical bar. The gauge uses ±1 g as the visual range. **Raw accel.** shows the values as reported by the Alvik API. The gyroscope chart shows five seconds of angular velocity. The touch display follows the robot’s button layout and fills active buttons green.

In **Wheels**, lift both wheels before enabling tests. Each slider acts immediately. Slide up for forward, down for reverse, or back to zero to stop that wheel. **Limit to 10 s** is on by default. Clear it before moving a slider for an unlimited run. The timer starts with the first nonzero speed command. Moving a slider during the run keeps the same timer. Returning both sliders to zero ends the run.

**Stop** and **Esc** center both sliders and leave wheel tests enabled. Turning off **Enable wheel tests** stops both wheels and locks the sliders. After a timer stop or the Alvik’s **Cancel** button, enable wheel tests again to start a new run. The Alvik commands zero speed if it stops receiving updates for about 1.2 seconds. Measured speeds are in RPM.

**Lifted (proximity)** shows the carrier firmware’s reading from the underside APDS9960 sensor. Try holding the Alvik level and clear of the bench with the wheel tests disabled. The **Shaken** reading comes separately from the IMU. [Carrier firmware source](https://github.com/arduino-libraries/Arduino_AlvikCarrier/blob/main/src/Arduino_AlvikCarrier.cpp#L974-L981)

Under **Onboard RGB LEDs**, switch the red, green and blue channels on or off independently for each LED. The footer shows the installed MicroPython runtime, Alvik API and carrier firmware versions. If connected, **Alvik firmware updater** asks for confirmation, then releases the USB port before opening Arduino’s updater in the browser.

On the **Accessories** tab, enable servo tests, choose a target between 0° and 180° for servo A or B, and click **Apply** to move that output. **Sweep** commands 80°, 90°, then 100° and returns to 90°. **Commanded A / B** shows the last angles sent to the outputs. The **I²C Grove distance sensor VL53L0X** section has its own readout and switch.

The app expects the Alvik’s MicroPython firmware and Arduino Alvik library to be installed on the board. Connecting interrupts the running program and soft-resets the interpreter. Diagnostics run in RAM and leave the board’s files and firmware in place. Power-cycle the board to restart its normal startup program.

## Deutsch

1. Eine reguläre Windows-Installation von Python 3.10 oder neuer mit Tcl/Tk verwenden. Auf dem PC genügt die Python-Standardbibliothek.
2. Den Alvik einschalten, per USB-Datenkabel verbinden und Arduino Lab sowie andere serielle Programme schließen. Montierte Servohörner freihalten. Beim Initialisieren stellt die Arduino-Alvik-Bibliothek beide Servoausgänge auf 90°.
3. Die Startdatei neben dem Ordner `app` belassen. `Run-Alvik-Debug.cmd` per Doppelklick öffnen und **Verbinden** wählen. **Automatisch** wählt einen einzelnen erkannten Arduino Nano ESP32. Bei mehreren Boards oder einer anderen USB-ID den COM-Port auswählen oder eingeben. Die Sprache über **Deutsch** umstellen.

Der Reiter **Alvik** zeigt Akkustand, interne Sensoren, Radencoder und Odometrie. Der Abstandsfächer stellt die fünf vorderen Messzonen im horizontalen Sichtfeld von 60° dar. Der äußere Bogen zeigt die aktuelle Skala in mm. In der Beschleunigungsanzeige steht +X für eine Neigung nach rechts und +Y für eine Neigung nach vorn. Der senkrechte Balken zeigt den ursprünglichen Z-Wert. Der Anzeigebereich beträgt ±1 g. Die Beschleunigungs-Rohwerte stammen direkt aus der Alvik-API. Das Gyroskopdiagramm zeigt die Winkelgeschwindigkeit der letzten fünf Sekunden. Die Tasten sind wie am Alvik angeordnet und leuchten bei Berührung grün.

Unter **Räder** vor dem Freigeben der Tests beide Räder anheben. Beide Regler wirken sofort. Nach oben für Vorwärtsfahrt, nach unten für Rückwärtsfahrt und auf null zum Stoppen des jeweiligen Rads schieben. **Auf 10 s begrenzen** ist standardmäßig aktiv. Für einen Dauerlauf die Begrenzung vor dem Start abwählen. Die 10 Sekunden beginnen mit dem ersten Drehzahlsollwert ungleich null. Regleränderungen starten die Zeit nicht neu. Stehen beide Regler auf null, endet der Lauf.

**Stopp** und **Esc** setzen beide Regler auf null. Die Radtests bleiben freigegeben. Das Abwählen von **Radtests freigeben** stoppt beide Räder und sperrt die Regler. Nach einem Zeitablauf oder einem Abbruch am Alvik die Radtests für einen neuen Lauf erneut freigeben. Bleiben die Aktualisierungen der App etwa 1,2 Sekunden lang aus, setzt der Alvik die Drehzahl auf null. Die gemessenen Raddrehzahlen stehen in U/min.

**Angehoben (Näherung)** zeigt den Status, den die Träger-Firmware über den APDS9960 an der Unterseite ermittelt. Zum Prüfen bei gesperrten Radtests den Alvik waagerecht mit Abstand zur Arbeitsfläche halten. **Geschüttelt** stammt separat von der IMU. [Quellcode der Träger-Firmware](https://github.com/arduino-libraries/Arduino_AlvikCarrier/blob/main/src/Arduino_AlvikCarrier.cpp#L974-L981)

Unter **Interne RGB-LEDs** die roten, grünen und blauen Kanäle je LED einzeln ein- oder ausschalten. Die Statusleiste zeigt die installierten Versionen von MicroPython, Alvik-API und Träger-Firmware. Bei bestehender Verbindung fragt der **Alvik-Firmware-Updater** nach einer Bestätigung. Danach gibt Alvik Debug den USB-Port frei und öffnet Arduinos Aktualisierungsseite im Browser.

Im Reiter **Zubehör** die Servotests freigeben, für Servo A oder B einen Winkel zwischen 0° und 180° einstellen und **Anfahren** wählen. **Schwenken** fährt 80°, 90° und 100° an und kehrt zu 90° zurück. **Sollwinkel A / B** zeigt die zuletzt an die Ausgänge gesendeten Winkel an. Der **I²C-Grove-Abstandssensor VL53L0X** hat eine eigene Anzeige und einen eigenen Schalter.

Auf dem Alvik müssen die MicroPython-Firmware und die Arduino-Alvik-Bibliothek vorhanden sein. Beim Verbinden wird das laufende Programm unterbrochen und der Interpreter neu gestartet. Die Diagnose läuft im Arbeitsspeicher. Dateien und Firmware auf dem Alvik bleiben erhalten. Um das normale Startprogramm wieder zu starten, den Alvik aus- und wieder einschalten.

## License / Lizenz

[MIT license](LICENSE)
