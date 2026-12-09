// Bench test: each WS2812 strip on its own pin, and the camera, driven by line commands over USB.
// bench.py on the Mac sends them from buttons on a page. Commands (one per line):
//   L1 / L0   left strip on / off        R1 / R0   right strip on / off
//   B<0-255>  brightness                 S         status
//   P         photo: replies "JPEG <bytes>", the JPEG, then "OK photo"
// Every command ends with a line starting "OK" or "ERR".
#include <Arduino.h>
#include <Adafruit_NeoPixel.h>
#include "esp_camera.h"

static const int LEFT_PIN = 14;   // left strip DIN, through 330 ohm
static const int RIGHT_PIN = 21;  // right strip DIN, through 330 ohm
static const int COUNT = 15;      // LEDs per strip

// Freenove ESP32-S3 CAM / ESP32-S3-EYE camera pins, as in device/esp32-node/include/node_config.example.h.
static const int CAM_XCLK = 15, CAM_SIOD = 4, CAM_SIOC = 5, CAM_VSYNC = 6, CAM_HREF = 7, CAM_PCLK = 13;
static const int CAM_D[8] = {11, 9, 8, 10, 12, 18, 17, 16};  // D0..D7

static Adafruit_NeoPixel left(COUNT, LEFT_PIN, NEO_GRB + NEO_KHZ800);
static Adafruit_NeoPixel right(COUNT, RIGHT_PIN, NEO_GRB + NEO_KHZ800);
static bool left_on = false, right_on = false, cam_ok = false;
static uint8_t bright = 128;

static void apply(Adafruit_NeoPixel &s, bool on) {
  s.setBrightness(bright);
  s.fill(on ? s.Color(255, 255, 255) : 0);
  s.show();
}

static bool cameraInit() {
  camera_config_t c = {};
  c.pin_pwdn = -1; c.pin_reset = -1; c.pin_xclk = CAM_XCLK;
  c.pin_sccb_sda = CAM_SIOD; c.pin_sccb_scl = CAM_SIOC;
  c.pin_d0 = CAM_D[0]; c.pin_d1 = CAM_D[1]; c.pin_d2 = CAM_D[2]; c.pin_d3 = CAM_D[3];
  c.pin_d4 = CAM_D[4]; c.pin_d5 = CAM_D[5]; c.pin_d6 = CAM_D[6]; c.pin_d7 = CAM_D[7];
  c.pin_vsync = CAM_VSYNC; c.pin_href = CAM_HREF; c.pin_pclk = CAM_PCLK;
  c.xclk_freq_hz = 20000000; c.ledc_timer = LEDC_TIMER_0; c.ledc_channel = LEDC_CHANNEL_0;
  c.pixel_format = PIXFORMAT_JPEG; c.frame_size = FRAMESIZE_UXGA; c.jpeg_quality = 10;
  c.fb_count = 2; c.fb_location = CAMERA_FB_IN_PSRAM; c.grab_mode = CAMERA_GRAB_LATEST;
  return esp_camera_init(&c) == ESP_OK;
}

static void status() {
  sensor_t *s = cam_ok ? esp_camera_sensor_get() : nullptr;
  Serial.printf("OK left=%d right=%d bright=%u camera=%s sensor=0x%04x\n", left_on, right_on, bright,
                cam_ok ? "ok" : "none", s ? s->id.PID : 0);
}

static void photo() {
  if (!cam_ok) { Serial.println("ERR camera not found"); return; }
  for (int i = 0; i < 4; i++) { camera_fb_t *f = esp_camera_fb_get(); if (f) esp_camera_fb_return(f); }  // settle
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) { Serial.println("ERR capture failed"); return; }
  Serial.printf("JPEG %u\n", (unsigned)fb->len);
  for (size_t at = 0; at < fb->len; at += 4096) Serial.write(fb->buf + at, std::min((size_t)4096, fb->len - at));
  Serial.flush();
  esp_camera_fb_return(fb);
  Serial.println("\nOK photo");
}

void setup() {
  Serial.setRxBufferSize(256);
  Serial.begin(115200);
  left.begin(); right.begin();
  apply(left, false); apply(right, false);
  cam_ok = cameraInit();
  Serial.println("READY led-camera-bench");
}

void loop() {
  static String line;
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch != '\n' && ch != '\r') { if (line.length() < 32) line += ch; continue; }
    if (!line.length()) continue;
    String c = line; line = "";
    if (c == "L1" || c == "L0") { left_on = c[1] == '1'; apply(left, left_on); status(); }
    else if (c == "R1" || c == "R0") { right_on = c[1] == '1'; apply(right, right_on); status(); }
    else if (c[0] == 'B') { bright = constrain(c.substring(1).toInt(), 0, 255); apply(left, left_on); apply(right, right_on); status(); }
    else if (c == "S") status();
    else if (c == "P") photo();
    else Serial.printf("ERR unknown command %s\n", c.c_str());
  }
  delay(2);
}
