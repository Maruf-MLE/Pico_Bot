// =============================================================================
//  pico_test.ino  —  ESP32-S3 Pico Bot Hardware Test Sketch
//  Board : ESP32-S3 DevKitC-1 (N16R8)
//  Core  : Arduino-ESP32 v3.x
//
//  Hardware tested:
//    • SSD1306 128×64 OLED      — I2C (GPIO8 SDA, GPIO9 SCL)
//    • TTP223 touch sensor       — GPIO7  (tap + 3-second hold detect)
//    • Push button               — GPIO21 (active-LOW, pull-up)
//    • INMP441 I2S microphone    — I2S0 RX (GPIO4 SCK, GPIO5 WS, GPIO6 SD)
//    • MAX98357A I2S amplifier   — I2S1 TX (GPIO15 BCK, GPIO16 WS, GPIO17 DIN)
//
//  Required libraries (install via Arduino Library Manager):
//    • Adafruit SSD1306  (+ Adafruit GFX)
//    • ESP32 Arduino core >= 3.0.0  (includes driver/i2s.h)
// =============================================================================

#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <driver/i2s_std.h>   // ESP32-S3 Arduino-ESP32 v3 I2S API

#include "pin_config.h"

// ── OLED display instance ────────────────────────────────────────────────────
Adafruit_SSD1306 display(OLED_WIDTH, OLED_HEIGHT, &Wire, -1);

// ── I2S handles (ESP-IDF style, exposed via Arduino-ESP32 v3) ───────────────
static i2s_chan_handle_t rx_handle = nullptr;  // microphone
static i2s_chan_handle_t tx_handle = nullptr;  // speaker

// ── Audio recording buffer (stored in PSRAM if available) ───────────────────
static int16_t* rec_buf = nullptr;
static size_t   rec_samples = 0;  // how many samples actually captured

// ── Touch / button state ─────────────────────────────────────────────────────
static bool     touch_prev      = false;
static uint32_t touch_press_ms  = 0;
static bool     hold_fired      = false;   // so hold event fires only once

static bool     btn_prev        = false;   // for edge detection

// =============================================================================
//  Face expressions
// =============================================================================
enum FaceState { FACE_IDLE, FACE_TAP, FACE_HOLD, FACE_RECORDING, FACE_PLAYING, FACE_BTN };

void drawFace(FaceState state) {
    display.clearDisplay();

    // ── Eyes ─────────────────────────────────────────────────────────────────
    if (state == FACE_RECORDING) {
        // wide eyes while recording
        display.drawCircle(38, 28, 12, SSD1306_WHITE);
        display.drawCircle(90, 28, 12, SSD1306_WHITE);
        display.fillCircle(38, 28, 5, SSD1306_WHITE);
        display.fillCircle(90, 28, 5, SSD1306_WHITE);
    } else if (state == FACE_HOLD) {
        // squinting / annoyed eyes
        display.fillRect(26, 24, 24, 6, SSD1306_WHITE);
        display.fillRect(78, 24, 24, 6, SSD1306_WHITE);
    } else if (state == FACE_PLAYING) {
        // happy half-circles (closed eyes)
        display.drawFastHLine(26, 28, 24, SSD1306_WHITE);
        display.drawFastHLine(78, 28, 24, SSD1306_WHITE);
        for (int x = 0; x <= 12; x++) {
            int y = (int)sqrt((float)(12 * 12 - x * x));
            display.drawPixel(38 - x, 28 - y, SSD1306_WHITE);
            display.drawPixel(38 + x, 28 - y, SSD1306_WHITE);
            display.drawPixel(90 - x, 28 - y, SSD1306_WHITE);
            display.drawPixel(90 + x, 28 - y, SSD1306_WHITE);
        }
    } else {
        // normal round eyes
        display.drawCircle(38, 28, 10, SSD1306_WHITE);
        display.drawCircle(90, 28, 10, SSD1306_WHITE);
        display.fillCircle(40, 28,  4, SSD1306_WHITE);
        display.fillCircle(92, 28,  4, SSD1306_WHITE);
    }

    // ── Mouth ─────────────────────────────────────────────────────────────────
    if (state == FACE_IDLE || state == FACE_BTN) {
        // neutral / slight smile
        display.drawFastHLine(44, 50, 40, SSD1306_WHITE);
        display.drawPixel(44, 49, SSD1306_WHITE);
        display.drawPixel(83, 49, SSD1306_WHITE);
    } else if (state == FACE_TAP) {
        // "O" mouth — surprised
        display.drawCircle(64, 50, 7, SSD1306_WHITE);
    } else if (state == FACE_RECORDING) {
        // open mouth / pulsing
        display.fillRoundRect(48, 46, 32, 12, 4, SSD1306_WHITE);
    } else if (state == FACE_PLAYING) {
        // big smile
        for (int x = -18; x <= 18; x++) {
            int y = (x * x) / 12;
            if (y < 14) display.drawPixel(64 + x, 48 + y, SSD1306_WHITE);
        }
    } else if (state == FACE_HOLD) {
        // flat / serious mouth
        display.drawFastHLine(44, 51, 40, SSD1306_WHITE);
    }

    // ── Status label ──────────────────────────────────────────────────────────
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    display.setCursor(0, 56);
    switch (state) {
        case FACE_IDLE:       display.print("idle");       break;
        case FACE_TAP:        display.print("tap!");       break;
        case FACE_HOLD:       display.print("hold!");      break;
        case FACE_RECORDING:  display.print("recording");  break;
        case FACE_PLAYING:    display.print("playing");    break;
        case FACE_BTN:        display.print("button!");    break;
    }

    display.display();
}

// =============================================================================
//  I2S helpers
// =============================================================================
static void i2s_rx_init() {
    i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    i2s_new_channel(&chan_cfg, nullptr, &rx_handle);

    i2s_std_config_t std_cfg = {
        .clk_cfg  = I2S_STD_CLK_DEFAULT_CONFIG(SAMPLE_RATE),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT,
                                                         I2S_SLOT_MODE_MONO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = (gpio_num_t)PIN_MIC_SCK,
            .ws   = (gpio_num_t)PIN_MIC_WS,
            .dout = I2S_GPIO_UNUSED,
            .din  = (gpio_num_t)PIN_MIC_SD,
            .invert_flags = { .mclk_inv = false, .bclk_inv = false, .ws_inv = false },
        },
    };
    i2s_channel_init_std_mode(rx_handle, &std_cfg);
}

static void i2s_tx_init() {
    i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER);
    i2s_new_channel(&chan_cfg, &tx_handle, nullptr);

    i2s_std_config_t std_cfg = {
        .clk_cfg  = I2S_STD_CLK_DEFAULT_CONFIG(SAMPLE_RATE),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT,
                                                         I2S_SLOT_MODE_MONO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = (gpio_num_t)PIN_SPK_BCK,
            .ws   = (gpio_num_t)PIN_SPK_WS,
            .dout = (gpio_num_t)PIN_SPK_DIN,
            .din  = I2S_GPIO_UNUSED,
            .invert_flags = { .mclk_inv = false, .bclk_inv = false, .ws_inv = false },
        },
    };
    i2s_channel_init_std_mode(tx_handle, &std_cfg);
}

// =============================================================================
//  Record  — reads REC_BUF_SAMPLES samples from INMP441 into rec_buf
// =============================================================================
static void do_record() {
    Serial.println("[REC] Starting...");
    drawFace(FACE_RECORDING);

    i2s_channel_enable(rx_handle);

    const size_t chunk = 512;                   // samples per read
    int16_t tmp[chunk];
    rec_samples = 0;

    while (rec_samples < REC_BUF_SAMPLES) {
        size_t bytes_read = 0;
        size_t to_read = min((size_t)chunk, REC_BUF_SAMPLES - rec_samples) * sizeof(int16_t);
        esp_err_t err = i2s_channel_read(rx_handle, tmp, to_read, &bytes_read, pdMS_TO_TICKS(200));
        if (err == ESP_OK && bytes_read > 0) {
            size_t got = bytes_read / sizeof(int16_t);
            memcpy(rec_buf + rec_samples, tmp, got * sizeof(int16_t));
            rec_samples += got;
        }
    }

    i2s_channel_disable(rx_handle);
    Serial.printf("[REC] Done — %u samples captured\n", (unsigned)rec_samples);
}

// =============================================================================
//  Playback  — writes rec_buf back through MAX98357A
// =============================================================================
static void do_playback() {
    if (rec_samples == 0) {
        Serial.println("[PLAY] No recording to play.");
        return;
    }
    Serial.println("[PLAY] Starting...");
    drawFace(FACE_PLAYING);

    i2s_channel_enable(tx_handle);

    size_t offset = 0;
    while (offset < rec_samples) {
        size_t chunk = min((size_t)512, rec_samples - offset);
        size_t bytes_written = 0;
        i2s_channel_write(tx_handle,
                          rec_buf + offset,
                          chunk * sizeof(int16_t),
                          &bytes_written,
                          pdMS_TO_TICKS(200));
        offset += bytes_written / sizeof(int16_t);
    }
    // Flush silence to clear DMA buffer
    int16_t silence[64] = {0};
    size_t bw = 0;
    i2s_channel_write(tx_handle, silence, sizeof(silence), &bw, pdMS_TO_TICKS(50));

    i2s_channel_disable(tx_handle);
    Serial.println("[PLAY] Done.");
}

// =============================================================================
//  setup()
// =============================================================================
void setup() {
    Serial.begin(115200);
    delay(400);
    Serial.println("\n[BOOT] Pico Bot test sketch");

    // ── GPIO ──────────────────────────────────────────────────────────────────
    pinMode(PIN_TOUCH,  INPUT);
    pinMode(PIN_BUTTON, INPUT_PULLUP);

    // ── I2C + OLED ────────────────────────────────────────────────────────────
    Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
    if (!display.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR)) {
        Serial.println("[ERR] OLED not found! Check I2C wiring.");
        while (true) { delay(1000); }
    }
    display.setTextColor(SSD1306_WHITE);
    drawFace(FACE_IDLE);
    Serial.println("[OK] OLED ready");

    // ── I2S ───────────────────────────────────────────────────────────────────
    i2s_rx_init();
    i2s_tx_init();
    Serial.println("[OK] I2S ready");

    // ── Recording buffer (try PSRAM first, fall back to heap) ─────────────────
    if (psramFound()) {
        rec_buf = (int16_t*)ps_malloc(REC_BUF_BYTES);
        Serial.println("[OK] Recording buffer in PSRAM");
    } else {
        rec_buf = (int16_t*)malloc(REC_BUF_BYTES);
        Serial.println("[WARN] PSRAM not found — recording buffer in heap");
    }
    if (!rec_buf) {
        Serial.println("[ERR] Failed to allocate recording buffer!");
        while (true) { delay(1000); }
    }
    memset(rec_buf, 0, REC_BUF_BYTES);

    Serial.println("[BOOT] Ready. Touch to record; button prints status.");
}

// =============================================================================
//  loop()
// =============================================================================
void loop() {
    uint32_t now = millis();

    // ── TTP223 touch state machine ───────────────────────────────────────────
    bool touch_now = (digitalRead(PIN_TOUCH) == HIGH);

    if (touch_now && !touch_prev) {
        // Falling edge — press started
        touch_press_ms = now;
        hold_fired     = false;
        delay(DEBOUNCE_MS);
    }

    if (touch_now && !hold_fired) {
        if ((now - touch_press_ms) >= TOUCH_HOLD_MS) {
            // ── HOLD event ──────────────────────────────────────────────────
            hold_fired = true;
            Serial.println("[EVENT] Touch HOLD (3s)");
            drawFace(FACE_HOLD);
            delay(800);
            // Hold action: record then play
            do_record();
            do_playback();
            drawFace(FACE_IDLE);
        }
    }

    if (!touch_now && touch_prev) {
        // Rising edge — released
        uint32_t held_ms = now - touch_press_ms;
        if (!hold_fired && held_ms >= DEBOUNCE_MS && held_ms < TOUCH_HOLD_MS) {
            // ── TAP event ──────────────────────────────────────────────────
            Serial.printf("[EVENT] Touch TAP (%u ms)\n", (unsigned)held_ms);
            drawFace(FACE_TAP);
            delay(600);
            drawFace(FACE_IDLE);
        }
    }

    touch_prev = touch_now;

    // ── Push button (active-LOW) ─────────────────────────────────────────────
    bool btn_now = (digitalRead(PIN_BUTTON) == LOW);
    if (btn_now && !btn_prev) {
        delay(DEBOUNCE_MS);
        if (digitalRead(PIN_BUTTON) == LOW) {
            Serial.println("[EVENT] Button pressed");
            drawFace(FACE_BTN);
            // Button action: play back last recording
            do_playback();
            drawFace(FACE_IDLE);
        }
    }
    btn_prev = btn_now;

    delay(10);  // small yield — keeps loop ~100 Hz
}
