/*
  SIDORA kolye yazılımı (ESP32-S3 N16R8)  -- BLE + Wi-Fi sürümü
  Ne yapar?
    1) MPU-6050 ile düşme algılar (kural tabanlı: darbe + ardından hareketsizlik)
    2) Düşme / BOOT düğmesi olayını BLE ile telefona bildirir ("İyi misin?" penceresi)
    3) INMP441 mikrofonla 4 sn ses kaydeder -> WAV yapıp sunucuya /upload ile gönderir (Mühür)
    4) Düşme olayını sunucuya /sensor ile bildirir
  Sunucu (main.py) sesi mühürler, Whisper ile yazıya çevirir, analiz eder; son 60 sn'de düşme varsa füzyon uygular.

  Gereken: Arduino-ESP32 3.x. Tools: ESP32S3 Dev Module, PSRAM = OPI PSRAM, USB CDC On Boot = Enabled.
  Kütüphane kurmaya gerek yok (WiFi, HTTPClient, Wire, I2S, BLE hepsi çekirdekte).
  Bağlantılar:  SDA=8 SCL=9   SCK=4 WS=5 SD=6

  UYARI: Düşme eşikleri deneme amaçlıdır, bilimsel olarak doğrulanmamıştır. Rapora böyle yaz.
  UYARI: Bu dosyadaki Wi-Fi şifresini GitHub'a YÜKLEME.
*/
#include <WiFi.h>
#include <HTTPClient.h>
#include <Wire.h>
#include "driver/i2s_std.h"
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>

// ---- BUNLARI KENDİNE GÖRE DEĞİŞTİR ----
const char* WIFI_SSID  = "Elahe";
const char* WIFI_SIFRE = "Ela12345";
const char* SUNUCU     = "http://172.19.95.222:8000";   // bilgisayarın IP'si (ipconfig)
// ----------------------------------------

#define I2C_SDA 8
#define I2C_SCL 9
#define I2S_SCK 4
#define I2S_WS  5
#define I2S_SD  6
#define DUGME   0            // BOOT düğmesi (basılınca LOW)

const int SR = 16000;        // örnekleme hızı (Whisper 16 kHz sever)
const int SES_SN = 4;        // kayıt süresi
const int N_ORNEK = SR * SES_SN;

// Düşme kuralı: serbest düşme (ivme < SERBEST_G) ardından PENCERE_MS içinde darbe (> DARBE_G), ya da çok sert darbe (> SERT_DARBE_G).
// Darbeden sonra SAKIN_BASLA_MS..SAKIN_BITIS_MS arasında kolye sakin kalırsa (|ivme-1g| < HAREKET_G) düşme onaylanır.
const float SERBEST_G = 0.6, DARBE_G = 1.5, SERT_DARBE_G = 3.0;
const unsigned long PENCERE_MS = 600, BEKLEME_MS = 15000;
const unsigned long SAKIN_BASLA_MS = 1000, SAKIN_BITIS_MS = 2500;
const float HAREKET_G = 0.8;
const bool DEBUG_G = false;  // true yaparsan hareket sırasında ivme değerlerini yazdırır (eşik ayarı için)

i2s_chan_handle_t rx_chan = nullptr;
int16_t* ses = nullptr;      // kayıt tamponu (PSRAM'de)
unsigned long serbest_t = 0, son_olay_t = 0, aday_t = 0;
float aday_g = 0, hareket_max = 0;

// ---------- BLE: düşme / SOS olayını telefona bildirir (ses yine Wi-Fi ile gider) ----------
#define BLE_ADI     "Sidora-Kolye"
#define SERVIS_UUID "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
#define OLAY_UUID   "6e400003-b5a3-f393-e0a9-e50e24dcca9e"
BLECharacteristic* bleOlay = nullptr;
volatile bool bleBagli = false;

class BleGeriCagri : public BLEServerCallbacks {
  void onConnect(BLEServer*) override { bleBagli = true; Serial.println("BLE: telefon bağlandı"); }
  void onDisconnect(BLEServer*) override {
    bleBagli = false;
    Serial.println("BLE: bağlantı koptu, yeniden reklam veriliyor");
    BLEDevice::startAdvertising();
  }
};

void bleBaslat() {
  BLEDevice::init(BLE_ADI);
  BLEServer* sunucu = BLEDevice::createServer();
  sunucu->setCallbacks(new BleGeriCagri());
  BLEService* servis = sunucu->createService(SERVIS_UUID);
  bleOlay = servis->createCharacteristic(OLAY_UUID, BLECharacteristic::PROPERTY_NOTIFY | BLECharacteristic::PROPERTY_READ);
  bleOlay->addDescriptor(new BLE2902());
  servis->start();
  BLEAdvertising* reklam = BLEDevice::getAdvertising();
  reklam->addServiceUUID(SERVIS_UUID);
  reklam->setScanResponse(true);
  BLEDevice::startAdvertising();
  Serial.println("BLE hazır: Sidora-Kolye");
}

void bleBildir(const char* tip, float deger) {
  if (!bleBagli || bleOlay == nullptr) { Serial.println("BLE: telefon bağlı değil, olay iletilemedi"); return; }
  String m = String(tip) + ":" + String(deger, 2);
  bleOlay->setValue((uint8_t*)m.c_str(), m.length());
  bleOlay->notify();
  Serial.printf("BLE -> %s\n", m.c_str());
}

// ---------- I2C / MPU-6050 ----------
bool mpuOku(float &g) {
  Wire.beginTransmission(0x68); Wire.write(0x3B);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(0x68, 6) != 6) return false;
  int16_t ax = (Wire.read() << 8) | Wire.read();
  int16_t ay = (Wire.read() << 8) | Wire.read();
  int16_t az = (Wire.read() << 8) | Wire.read();
  const float k = 4096.0;                      // ±8 g aralığında 4096 LSB/g
  float x = ax / k, y = ay / k, z = az / k;
  g = sqrt(x * x + y * y + z * z);             // toplam ivme büyüklüğü (g)
  return true;
}

void mpuBaslat() {
  Wire.beginTransmission(0x68); Wire.write(0x6B); Wire.write(0x00); Wire.endTransmission();   // uyandır
  Wire.beginTransmission(0x68); Wire.write(0x1C); Wire.write(0x10); Wire.endTransmission();   // ±8 g
}

// ---------- I2S / INMP441 ----------
bool i2sBaslat() {
  i2s_chan_config_t cc = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_AUTO, I2S_ROLE_MASTER);
  if (i2s_new_channel(&cc, NULL, &rx_chan) != ESP_OK) return false;
  i2s_std_config_t std = {};
  std.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(SR);
  std.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO);
  std.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;   // L/R pini GND
  std.gpio_cfg.mclk = I2S_GPIO_UNUSED;
  std.gpio_cfg.bclk = (gpio_num_t)I2S_SCK;
  std.gpio_cfg.ws   = (gpio_num_t)I2S_WS;
  std.gpio_cfg.dout = I2S_GPIO_UNUSED;
  std.gpio_cfg.din  = (gpio_num_t)I2S_SD;
  if (i2s_channel_init_std_mode(rx_chan, &std) != ESP_OK) return false;
  return i2s_channel_enable(rx_chan) == ESP_OK;
}

// SES_SN saniye kaydeder -> ses[] (16 bit). Mikrofon 24 bit verir; >>14 ile 16 bite indirip kırpıyoruz (biraz kazanç).
bool kayitAl() {
  static int32_t tmp[512];
  int yazilan = 0;
  while (yazilan < N_ORNEK) {
    size_t okunan = 0;
    if (i2s_channel_read(rx_chan, tmp, sizeof(tmp), &okunan, 1000) != ESP_OK || okunan == 0) return false;
    int n = okunan / 4;
    for (int i = 0; i < n && yazilan < N_ORNEK; i++) {
      int32_t v = tmp[i] >> 14;
      if (v > 32767) v = 32767;
      if (v < -32768) v = -32768;
      ses[yazilan++] = (int16_t)v;
    }
  }
  return true;
}

// ---------- WAV + HTTP ----------
void wavBaslik(uint8_t* h, uint32_t veriBayt) {
  uint32_t toplam = veriBayt + 36, byteRate = SR * 2;
  memcpy(h, "RIFF", 4);  memcpy(h + 4, &toplam, 4);  memcpy(h + 8, "WAVEfmt ", 8);
  uint32_t fmtBoy = 16; memcpy(h + 16, &fmtBoy, 4);
  uint16_t pcm = 1, kanal = 1, blok = 2, bit = 16;
  memcpy(h + 20, &pcm, 2); memcpy(h + 22, &kanal, 2);
  uint32_t sr = SR; memcpy(h + 24, &sr, 4); memcpy(h + 28, &byteRate, 4);
  memcpy(h + 32, &blok, 2); memcpy(h + 34, &bit, 2);
  memcpy(h + 36, "data", 4); memcpy(h + 40, &veriBayt, 4);
}

// Wi-Fi'a bağlanır. Başarısız olursa 30 sn boyunca tekrar denemez, böylece kolye (düğme, düşme, BLE) kilitlenmez.
bool wifiBagli() {
  if (WiFi.status() == WL_CONNECTED) return true;
  static unsigned long son_deneme = 0;
  if (son_deneme != 0 && millis() - son_deneme < 30000) return false;
  son_deneme = millis();
  Serial.print("WiFi bağlanıyor");
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_SIFRE);
  for (int i = 0; i < 16 && WiFi.status() != WL_CONNECTED; i++) { delay(500); Serial.print("."); }
  Serial.printf(" %s (durum=%d)\n", WiFi.status() == WL_CONNECTED ? "TAMAM" : "BAŞARISIZ", (int)WiFi.status());
  return WiFi.status() == WL_CONNECTED;
}

// Teşhis: etraftaki ağları listeler. Hotspot hiç görünmüyorsa kapalıdır ya da 5 GHz'dedir (ESP32 sadece 2.4 GHz görür).
void wifiTara() {
  Serial.println("\n[tarama] Wi-Fi ağları aranıyor...");
  int n = WiFi.scanNetworks();
  if (n < 0) { Serial.printf("[tarama] başarısız (kod %d)\n", n); return; }
  bool bulundu = false;
  for (int i = 0; i < n; i++) {
    if (WiFi.SSID(i) == WIFI_SSID) {
      bulundu = true;
      Serial.printf("[tarama] '%s' BULUNDU: kanal %d, sinyal %d dBm\n", WIFI_SSID, WiFi.channel(i), WiFi.RSSI(i));
    }
  }
  if (!bulundu) {
    Serial.printf("[tarama] '%s' GÖRÜNMÜYOR (hotspot kapalı ya da 5 GHz). Görülen ağ sayısı: %d\n", WIFI_SSID, n);
    for (int i = 0; i < n && i < 8; i++) Serial.printf("[tarama]   %s (kanal %d)\n", WiFi.SSID(i).c_str(), WiFi.channel(i));
  }
  WiFi.scanDelete();
}

void sensorGonder(const char* tip, float deger) {
  if (!wifiBagli()) return;
  HTTPClient http;
  http.begin(String(SUNUCU) + "/sensor");
  http.addHeader("Content-Type", "application/json");
  String govde = String("{\"cihaz\":\"kolye-1\",\"tip\":\"") + tip + "\",\"deger\":" + String(deger, 2) + "}";
  int kod = http.POST(govde);
  Serial.printf("/sensor %s -> HTTP %d\n", tip, kod);
  http.end();
}

void sesGonder() {
  if (!wifiBagli()) return;
  const String sinir = "----sidorakolye";
  String bas = "--" + sinir + "\r\nContent-Disposition: form-data; name=\"file\"; filename=\"kolye_ses.wav\"\r\n"
               "Content-Type: audio/wav\r\n\r\n";
  String son = "\r\n--" + sinir + "--\r\n";
  uint32_t veriBayt = N_ORNEK * 2;
  size_t toplam = bas.length() + 44 + veriBayt + son.length();
  uint8_t* govde = (uint8_t*)ps_malloc(toplam);
  if (!govde) govde = (uint8_t*)malloc(toplam);
  if (!govde) { Serial.println("Bellek yok"); return; }
  size_t o = 0;
  memcpy(govde + o, bas.c_str(), bas.length()); o += bas.length();
  wavBaslik(govde + o, veriBayt);               o += 44;
  memcpy(govde + o, ses, veriBayt);             o += veriBayt;
  memcpy(govde + o, son.c_str(), son.length());

  HTTPClient http;
  http.begin(String(SUNUCU) + "/upload");
  http.setTimeout(90000);                       // Whisper analizi birkaç saniye sürebilir
  http.addHeader("Content-Type", "multipart/form-data; boundary=" + sinir);
  int kod = http.POST(govde, toplam);
  Serial.printf("/upload -> HTTP %d\n", kod);
  if (kod > 0) { String r = http.getString(); Serial.println(r.substring(0, 400)); }
  http.end();
  free(govde);
}

void kayitVeGonder(const char* neden) {
  Serial.printf("\n>>> KAYIT BAŞLIYOR (%s) %d sn...\n", neden, SES_SN);
  if (!kayitAl()) { Serial.println("Kayıt alınamadı (mikrofon bağlantısını kontrol et)"); return; }
  Serial.println("Kayıt bitti, gönderiliyor...");
  sesGonder();
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  pinMode(DUGME, INPUT_PULLUP);
  Wire.begin(I2C_SDA, I2C_SCL);
  Wire.setClock(400000);
  mpuBaslat();
  ses = (int16_t*)ps_malloc(N_ORNEK * 2);
  if (!ses) ses = (int16_t*)malloc(N_ORNEK * 2);
  if (!ses) { Serial.println("HATA: ses tamponu ayrılamadı"); while (true) delay(1000); }
  if (!i2sBaslat()) Serial.println("HATA: mikrofon başlatılamadı");
  bleBaslat();
  wifiBagli();
  Serial.println("Hazır. BOOT düğmesine bas = manuel SOS. Düşme olursa otomatik gönderir.");
}

void loop() {
  unsigned long simdi = millis();

  // Durum satırı (5 sn'de bir): wifi=3 bağlı, 1 ağ bulunamadı, 4 bağlanma hatası, 6 veya 0 bağlı değil. ble=1 telefon bağlı.
  static unsigned long son_durum = 0;
  if (simdi - son_durum > 5000) {
    son_durum = simdi;
    Serial.printf("[durum] wifi=%d ble=%d\n", (int)WiFi.status(), (int)bleBagli);
  }

  // Açılıştan ~25 sn sonra Wi-Fi hâlâ bağlı değilse bir kez ağ taraması yap (hotspot görünüyor mu?)
  static bool tarandi = false;
  if (!tarandi && simdi > 25000 && aday_t == 0 && WiFi.status() != WL_CONNECTED) {
    tarandi = true;
    wifiTara();
  }

  // 1) Manuel tetik
  if (digitalRead(DUGME) == LOW) {
    delay(40);
    if (digitalRead(DUGME) == LOW) {
      bleBildir("sos", 0);
      kayitVeGonder("düğme");
      while (digitalRead(DUGME) == LOW) delay(10);
    }
  }

  // 2) Düşme algılama (50 Hz): darbe + ardından hareketsizlik
  float g;
  if (mpuOku(g)) {
    if (DEBUG_G && (g < 0.7 || g > 1.4)) Serial.printf("g=%.2f\n", g);
    if (aday_t == 0) {
      if (g < SERBEST_G) serbest_t = simdi;
      bool darbe = g > DARBE_G && serbest_t != 0 && (simdi - serbest_t) < PENCERE_MS;
      bool sert = g > SERT_DARBE_G;
      if ((darbe || sert) && (simdi - son_olay_t) > BEKLEME_MS) {
        aday_t = simdi; aday_g = g; hareket_max = 0; serbest_t = 0;
        Serial.printf("\nDarbe algılandı (%.2f g), hareketsizlik kontrol ediliyor...\n", g);
      }
    } else {
      unsigned long gecen = simdi - aday_t;
      if (gecen >= SAKIN_BASLA_MS) {
        float h = fabs(g - 1.0);
        if (h > hareket_max) hareket_max = h;
      }
      if (gecen >= SAKIN_BITIS_MS) {
        if (hareket_max < HAREKET_G) {
          son_olay_t = simdi;
          Serial.printf("!!! DÜŞME onaylandı (ivme %.2f g, sonrası hareket %.2f)\n", aday_g, hareket_max);
          bleBildir("dusme", aday_g);
          sensorGonder("dusme", aday_g);
          kayitVeGonder("düşme");
        } else {
          Serial.printf("Düşme değil, hareket sürüyor (%.2f) - yok sayıldı\n", hareket_max);
        }
        aday_t = 0;
      }
    }
  }
  delay(20);
}