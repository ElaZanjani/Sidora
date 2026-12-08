import 'package:shared_preferences/shared_preferences.dart';

// Derleme sırasında --dart-define=SUNUCU=... verilirse varsayılan olarak onu alır.
const String _envSunucuUrl = String.fromEnvironment(
  'SUNUCU',
  defaultValue: 'http://192.168.1.105:8000',
);

class AppSettings {
  static const String _serverUrlKey = 'sidora_server_url';

  static bool isDarkMode = false;
  static bool isEnglish = false;
  static String serverUrl = _normalizeUrl(_envSunucuUrl);

  static String _normalizeUrl(String raw) {
    String cleaned = raw.trim();
    if (cleaned.isEmpty) {
      cleaned = _envSunucuUrl;
    }
    if (!cleaned.startsWith('http://') && !cleaned.startsWith('https://')) {
      cleaned = 'http://$cleaned';
    }
    while (cleaned.endsWith('/')) {
      cleaned = cleaned.substring(0, cleaned.length - 1);
    }
    return cleaned;
  }

  static Future<void> loadServerUrl() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString(_serverUrlKey);
    if (saved != null && saved.trim().isNotEmpty) {
      serverUrl = _normalizeUrl(saved);
    } else {
      serverUrl = _normalizeUrl(_envSunucuUrl);
    }
  }

  static Future<String> setServerUrl(String newUrl) async {
    final normalized = _normalizeUrl(newUrl);
    serverUrl = normalized;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_serverUrlKey, normalized);
    return normalized;
  }
}

// Eski referanslarla uyumluluk için güncel adresi döndürür.
String get kSunucuUrl => AppSettings.serverUrl;
