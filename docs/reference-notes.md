# Reference notes: what FlexiTac actually does

Facts only, each with its source. Design reasoning lives in [hardware-design.md](hardware-design.md).
Read against: paper arXiv 2604.28156v1, repo `FlexiTac/FlexiTac` @ `945d623`, hardware guide (March 2026). All read 2026-11-19.

Source tags: **[paper]** **[schematic]** (the two reading-board PDFs from the guide) **[BOM]** **[firmware]** (`32_16_fast.ino`) **[host]** (`fast_32_16.py`) **[guide]** **[repo]** (flexitac-gen) **[site]** (flexitac.github.io) **[derived]** (my arithmetic from the tagged facts).

## 1. Sensor pad

- Three-layer laminate: FPC, Velostat, FPC, sealed in laminating sheets. Under 1 mm thick. [paper §2.1]
- V2 pad: 12 x 32 taxels at 2 mm pitch, active area 24 x 64 mm. Top FPC has 12 vertical electrodes and a 12 pin gold finger, bottom FPC has 32 horizontal electrodes and a 32 pin gold finger. [paper §2.2, Fig. 2b, Fig. 3]
- Electrodes are exposed copper openings on the FPC. Slots between electrodes add compliance and concentrate pressure. A supporting beam and 0.2 mm polyimide stiffeners keep the bottom FPC from warping. [paper §2.2]
- **Stiffeners on the stock pad, measured from its Gerbers** (`Gerber_Bottom_FPC_2026-03-02.zip`, `Gerber_Top_FPC_2026-03-02.zip`, stiffener layers, read 2026-11-23) **[guide files]**: each FPC carries two polyimide stiffener layers, 0.1 mm and 0.2 mm. The 0.2 mm one is under the gold fingers (16.5 x 4.7 mm on the 32 pin tail, 6.5 x 10.7 mm on the 12 pin tail). The 0.1 mm one is in patches away from the contacts: on the bottom FPC four patches (two of about 4.4 x 16 mm and two larger, 12.4 x 11.4 and 20.1 x 14.8 mm), on the top FPC two (24.1 x 7.3 and 4.6 x 6.7 mm). The paper's figure labels these "Stiffness" at the places where the tail strips join the pad and at the contacts.
- **The stock bottom FPC brings its 32 lines out on two strips**, which merge into one 32 pin gold finger; the top FPC's 12 lines leave on a third strip. [paper Fig. 3b]
- Other shipped sizes: 32 x 32 mat (160 x 160 mm, so 5 mm pitch), 8 x 16, 16 x 16. [paper Fig. 2]
- Velostat and laminating sheets are cut on a Silhouette Cameo 5. [paper §2.1]
- Response is described as "approximately linear" under typical manipulation loads. No curve or numbers given. [paper §3.3]

## 2. Reading board, 32 x 16

- Parts: 1x Arduino Nano, 4x SN74HC595NSR, 1x CD74HC4067M96, 1 resistor, a 16 pin and a 32 pin 0.5 mm FFC connector. That is the whole BOM: **no decoupling capacitors**. [BOM] [schematic]
- Board is 56.8 x 39.9 mm. [paper Fig. 4c]
- **Drive side**: the four 595s are daisy-chained (Q'H to next SER), outputs SC1 to SC32 go to the 32 pin connector. SER is on D2, clock on D3. **RCLK is tied to SRCLK**, #OE is tied to GND, #SRCLR to VCC. [schematic] The firmware agrees: it only toggles a data pin and a clock pin, and clocks twice at the start of each row because the output latch lags the shift register by one clock. [firmware]
- **Sense side**: SR1 to SR16 from the 16 pin connector go into the 4067. Its common pin goes to A0. **One resistor R1 from that node to GND.** Select lines on D4 to D7, enable on D8. So only the selected sense line has a path to ground. The other 15 float. [schematic]
- **R1 value conflict**: both schematics draw it as 20k. Both BOMs list a 10k part (1206W4F1002T5E), and paper Fig. 4c labels it 10K. The BOM is what gets assembled, so 10k is the working assumption.
- Supply is the Nano's 5 V rail (net VCC to the +5V pin). [schematic]

## 3. Reading board, 32 x 32

- Same drive side. Sense side adds a second 4067. **Both mux commons are tied to the same A0 node and the same R1**, and the muxes are picked by separate enables on D8 and D9. Still one ADC channel. [schematic]
- Two 32 pin FFC connectors. [BOM]
- Labelled "develop purpose" in the guide. [guide]

## 4. Firmware scan

- Loop order: **mux outer, shift register inner**. For each of 16 sense lines: set the mux, then walk a single 1 bit across the 32 drive lines, one `analogRead` per step. So the mux switches 16 times per frame and the drive line changes 512 times. [firmware]
- ADC prescaler is set to /16. On a 16 MHz Nano that is a 1 MHz ADC clock and 13 µs per conversion. [firmware] [derived] (From memory, not checked: the ATmega328P datasheet asks for 50 to 200 kHz for full 10-bit accuracy, which would make this a trade of accuracy for speed.)
- Each 10-bit result is shifted right 2 and sent as one byte, inside the scan loop. [firmware]
- No explicit settle delay after a drive step or a mux switch. [firmware]
- Frame: `0xAA 0x55` then 512 bytes. No counter, timestamp or checksum, and the data is not escaped, so the header can appear inside a frame. [firmware]
- Serial at 2,000,000 baud. 514 bytes per frame at 200 kB/s caps the link at about 389 Hz. [firmware] [derived]
- Paper states 100 Hz. That is 10 ms / 512 = **19.5 µs per taxel**, of which 13 µs is the conversion and about 6.5 µs is loop and serial overhead. So the original is ADC-bound, not link-bound. [paper] [derived]

## 5. Host processing

- Baseline is the median of the first 30 frames. [host]
- Per frame: subtract baseline and a threshold of 15, clip to 0..100, then **divide by that frame's own max** (or by 60 when nothing is above threshold). An EMA with alpha 0.2 smooths the display. [host]
- Dividing by the frame max means the output is relative within a frame. Absolute force is lost.

## 6. Cost

- Complete unit about $30. FPC pair $3.55 at 30 units, $1.36 at 1000. Readout PCB $3.10 at 30, $2.61 at 1000, without the MCU. Arduino Nano about $25. [paper §2.4]
- The paper itself says the readout cost "could be further reduced by integrating the microcontroller" on the PCB, and that they kept the Nano for ease of assembly and debugging. [paper §2.4]

## 7. How they handle a hand

This matters because my target is a whole human hand. Three things exist, and none is a dense whole-hand system.

**a. Tactile glove, paper Fig. 1(vii).** A photo of a glove with meandering FPC traces across fingers and palm, with FFC cables going to one small reading board. That photo is all there is. The paper gives no taxel count, pitch, board type or frame rate for it, and the project site only shows the image. [paper] [site] Anything beyond "one glove, apparently one board" is a guess. The related prior work it cites is Murphy et al., "Fits like a flex-glove" (ref 24) and Sundaram et al., Nature 2019 (ref 25).

**b. Dexterous robot hands in the FlexiTac-Gen library (LEAP Hand, Unitree Dex3-1).** These are **fingertip-only** sensors, one per finger: [repo `web/library/entries.json`]

| Hand | Pitch | Grid | Taxels | Field |
|---|---|---|---|---|
| LEAP Hand | 2 mm | 13 x 6 | 74 | 11 x 25 mm |
| LEAP Hand | 1 mm | 25 x 13 | 315 | 12.5 x 24.5 mm |
| Unitree Dex3-1 | 2 mm | 13 x 8 | 82 | 15 x 25 mm |
| Unitree Dex3-1 | 1 mm | 26 x 15 | 332 | 14.5 x 25.5 mm |

The library's rule for which board reads a sensor is per sensor: 32 x 16 board if it fits, else 32 x 32 (`web/boards.js`). So the implied setup is one reading board and one Nano per fingertip. That is my inference from the rule, not something they state. DexFLEX (CoRL 2026) used a LEAP hand with a 10 x 6 array per fingertip. [site]

**c. Why more taxels is slower on their architecture.** One ADC reads one taxel at a time at about 19.5 µs each, so frame time grows linearly with cell count. [derived]

| Cells scanned | Frame time | Rate |
|---|---|---|
| 512 (32 x 16 board) | 10 ms | 100 Hz (paper) |
| 1,024 (32 x 32 board) | 20 ms | ~50 Hz (derived, not published) |
| 1,792 (my 32 x 56 whole-hand grid on the same scheme) | 35 ms | ~29 Hz (derived) |

So their two ways to cover a hand are: keep the taxel count low (fingertips only, or a sparse glove) or use one board per patch. Neither gives about 1,400 taxels at 100 Hz from one MCU.

## 8. Licence

FlexiTac hardware files, firmware and the generator are CC BY-NC 4.0, Columbia University. Non-commercial use, attribution required. [repo readme]

## 9. Things the sources do not say

- Velostat taxel resistance at rest and under load. Needed to pick the pulldown value.
- Measured crosstalk, noise, hysteresis or drift.
- Glove specs (see 7a).
- Frame rate of the 32 x 32 board.

## 8. FlexiTac on the SO-101 arm (LeFlexiTac)

Read 2026-11-23 from `https://tna001-ai.github.io/LeFlexiTac/docs.html` and `https://github.com/TNA001-AI/LeFlexiTac` **[site]**, and from flexitac-gen's library notice **[repo `web/library/NOTICE.md`]**. The project pages are thin, and parts of them are drawn by script and may not have been read.

- A separate project (Columbia University authors) that puts a FlexiTac pad on the LeRobot SO-101 gripper. It provides two printable parts: a remade moving jaw that holds the pad (`Moving_Jaw_08d.stl`) and a remade wrist roll (`Wrist_Roll_08c.stl`), both remodelled from SO-ARM100's Apache-2.0 parts. **[repo]** **[site]**
- The pages describe one pad, on the moving jaw. A holder for a second pad on the fixed jaw is not mentioned. **[site]**
- The driver "exposes a 12 x 32 tactile map" read at 2,000,000 baud, which matches the stock pad and the stock firmware. The reading board and microcontroller are not named. Software: PyFlexiTac (`pip install "flexitac[examples]"`) and a `lerobot_tactile` repository. **[site]**
- No bill of materials, no wiring details and no licence are stated. flexitac-gen records that the STL files are shared with the authors' permission and carry no licence. **[site]** **[repo]**

