// MiSTer Monitor
// Copyright (C) 2025-2026 chipster6502
// SPDX-License-Identifier: GPL-3.0-or-later

// ============================================================================
//  Compatibility layer for the M5Stack Core Basic (gen.1) + M5GO Bottom
//
//  This header lets the MiSTer Monitor sketch compile and run on the classic
//  M5Stack Core with no changes to the drawing logic.
//
//  Pinout reference (M5Stack Core Basic gen.1, ESP32-D0WDQ6):
//    TFT (VSPI):  SCK=18  MOSI=23  MISO=19  DC=27  CS=14  RST=33  BL=32
//    SD  (VSPI, shared with TFT): SCK=18 MOSI=23 MISO=19 CS=4
//    Buttons:     A=GPIO39  B=GPIO38  C=GPIO37      (active low)
//    M5GO Bottom: 10x SK6812 RGB LEDs on GPIO15, speaker on GPIO25
//    Panel:       ILI9342C 320x240 (landscape at rotation 0)
//
//  The upstream sketch is written for a touch panel. This board has no touch
//  controller, so Board.update() turns short and long presses of A/B/C into
//  synthetic touch edges through a mapper installed by the sketch. The rest of
//  the sketch keeps using the existing TouchDetail API.
// ============================================================================

#pragma once

#include <LovyanGFX.hpp>
#include <Arduino.h>
#include <Adafruit_NeoPixel.h>
#include <driver/gpio.h>
#include <esp_timer.h>
#include <esp32-hal-ledc.h>
#include <math.h>

// ---------- LovyanGFX panel class for the M5Stack Core ----------------------
//
// M5Stack Core shipped with IPS and non-IPS ILI9342C batches. The panel type
// is sampled on the reset line after a low pulse, exactly like M5GFX's
// Panel_M5Stack: the sampled level sets the inversion flag.

class Panel_M5StackCore : public lgfx::Panel_ILI9342 {
public:
  Panel_M5StackCore(void) {
    _cfg.pin_cs           = 14;
    _cfg.pin_rst          = 33;
    _cfg.offset_rotation  = 0;
    _rotation             = 0;
  }

  bool init(bool use_reset) override {
    // Same IPS/non-IPS probe as M5GFX's Panel_M5Stack: pulse the reset line low,
    // sample it while pulled down, and use the sampled level as the inversion flag.
    _cfg.invert = lgfx::gpio::command(
      (const uint8_t[]) {
        lgfx::gpio::command_mode_output,         GPIO_NUM_33,
        lgfx::gpio::command_write_low,           GPIO_NUM_33,
        lgfx::gpio::command_mode_input_pulldown, GPIO_NUM_33,
        lgfx::gpio::command_write_high,          GPIO_NUM_33,
        lgfx::gpio::command_read,                GPIO_NUM_33,
        lgfx::gpio::command_mode_output,         GPIO_NUM_33,
        lgfx::gpio::command_end
      });
    return lgfx::Panel_ILI9342::init(use_reset);
  }
};

class LGFX_M5StackCore : public lgfx::LGFX_Device {
  Panel_M5StackCore   _panel_instance;
  lgfx::Bus_SPI       _bus_instance;
  lgfx::Light_PWM     _light_instance;

public:
  LGFX_M5StackCore(void) {
    {
      auto cfg = _bus_instance.config();
      cfg.spi_host    = SPI3_HOST;        // VSPI on ESP32 classic
      cfg.spi_mode    = 0;
      cfg.freq_write  = 40000000;
      cfg.freq_read   = 16000000;
      cfg.spi_3wire   = false;
      cfg.use_lock    = true;
      cfg.dma_channel = SPI_DMA_CH_AUTO;
      cfg.pin_sclk = 18;
      cfg.pin_mosi = 23;
      cfg.pin_miso = 19;
      cfg.pin_dc   = 27;
      _bus_instance.config(cfg);
      _panel_instance.setBus(&_bus_instance);
    }
    {
      auto cfg = _panel_instance.config();
      cfg.pin_busy         = -1;
      cfg.panel_width      = 320;
      cfg.panel_height     = 240;
      cfg.offset_x         = 0;
      cfg.offset_y         = 0;
      cfg.dummy_read_pixel = 8;
      cfg.dummy_read_bits  = 1;
      cfg.readable         = true;
      cfg.rgb_order        = false;
      cfg.dlen_16bit       = false;
      cfg.bus_shared       = true;        // shared with the microSD slot
      _panel_instance.config(cfg);
    }
    {
      auto cfg = _light_instance.config();
      cfg.pin_bl      = 32;
      cfg.invert      = false;
      cfg.freq        = 44100;
      cfg.pwm_channel = 7;
      _light_instance.config(cfg);
      _panel_instance.setLight(&_light_instance);
    }
    setPanel(&_panel_instance);
  }
};

extern LGFX_M5StackCore display;

// ---------- Synthetic touch edge --------------------------------------------

struct TouchDetail {
  bool _pressed = false;
  int  x = 0;
  int  y = 0;
  uint8_t button = 0;       // 0=A 1=B 2=C
  bool longPress = false;
  bool wasPressed() const { return _pressed; }
};

struct BoardTouch {
  TouchDetail _current;
  TouchDetail getDetail() { return _current; }
};

// ---------- Speaker (M5GO Bottom: GPIO25) -----------------------------------

struct BoardSpeaker {
  static constexpr uint8_t SPK_PIN = 25;   // M5GO Bottom speaker (DAC/PWM pin)
  struct Note { uint16_t freq; uint16_t ms; };

  volatile int volume = 24;                // 0..255, matches [ui] sound_volume
  bool _ready = false;
  esp_timer_handle_t _timer = nullptr;

  // Requests posted from loop() to the timer task.
  volatile const Note* _reqSeq   = nullptr;
  volatile uint8_t     _reqCount = 0;
  volatile bool        _reqPending = false;
  volatile bool        _stopReq    = false;

  // Playback state owned by the 2 ms timer task.
  const Note*   _seq = nullptr;
  uint8_t       _seqCount = 0, _seqIdx = 0;
  unsigned long _noteStart = 0, _gapEnd = 0;
  bool          _active = false, _gapping = false;
  Note          _single = {0, 0};

  void begin() {
    // Own LEDC channel, so the display backlight (channel 7 / pin 32) is untouched.
    _ready = ledcAttach(SPK_PIN, 2000, 8);
    if (_ready) ledcWrite(SPK_PIN, 0);
    // The tones are driven by an esp_timer task instead of Board.update():
    // several sketch paths call delay(200) right after starting a sound, and
    // a loop-driven envelope never advances inside delay() (silent beeps).
    esp_timer_create_args_t args = {};
    args.callback = &_onTimer;
    args.arg      = this;
    args.name     = "speaker";
    if (esp_timer_create(&args, &_timer) == ESP_OK) {
      esp_timer_start_periodic(_timer, 2000);   // 2 ms, runs in timer task
    }
  }

  void setVolume(int v) {
    volume = constrain(v, 0, 255);
    if (volume == 0) stop();
  }

  void stop() {
    _reqPending = false;
    _stopReq = true;
  }

  // Queue a non-blocking melody (up to 3 notes). The array must stay alive
  // while it plays (use static const).
  void play(const Note* seq, uint8_t count) {
    if (!_ready || volume <= 0 || !seq || count == 0) return;
    _reqSeq = seq;
    _reqCount = count;
    _reqPending = true;
  }

  void tone(int freq, int duration_ms) {
    if (freq <= 0 || duration_ms <= 0) return;
    _single.freq = (uint16_t)freq;
    _single.ms   = (uint16_t)duration_ms;
    play(&_single, 1);
  }

  static void _onTimer(void* arg) { static_cast<BoardSpeaker*>(arg)->_step(); }

  void _writeSilence() {
    if (_ready) ledcWrite(SPK_PIN, 0);
  }

  void _startNote(unsigned long now) {
    const Note& n = _seq[_seqIdx];
    ledcChangeFrequency(SPK_PIN, n.freq, 8);
    _noteStart = now;
    _active    = true;
    _gapping   = false;
    _emit(0, n);
  }

  void _step() {
    const unsigned long now = millis();

    if (_stopReq) {
      _stopReq = false;
      _reqPending = false;
      _active = false; _gapping = false;
      _writeSilence();
      return;
    }

    if (_reqPending) {
      _reqPending = false;
      const Note* seq = (const Note*)_reqSeq;
      const uint8_t count = _reqCount;
      if (seq && count > 0 && volume > 0) {
        _seq = seq; _seqCount = count; _seqIdx = 0;
        _startNote(now);
      } else {
        _active = false; _gapping = false;
        _writeSilence();
      }
      return;
    }

    if (!_active && !_gapping) return;

    if (_gapping) {
      if ((long)(now - _gapEnd) >= 0) _startNote(now);
      return;
    }

    const Note& n = _seq[_seqIdx];
    const unsigned long elapsed = now - _noteStart;
    if (elapsed >= n.ms) {
      if (++_seqIdx < _seqCount) {
        // Short articulation gap so the two notes read as "ti-di".
        _writeSilence();
        _active = false; _gapping = true; _gapEnd = now + 6;
      } else {
        _active = false;
        _seq = nullptr; _seqCount = 0;
        _writeSilence();
      }
      return;
    }
    _emit(elapsed, n);
  }

  // Envelope: 4 ms linear attack, then quasi-exponential decay down to
  // 1/16 of the peak by the end of the note. A flat square wave at full
  // duty sounds metallic; the decay keeps the blip soft.
  void _emit(unsigned long elapsed, const Note& n) {
    static const uint8_t DECAY[16] = {16, 14, 12, 11, 9, 8, 7, 6, 5, 4, 4, 3, 3, 2, 2, 1};
    uint32_t peak = (uint32_t)((volume * 128L) / 255L);   // 50% at full volume
    if (peak < 1) peak = 1;
    const unsigned long atk = 4;
    uint32_t duty;
    if (elapsed < atk) {
      duty = (uint32_t)(peak * elapsed / atk);
    } else {
      unsigned long rem = (n.ms > atk) ? (unsigned long)(n.ms - atk) : 1UL;
      unsigned long p = (elapsed - atk) * 16UL / rem;
      if (p > 15) p = 15;
      duty = (uint32_t)(peak * DECAY[p] / 16UL);
    }
    ledcWrite(SPK_PIN, duty);
  }
};

// ---------- RGB LEDs (M5GO Bottom: 10x SK6812 on GPIO15) --------------------
//
// Non-blocking transition effects driven from Board.update(). Brightness is
// capped to keep current draw modest when the Core runs from the battery.
// Priority: boot > standby > alert > busy > flash > transition > idle.

struct BoardLeds {
  static constexpr uint8_t LED_COUNT = 10;
  static constexpr uint8_t LED_PIN   = 15;
  static constexpr uint8_t LED_MAX_BRIGHTNESS = 36;   // 0..255, keeps draw < ~100 mA

  Adafruit_NeoPixel strip;

  BoardLeds() : strip(LED_COUNT, LED_PIN, NEO_GRB + NEO_KHZ800) {}

  void begin() {
    strip.begin();
    strip.setBrightness(LED_MAX_BRIGHTNESS);
    strip.clear();
    strip.show();
    _ready = true;
  }

  // Bright rainbow sweep on boot, then the idle wave takes over. Armed now
  // and timed from the first update() so the sweep is seen after setup's
  // blocking SD/WiFi init instead of expiring before loop() starts.
  void boot() {
    _bootPending = true;
    _bootActive  = false;
  }

  // Direction-aware wipe: -1 = previous page (right -> left), +1 = next page
  // (left -> right), 0 = center-out (mode change / refresh).
  void transition(int direction) {
    if (!_ready) return;
    _transStart = millis();
    _transDir   = (direction > 0) ? 1 : (direction < 0 ? -1 : 0);
    _transActive = true;
  }

  // Short solid flash, used for image changes, scan completion and popups.
  void flash(uint8_t r, uint8_t g, uint8_t b, uint16_t ms = 260) {
    if (!_ready) return;
    _flashR = r; _flashG = g; _flashB = b;
    _flashStart = millis();
    _flashDur   = ms;
    _flashActive = true;
  }

  void setBusy(bool on) {
    if (_busy != on) { _busy = on; _lastFrame = 0; }
  }

  // 0 = none, 1 = update available (amber pulse), 2 = link/error (red blink).
  void setAlert(uint8_t kind) {
    if (_alert != kind) { _alert = kind; _lastFrame = 0; }
  }

  void setStandby(bool on) {
    if (_standby != on) {
      _standby = on;
      _lastFrame = 0;
      if (on) { _bootActive = false; _bootPending = false; }  // standby wins over boot
    }
  }

  void setConnected(bool on) {
    if (_connected != on) { _connected = on; _lastFrame = 0; }
  }

  void update() {
    if (!_ready) return;
    const unsigned long now = millis();
    if (now - _lastFrame < 24) return;   // ~40 fps cap, also 10-LED show() is cheap
    _lastFrame = now;

    // --- 1) Boot: rainbow sweep -------------------------------------------------
    if (_bootPending) {
      _bootPending = false;
      _bootStart   = now;
      _bootActive  = true;
    }
    if (_bootActive) {
      const unsigned long dur = 1400;
      const unsigned long t = now - _bootStart;
      if (t >= dur) {
        _bootActive = false;
      } else {
        const float p = (float)t / (float)dur;
        const float head = p * (LED_COUNT + 3.0f);
        for (uint8_t i = 0; i < LED_COUNT; i++) {
          float d = head - (float)i;
          if (d < 0.0f) { setPix(i, 0, 0, 0); continue; }
          float f = (d < 1.3f) ? 1.0f : (1.0f - (d - 1.3f) / 7.0f);
          if (f < 0.0f) f = 0.0f;
          const float hue = fmodf((float)now * 0.22f + (float)i * 14.0f, 360.0f);
          strip.setPixelColor(i, strip.ColorHSV((uint16_t)(hue / 360.0f * 65535.0f),
                                                255, (uint8_t)(255.0f * f)));
        }
        strip.show();
        return;
      }
    }

    // --- 2) Standby: slow, dim breathing glow ----------------------------------
    if (_standby) {
      const float breath = 0.06f + 0.14f * (0.5f + 0.5f * sinf((float)now * 0.0012f));
      for (uint8_t i = 0; i < LED_COUNT; i++) {
        setPix(i, 0, (uint8_t)(150.0f * breath), (uint8_t)(255.0f * breath));
      }
      strip.show();
      return;
    }

    // --- 3) Alert: OTA offer amber pulse or error red blink --------------------
    if (_alert != 0) {
      if (_alert == 1) {
        const float f = 0.25f + 0.75f * (0.5f + 0.5f * sinf((float)now * 0.0060f));
        for (uint8_t i = 0; i < LED_COUNT; i++) {
          setPix(i, (uint8_t)(255.0f * f), (uint8_t)(140.0f * f), 0);
        }
      } else {
        const float f = ((now / 450) & 1) ? 0.85f : 0.08f;
        for (uint8_t i = 0; i < LED_COUNT; i++) {
          setPix(i, (uint8_t)(255.0f * f), (uint8_t)(20.0f * f), 0);
        }
      }
      strip.show();
      return;
    }

    // --- 4) Busy: amber comet chase while scanning ------------------------------
    if (_busy) {
      const float head = fmodf((float)now * 0.045f, (float)(LED_COUNT + 4));
      for (uint8_t i = 0; i < LED_COUNT; i++) {
        float d = head - (float)i;
        if (d < 0.0f) d += (float)(LED_COUNT + 4);
        float f = 1.0f - d / 3.5f;
        if (f < 0.0f) f = 0.0f;
        if (f > 1.0f) f = 1.0f;
        setPix(i, (uint8_t)(255.0f * f),
                  (uint8_t)((140.0f + 80.0f * f) * f),
                  (uint8_t)(40.0f * f * f));
      }
      strip.show();
      return;
    }

    // --- 5) Flash: quick decay --------------------------------------------------
    if (_flashActive) {
      const unsigned long t = now - _flashStart;
      if (t >= _flashDur) {
        _flashActive = false;
      } else {
        const float f = 1.0f - (float)t / (float)_flashDur;
        const float ff = f * f;
        for (uint8_t i = 0; i < LED_COUNT; i++) {
          setPix(i, (uint8_t)(_flashR * ff), (uint8_t)(_flashG * ff), (uint8_t)(_flashB * ff));
        }
        strip.show();
        return;
      }
    }

    // --- 6) Transition: directional wipe ---------------------------------------
    if (_transActive) {
      const unsigned long dur = 420;
      const unsigned long t = now - _transStart;
      if (t >= dur) {
        _transActive = false;
      } else {
        const float p = (float)t / (float)dur;
        if (_transDir == 0) {
          const float r = p * ((float)LED_COUNT * 0.5f + 2.0f);
          for (uint8_t i = 0; i < LED_COUNT; i++) {
            const float dist = fabsf((float)i - ((float)LED_COUNT - 1.0f) * 0.5f);
            if (r < dist) { setPix(i, 0, 0, 0); continue; }
            const float d = r - dist;
            if (d < 1.2f) setPix(i, 200, 255, 255);
            else {
              const float f = 1.0f - (d - 1.2f) / 6.0f;
              const float ff = (f > 0.0f) ? f : 0.0f;
              setPix(i, 0, (uint8_t)(200.0f * ff), (uint8_t)(255.0f * ff));
            }
          }
        } else {
          const float head = p * ((float)LED_COUNT + 4.0f) - 1.0f;
          for (uint8_t i = 0; i < LED_COUNT; i++) {
            const float idx = (_transDir > 0) ? (float)i : ((float)(LED_COUNT - 1) - (float)i);
            const float d = head - idx;
            if (d < 0.0f) { setPix(i, 0, 0, 0); continue; }
            if (d < 1.3f) setPix(i, 180, 255, 255);
            else {
              const float f = 1.0f - (d - 1.3f) / 6.0f;
              const float ff = (f > 0.0f) ? f : 0.0f;
              setPix(i, 0, (uint8_t)(210.0f * ff), (uint8_t)(180.0f * ff));
            }
          }
        }
        strip.show();
        return;
      }
    }

    // --- 7) Idle: calm breathing wave, cyan when online, amber when offline ----
    {
      const float breath = 0.16f + 0.12f * (0.5f + 0.5f * sinf((float)now * 0.0018f));
      const float head = fmodf((float)now * 0.0035f, 1.0f) * (float)LED_COUNT;
      const uint8_t baseR = _connected ? 0   : 255;
      const uint8_t baseG = _connected ? 180 : 140;
      const uint8_t baseB = _connected ? 255 : 0;
      for (uint8_t i = 0; i < LED_COUNT; i++) {
        float d = fabsf((float)i - head);
        if (d > (float)LED_COUNT * 0.5f) d = (float)LED_COUNT - d;
        float f = breath + 0.30f * expf(-d * d * 0.45f);
        if (f > 0.9f) f = 0.9f;
        setPix(i, (uint8_t)(baseR * f), (uint8_t)(baseG * f), (uint8_t)(baseB * f));
      }
      strip.show();
    }
  }

private:
  bool _ready = false;
  bool _connected = true;
  bool _standby = false;
  bool _busy = false;
  uint8_t _alert = 0;

  bool _bootPending = false;
  bool _bootActive = false;
  unsigned long _bootStart = 0;

  bool _transActive = false;
  int  _transDir = 0;
  unsigned long _transStart = 0;

  bool _flashActive = false;
  unsigned long _flashStart = 0;
  unsigned long _flashDur = 260;
  uint8_t _flashR = 0, _flashG = 0, _flashB = 0;

  unsigned long _lastFrame = 0;

  void setPix(uint8_t i, uint8_t r, uint8_t g, uint8_t b) {
    strip.setPixelColor(i, r, g, b);
  }
};

// ---------- Board configuration ---------------------------------------------

struct BoardConfig {
  bool clear_display = true;
  bool output_power  = true;
  bool internal_imu  = false;
  bool external_imu  = false;
};

// Button numbers passed to the mapper / stored in TouchDetail.button.
enum BoardButton : uint8_t {
  BOARD_BTN_A = 0,
  BOARD_BTN_B = 1,
  BOARD_BTN_C = 2
};

// Called once per emitted button event. The sketch maps the button (and short
// vs long press) onto a synthetic touch point using its current UI state.
typedef void (*BoardTouchMapper)(uint8_t button, bool longPress,
                                 int& x, int& y, bool& emit);

struct BoardClass {
  LGFX_M5StackCore& Display = display;
  BoardTouch    Touch;
  BoardSpeaker  Speaker;
  BoardLeds     Leds;

  BoardConfig config() { return BoardConfig(); }

  void begin(const BoardConfig& cfg) {
    display.setColorDepth(16);
    display.init();
    display.setRotation(0);          // native 320x240 landscape, buttons at bottom
    display.setBrightness(255);
    if (cfg.clear_display) {
      display.fillScreen(TFT_BLACK);
    }

    Leds.begin();
    Speaker.begin();

    // A/B/C are active-low and use the board's external pull-ups. GPIO34-39
    // have no internal pull resistors, so use plain INPUT.
    pinMode(39, INPUT);
    pinMode(38, INPUT);
    pinMode(37, INPUT);

    const unsigned long now = millis();
    for (uint8_t i = 0; i < 3; i++) {
      _stableReleased[i] = (digitalRead(_pins[i]) == HIGH);
      _lastRaw[i]        = _stableReleased[i];
      _lastChangeMs[i]   = now;
      _downSinceMs[i]    = 0;
      _longSent[i]       = false;
      _active[i]         = false;
    }
  }

  void setTouchMapper(BoardTouchMapper mapper) { _mapper = mapper; }

  void update() {
    const unsigned long now = millis();
    Touch._current._pressed = false;

    // Debounce each button and queue at most one SHORT or LONG event per press.
    for (uint8_t i = 0; i < 3; i++) {
      const bool raw = (digitalRead(_pins[i]) == HIGH);   // true = released
      if (raw != _lastRaw[i]) {
        _lastRaw[i] = raw;
        _lastChangeMs[i] = now;
      }
      if (raw != _stableReleased[i] && now - _lastChangeMs[i] >= DEBOUNCE_MS) {
        _stableReleased[i] = raw;
        if (!raw) {                         // pressed
          _downSinceMs[i] = now;
          _longSent[i] = false;
          _active[i] = true;
        } else if (_active[i]) {            // released
          _active[i] = false;
          if (!_longSent[i]) {
            pushEvent(i, false);
          }
        }
      }
      if (_active[i] && !_longSent[i] && now - _downSinceMs[i] >= LONG_PRESS_MS) {
        _longSent[i] = true;
        pushEvent(i, true);
      }
    }

    // Deliver one queued event per update so the sketch handles one touch at a
    // time, exactly like the old touch controller.
    if (_qCount > 0) {
      const uint8_t btn  = _qBtn[_qHead];
      const bool    lng  = _qLong[_qHead];
      _qHead = (_qHead + 1) % Q_LEN;
      _qCount--;

      if (_mapper) {
        int x = 0, y = 0;
        bool emit = false;
        _mapper(btn, lng, x, y, emit);
        if (emit) {
          Touch._current._pressed = true;
          Touch._current.x = x;
          Touch._current.y = y;
          Touch._current.button = btn;
          Touch._current.longPress = lng;
        }
      }
    }

    Leds.update();
  }

private:
  static constexpr uint32_t DEBOUNCE_MS   = 25;
  static constexpr uint32_t LONG_PRESS_MS = 600;
  static constexpr uint8_t  Q_LEN         = 8;

  const uint8_t _pins[3] = { 39, 38, 37 };   // A, B, C
  bool     _stableReleased[3] = { true, true, true };
  bool     _lastRaw[3]        = { true, true, true };
  bool     _active[3]         = { false, false, false };
  bool     _longSent[3]       = { false, false, false };
  unsigned long _lastChangeMs[3] = { 0, 0, 0 };
  unsigned long _downSinceMs[3]  = { 0, 0, 0 };

  uint8_t _qBtn[Q_LEN]  = { 0 };
  bool    _qLong[Q_LEN] = { false };
  uint8_t _qHead = 0, _qTail = 0, _qCount = 0;
  BoardTouchMapper _mapper = nullptr;

  void pushEvent(uint8_t btn, bool lng) {
    if (_qCount >= Q_LEN) return;   // drop newest if the sketch stalls
    _qBtn[_qTail]  = btn;
    _qLong[_qTail] = lng;
    _qTail = (_qTail + 1) % Q_LEN;
    _qCount++;
  }
};

extern BoardClass Board;

// Apply the [ui] flip_display setting once /config.ini has been read.
inline void applyDisplayFlip(bool flip) {
  if (!flip) return;
  const uint8_t r = display.getRotation();
  display.setRotation((r & 4) | ((r + 2) & 3));
  display.fillScreen(TFT_BLACK);
}
