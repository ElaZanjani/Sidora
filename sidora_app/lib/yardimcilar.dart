// Ortak yardımcılar: konum, telefon/SMS açma, rıza kaydı, kişi listesi.
import 'dart:convert';
import 'package:geolocator/geolocator.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';

const String kRizaAnahtari = 'sidora_riza_v1';

Future<bool> rizaVarMi() async {
  final prefs = await SharedPreferences.getInstance();
  return prefs.getBool(kRizaAnahtari) ?? false;
}

Future<void> rizaKaydet(bool deger) async {
  final prefs = await SharedPreferences.getInstance();
  await prefs.setBool(kRizaAnahtari, deger);
}

/// Konum alır. İzin yoksa / servis kapalıysa / zaman aşımında null döner (uygulama çökmez).
Future<Position?> konumAl() async {
  try {
    if (!await Geolocator.isLocationServiceEnabled()) return null;
    var izin = await Geolocator.checkPermission();
    if (izin == LocationPermission.denied) {
      izin = await Geolocator.requestPermission();
    }
    if (izin == LocationPermission.denied || izin == LocationPermission.deniedForever) {
      return null;
    }
    return await Geolocator.getCurrentPosition(
      locationSettings: const LocationSettings(
        accuracy: LocationAccuracy.high,
        timeLimit: Duration(seconds: 8),
      ),
    );
  } catch (_) {
    return null;
  }
}

String konumLinki(Position p) =>
    'https://www.google.com/maps?q=${p.latitude.toStringAsFixed(6)},${p.longitude.toStringAsFixed(6)}';

Future<List<Map<String, String>>> kisileriOku() async {
  final prefs = await SharedPreferences.getInstance();
  final s = prefs.getString('sidora_kisiler');
  if (s == null) return [];
  try {
    final liste = jsonDecode(s) as List<dynamic>;
    return liste.map((e) => Map<String, String>.from(e as Map)).toList();
  } catch (_) {
    return [];
  }
}

/// Telefon uygulamasını numarayla açar (arama için kullanıcı yine de tuşa basar).
Future<bool> telefonAc(String numara) async {
  final uri = Uri.parse('tel:${numara.replaceAll(' ', '')}');
  try {
    return await launchUrl(uri);
  } catch (_) {
    return false;
  }
}

/// SMS uygulamasını hazır mesajla açar. Android gönderme tuşuna kullanıcı basar (sessiz SMS yok).
Future<bool> smsAc(List<String> numaralar, String mesaj) async {
  final liste = numaralar.map((n) => n.replaceAll(' ', '')).join(',');
  final uri = Uri.parse('sms:$liste?body=${Uri.encodeComponent(mesaj)}');
  try {
    return await launchUrl(uri);
  } catch (_) {
    return false;
  }
}

Future<bool> haritadaAc(Position p) async {
  try {
    return await launchUrl(Uri.parse(konumLinki(p)), mode: LaunchMode.externalApplication);
  } catch (_) {
    return false;
  }
}
