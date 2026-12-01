#pragma once
// =============================================================================
//  pin_config.h  —  ESP32-S3 DevKitC-1 (N16R8) Hardware Pin Definitions
//  Board: esp32s3dev  |  Variant: ESP32-S3 DevKitC-1
// =============================================================================
//
//  SAFE PINS USED (all tested safe on ESP32-S3 DevKitC-1 N16R8)
//  ─────────────────────────────────────────────────────────────
//  GPIO 4,5,6,7,8,9,15,16,17,21  — no strapping, no USB, no flash/PSRAM conflict
//
//  PINS TO AVOID — DO NOT USE IN APPLICATION CODE
//  ───────────────────────────────────────────────
//  GPIO 26–32  : SPI0/SPI1 flash interface (internally bonded, NOT on headers)
//  GPIO 33–37  : Octal PSRAM data lines on N16R8 (internally bonded, NOT on headers)
//  GPIO 45     : VDD_SPI strapping — drives low = corrupts flash voltage domain
//  GPIO 19,20  : USB D−/D+ PHY — parasite pull resistors break most uses;
//                only safe if USB is explicitly disabled in firmware
//  GPIO 43,44  : UART0 TX/RX → USB-to-UART bridge (Serial monitor)
//  GPIO 38     : Onboard RGB LED (WS2812B) — free only if LED not used
//  GPIO 0      : Boot strapping (LOW at reset = download mode); boot button
//  GPIO 3      : JTAG-enable strapping — float may randomise JTAG at reset
//  GPIO 46     : ROM log strapping — pull-up recommended if used
// =============================================================================

// ── I2C (SSD1306 OLED, 0x3C) ────────────────────────────────────────────────
#define PIN_I2C_SDA   8   // GPIO8  — I2C0 SDA  (add 4.7kΩ pull-up to 3.3V)
#define PIN_I2C_SCL   9   // GPIO9  — I2C0 SCL  (add 4.7kΩ pull-up to 3.3V)

// ── I2S0 — INMP441 Microphone (RX / Receive) ────────────────────────────────
//  INMP441 wiring: VDD→3.3V, GND→GND, L/R→GND (left channel / mono)
#define PIN_MIC_SCK   4   // GPIO4  — I2S BCLK  (bit clock)
#define PIN_MIC_WS    5   // GPIO5  — I2S WS/LR (word select / left-right)
#define PIN_MIC_SD    6   // GPIO6  — I2S SD    (serial data from mic)

// ── I2S1 — MAX98357A Speaker Amplifier (TX / Transmit) ──────────────────────
//  MAX98357A wiring: VIN→5V, GND→GND, SD_MODE→leave floating or pull HIGH
#define PIN_SPK_BCK   15  // GPIO15 — I2S BCLK  (bit clock)
#define PIN_SPK_WS    16  // GPIO16 — I2S LRC   (left-right / word select)
#define PIN_SPK_DIN   17  // GPIO17 — I2S DIN   (data into amplifier)

// ── TTP223 Capacitive Touch Sensor ──────────────────────────────────────────
//  TTP223 wiring: VCC→3.3V, GND→GND, OUT→GPIO7
//  Module output: HIGH = touched, LOW = not touched (default mode A)
#define PIN_TOUCH     7   // GPIO7  — digital input (no pull needed; sensor output is push-pull)

// ── Push Button ─────────────────────────────────────────────────────────────
//  Wiring: button between GPIO21 and GND; INPUT_PULLUP mode — LOW = pressed
#define PIN_BUTTON    21  // GPIO21 — digital input with internal pull-up

// ── I2C / OLED settings ─────────────────────────────────────────────────────
#define OLED_WIDTH    128
#define OLED_HEIGHT   64
#define OLED_ADDR     0x3C

// ── Audio settings ──────────────────────────────────────────────────────────
#define SAMPLE_RATE   16000  // Hz  — 16 kHz is standard for voice
#define SAMPLE_BITS   16     // bits per sample
#define I2S_CHANNELS  1      // mono

// Recording buffer: 3 seconds maximum
#define REC_SECONDS   3
#define REC_BUF_SAMPLES  (SAMPLE_RATE * REC_SECONDS)          // 48000 samples
#define REC_BUF_BYTES    (REC_BUF_SAMPLES * (SAMPLE_BITS / 8)) // 96000 bytes

// ── Touch timing ────────────────────────────────────────────────────────────
#define TOUCH_HOLD_MS    3000  // milliseconds for "long hold" detection
#define DEBOUNCE_MS      50    // debounce for touch and button
