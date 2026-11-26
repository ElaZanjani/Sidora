// ignore_for_file: deprecated_member_use
import 'config.dart';
import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';
import 'yardimcilar.dart';

class KonumPage extends StatefulWidget {
  const KonumPage({super.key});
  @override
  State<KonumPage> createState() => _KonumPageState();
}

class _KonumPageState extends State<KonumPage> {
  Position? _konum;
  bool _yukleniyor = false;
  String? _hata;

  Future<void> _al() async {
    final bool isEn = AppSettings.isEnglish;
    setState(() { _yukleniyor = true; _hata = null; });
    final p = await konumAl();
    if (!mounted) return;
    setState(() {
      _yukleniyor = false;
      _konum = p;
      if (p == null) {
        _hata = isEn
            ? 'Location unavailable. Turn on location and allow permission.'
            : 'Konum alınamadı. Konumu açın ve izin verin.';
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final bool isEn = AppSettings.isEnglish;
    return Scaffold(
      appBar: AppBar(
        backgroundColor: Colors.transparent,
        elevation: 0,
        title: Text(isEn ? 'LOCATION' : 'KONUM',
            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, letterSpacing: 1.5)),
        centerTitle: true,
      ),
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(Icons.near_me_outlined, size: 48, color: Colors.grey.withOpacity(0.6)),
              const SizedBox(height: 16),
              if (_konum != null) ...[
                Text('${_konum!.latitude.toStringAsFixed(5)}, ${_konum!.longitude.toStringAsFixed(5)}',
                    style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
                const SizedBox(height: 4),
                Text('${isEn ? "Accuracy" : "Doğruluk"}: ±${_konum!.accuracy.toStringAsFixed(0)} m',
                    style: const TextStyle(fontSize: 11)),
                const SizedBox(height: 12),
                OutlinedButton.icon(
                  onPressed: () => haritadaAc(_konum!),
                  icon: const Icon(Icons.map_outlined, size: 18),
                  label: Text(isEn ? 'Open in maps' : 'Haritada aç'),
                ),
              ] else
                Text(isEn ? 'Tap the button to get your location.' : 'Konumunuzu almak için düğmeye basın.',
                    textAlign: TextAlign.center, style: const TextStyle(fontSize: 12)),
              if (_hata != null) ...[
                const SizedBox(height: 10),
                Text(_hata!, textAlign: TextAlign.center,
                    style: const TextStyle(fontSize: 11, color: Colors.red)),
              ],
              const SizedBox(height: 16),
              _yukleniyor
                  ? const CircularProgressIndicator()
                  : FilledButton.icon(
                      onPressed: _al,
                      icon: const Icon(Icons.my_location, size: 18),
                      label: Text(isEn ? 'Get my location' : 'Konumumu al'),
                    ),
            ],
          ),
        ),
      ),
    );
  }
}
