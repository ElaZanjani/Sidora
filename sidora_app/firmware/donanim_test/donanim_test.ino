/*
  Sidora donanım bağlantı testi  (ESP32-S3 N16R8)
  Kütüphane GEREKMEZ. Arduino-ESP32 çekirdeği 3.x gerekir (Boards Manager'da "esp32 by Espressif" 3.x).
  Araçlar ayarı: Board = ESP32S3 Dev Module, USB CDC On Boot = Enabled, PSRAM = OPI PSRAM, Flash = 16MB.
  Seri Monitör: 115200.

  Bağlantılar (hepsi 3.3V!):
    MPU-6050 : VCC->3V3  GND->GND  SDA->GPIO8  SCL->GPIO9
    MAX30102 : VIN->3V3  GND->GND  SDA->GPIO8  SCL->GPIO9   (MPU ile aynı iki kabloya paralel)
    INMP441  : VDD->3V3  GND->GND  SCK->GPIO4  WS->GPIO5  SD->GPIO6  L/R->GND
  GPIO 35,36,37 N16R8'de PSRAM için ayrılmıştır, kullanma.
*/
#include <Wire.h>
#include "driver/i2s_std.h"

#define I2C_SDA 8
#define I2C_SCL 9
#define I2S_SCK 4
#define I2S_WS  5
#define I2S_SD  6

i2s_chan_handle_t rx_chan = nullptr;
bool mikrofon_ok = false;

uint8_t i2cOku(uint8_t adres, uint8_t reg, uint8_t* buf, uint8_t n) {
  Wire.beginTransmission(adres);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return 0;
  uint8_t k = Wire.requestFrom(adres, n);
  for (uint8_t i = 0; i < k; i++) buf[i] = Wire.read();
  return k;
}

void i2cTara() {
  Serial.println("\n[1] I2C tarama (beklenen: 0x57 = MAX30102, 0x68 = MPU6050)");
  int bulunan = 0;
  for (uint8_t a = 1; a < 127; a++) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) {
      Serial.printf("   bulundu: 0x%02X\n", a);
      bulunan++;
    }
  }
  if (bulunan == 0) Serial.println("   HİÇBİR ŞEY YOK -> SDA/SCL kablolarını ve 3V3/GND'yi kontrol et");
}

void mpuTest() {
  Serial.println("[2] MPU-6050");
  uint8_t b[14];
  Wire.beginTransmission(0x68); Wire.write(0x6B); Wire.write(0x00); Wire.endTransmission(); // uyandır
  delay(50);
  if (i2cOku(0x68, 0x75, b, 1) != 1) { Serial.println("   cevap yok (adres 0x68). AD0 pini GND'de mi?"); return; }
  Serial.printf("   WHO_AM_I = 0x%02X (orijinal 0x68; bazı klonlar 0x70/0x72 verir, çalışabilir)\n", b[0]);
  if (i2cOku(0x68, 0x3B, b, 6) == 6) {
    int16_t ax = (b[0] << 8) | b[1], ay = (b[2] << 8) | b[3], az = (b[4] << 8) | b[5];
    Serial.printf("   ivme (g): x=%.2f y=%.2f z=%.2f   (kart düz dururken z ~ 1.0)\n", ax / 16384.0, ay / 16384.0, az / 16384.0);
  }
}

void maxTest() {
  Serial.println("[3] MAX30102");
  uint8_t b[1];
  if (i2cOku(0x57, 0xFF, b, 1) != 1) { Serial.println("   cevap yok (adres 0x57). VIN/GND/SDA/SCL kontrol et"); return; }
  Serial.printf("   PART_ID = 0x%02X (beklenen 0x15) %s\n", b[0], b[0] == 0x15 ? "TAMAM" : "BEKLENMEYEN");
}

void i2sBaslat() {
  i2s_chan_config_t cc = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_AUTO, I2S_ROLE_MASTER);
  if (i2s_new_channel(&cc, NULL, &rx_chan) != ESP_OK) { Serial.println("   i2s kanal açılamadı"); return; }
  i2s_std_config_t std = {};
  std.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(16000);
  std.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO);
  std.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;      // L/R pini GND -> sol kanal
  std.gpio_cfg.mclk = I2S_GPIO_UNUSED;
  std.gpio_cfg.bclk = (gpio_num_t)I2S_SCK;
  std.gpio_cfg.ws   = (gpio_num_t)I2S_WS;
  std.gpio_cfg.dout = I2S_GPIO_UNUSED;
  std.gpio_cfg.din  = (gpio_num_t)I2S_SD;
  if (i2s_channel_init_std_mode(rx_chan, &std) != ESP_OK) { Serial.println("   i2s init hatası"); return; }
  if (i2s_channel_enable(rx_chan) != ESP_OK) { Serial.println("   i2s enable hatası"); return; }
  mikrofon_ok = true;
}

void mikrofonTest() {
  Serial.println("[4] INMP441 (3 sn: sessiz dur, sonra mikrofona konuş/el çırp -> dB yükselmeli)");
  if (!mikrofon_ok) { Serial.println("   mikrofon başlatılamadı"); return; }
  static int32_t buf[512];
  for (int s = 0; s < 6; s++) {
    size_t okunan = 0;
    i2s_channel_read(rx_chan, buf, sizeof(buf), &okunan, 1000);
    int n = okunan / 4;
    if (n == 0) { Serial.println("   veri gelmiyor (SCK/WS/SD kablolarını kontrol et)"); return; }
    double toplam = 0;
    for (int i = 0; i < n; i++) { double v = (buf[i] >> 8) / 8388608.0; toplam += v * v; }   // 24 bit -> -1..1
    double rms = sqrt(toplam / n);
    Serial.printf("   seviye: %.1f dBFS\n", 20.0 * log10(rms + 1e-9));
    delay(500);
  }
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("=== SIDORA donanım testi ===");
  Wire.begin(I2C_SDA, I2C_SCL);
  Wire.setClock(100000);
  i2sBaslat();
}

void loop() {
  i2cTara();
  mpuTest();
  maxTest();
  mikrofonTest();
  Serial.println("\n--- 5 sn sonra tekrar ---");
  delay(5000);
}
