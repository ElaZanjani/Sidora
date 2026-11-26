// Sunucu adresi artık koda gömülü değil. Çalıştırırken ver:
//   flutter run --dart-define=SUNUCU=http://192.168.1.XX:8000
// (PC'nin IP'si: Windows'ta `ipconfig` -> IPv4. Telefon ve PC aynı Wi-Fi'de olmalı.)
const String kSunucuUrl = String.fromEnvironment('SUNUCU', defaultValue: 'http://192.168.1.105:8000');

class AppSettings {
  static bool isDarkMode = false;
  static bool isEnglish = false;
}
