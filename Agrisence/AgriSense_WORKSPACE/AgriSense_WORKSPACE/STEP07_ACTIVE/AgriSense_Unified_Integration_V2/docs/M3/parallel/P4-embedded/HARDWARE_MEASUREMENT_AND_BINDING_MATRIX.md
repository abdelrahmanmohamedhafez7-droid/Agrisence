# CP03 intended hardware and responsibility matrix
Architecture only; no verified as-built evidence. Exact intended boards are HW-620
ESP32-WROOM-32 DevKit V1 38-pin and HW-624 ESP32-CAM AI-Thinker + OV2640.
Owner reports wiring complete; that is OWNER_REPORTED, not commissioned or safe to energize.
Machine matrix has all26 exact IDs/names/quantities, limitations, accountable project,
configuration/evidence/calibration and failure contracts. ADD-01..10 are separately
unconfirmed; no purchase or substitution authorized. Passive hardware owner is an
engineering accountability assignment, not a claim it requires a firmware driver.

| ID | Exact inventory name | Quantity | Design owner | Interface |
|---|---|---:|---|---|
|HW-620|ESP32-WROOM-32 DevKit V1 38-pin|1|main_node|board HAL/config|
|HW-624|ESP32-CAM AI-Thinker + OV2640|1|camera_node|camera board HAL|
|HW-611|BME280 temperature/humidity/pressure sensor|1|main_node|I2C environmental driver candidate|
|HW-615|ZTS-3002 7-in-1 soil sensor, RS485|1|main_node|RS485 protocol driver; exact manual/register map unresolved|
|HW-616|BH1750 digital light intensity sensor (I2C)|1|main_node|I2C illuminance driver|
|HW-614|MQ-135 air quality sensor|1|main_node|ADC raw acquisition|
|HW-612|YF-S401 water flow sensor|1|main_node|pulse counter HAL|
|HW-613|Float switch (tank level)|2|main_node|two independent digital inputs; polarity unresolved|
|HW-617|R385 DC 12V pump|1|main_node|pump output interface via reviewed power stage|
|HW-619|5V single-channel relay module|1|main_node|relay switching HAL; inactive polarity unresolved|
|HW-623|SG90 micro servo motor|2|main_node|two independent PWM command interfaces; NOT position feedback|
|HW-618|MAX3485 RS485-TTL 3.3V interface module|1|main_node|RS485 transceiver interface candidate|
|HW-621|12V 5A power supply|1|main_node|passive mechanical/electrical accessory; no runtime firmware driver|
|HW-622|XL4015 DC-DC buck converter|2|main_node|passive mechanical/electrical accessory; no runtime firmware driver|
|HW-625|Red/green/yellow LED indicators|3|main_node|indicator output HAL|
|HW-626|Active 5V buzzer|1|main_node|nonblocking buzzer interface|
|HW-627|2N2222 NPN transistor|1|main_node|switching stage; electrical design unresolved|
|HW-628|FTDI USB-TTL adapter|1|camera_node|external programming accessory; no runtime driver|
|HW-629|220 Ω resistor|3|main_node|passive mechanical/electrical accessory; no runtime firmware driver|
|HW-630|1 kΩ resistor|1|main_node|passive mechanical/electrical accessory; no runtime firmware driver|
|HW-631|Jumper wires|1|main_node|passive mechanical/electrical accessory; no runtime firmware driver|
|HW-632|Breadboard|1|main_node|passive mechanical/electrical accessory; no runtime firmware driver|
|HW-633|6 mm ID hose|2|main_node|passive mechanical/electrical accessory; no runtime firmware driver|
|HW-634|Hose connectors|4|main_node|passive mechanical/electrical accessory; no runtime firmware driver|
|HW-635|IP65 enclosure|1|main_node|passive mechanical/electrical accessory; no runtime firmware driver|
|HW-636|Camera mount|1|camera_node|passive mechanical/electrical accessory; no runtime firmware driver|

No GPIO/register/scaling/power limit inferred. Shared supply/converters/connectors and
housing need main+camera review; nominal inventory names/ratings are NOT approved ratings.
Require actual schematic, pin map, load/ground/logic protection, feedback and test records
using AS_BUILT_AND_CALIBRATION_TEMPLATE.md before any physical acceptance.
